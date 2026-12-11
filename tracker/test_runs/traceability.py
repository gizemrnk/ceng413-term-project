"""Traceability tree (FR-24): epic -> requirement -> test case -> step -> latest result.

Read-only. Every status is derived from the latest run of each test case (see
``services.latest_runs``), so the tree is always in line with the sprint board.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tracker.extensions import db
from tracker.models import Epic, Requirement, TestCase, TestRun
from tracker.test_runs.services import latest_runs, requirement_statuses
from tracker.test_runs.status import NOT_RUN, derive_test_case_status


@dataclass(frozen=True)
class StepNode:
    position: int
    action: str
    expected_result: str | None
    result: str  # "passed" | "failed" | "not_run"
    actual_result: str | None = None


@dataclass
class CaseNode:
    test_case: TestCase
    status: str  # derived from the latest run
    run: TestRun | None  # latest run (in progress or completed), None if never run
    steps: list[StepNode] = field(default_factory=list)


@dataclass
class RequirementNode:
    requirement: Requirement
    status: str  # "no_tests" | "waiting" | "failed" | "verified"
    cases: list[CaseNode] = field(default_factory=list)


@dataclass
class EpicNode:
    epic: Epic
    requirements: list[RequirementNode] = field(default_factory=list)


def _step_nodes(test_case: TestCase, run: TestRun | None) -> list[StepNode]:
    """Steps with their latest result.

    A run keeps its own copy of the steps, so the latest run is shown as it was
    executed. Without a run, the current steps of the test case are "not run".
    """
    if run is not None:
        return [
            StepNode(
                s.step_position, s.step_action, s.step_expected_result, s.result, s.actual_result
            )
            for s in sorted(run.step_results, key=lambda s: s.step_position)
        ]
    return [StepNode(s.position, s.action, s.expected_result, NOT_RUN) for s in test_case.steps]


def build_tree(project_id: int) -> list[EpicNode]:
    """All active epics of a project with their active requirements and test cases."""
    epics = db.session.scalars(
        select(Epic)
        .where(Epic.project_id == project_id, Epic.archived_at.is_(None))
        .options(
            selectinload(Epic.requirements)
            .selectinload(Requirement.test_cases)
            .selectinload(TestCase.steps)
        )
        .order_by(Epic.id)
    ).all()
    requirements = [r for epic in epics for r in epic.requirements if not r.is_archived]
    statuses = requirement_statuses(requirements)
    runs = latest_runs(case.id for r in requirements for case in r.active_test_cases)

    tree = []
    for epic in epics:
        node = EpicNode(epic)
        for requirement in epic.requirements:
            if requirement.is_archived:
                continue
            req_node = RequirementNode(requirement, statuses[requirement.id])
            for case in requirement.active_test_cases:
                run = runs.get(case.id)
                steps = _step_nodes(case, run)
                status = derive_test_case_status([s.result for s in steps]) if run else NOT_RUN
                req_node.cases.append(CaseNode(case, status, run, steps))
            node.requirements.append(req_node)
        tree.append(node)
    return tree


def count_by_status(tree: list[EpicNode]) -> dict[str, int]:
    """Number of requirements per derived status, for the page header."""
    counts = {"no_tests": 0, "waiting": 0, "failed": 0, "verified": 0}
    for epic in tree:
        for requirement in epic.requirements:
            counts[requirement.status] += 1
    return counts
