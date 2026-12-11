"""Test execution: runs, step results and the statuses derived from them.

A QA analyst runs a test case: the run copies the test case's steps into
``step_results`` (all "not_run"), then the analyst records passed or failed for
each step and finally completes the run.

Rules:
* a test case with steps can be run unless it or its project is archived;
* a test case has at most one run in progress (a forgotten empty run would
  otherwise count as the latest run and reset the statuses);
* a run may be linked to a sprint of the same project that is not completed;
* results can be changed until the run is completed; a run can only be
  completed when every step has a result; completed runs are read-only history;
* nothing is stored about statuses. The latest run of a test case is the one
  with the highest id, completed or not, so every recorded step result counts
  at once (the id, not ``started_at``: runs created in one transaction share a
  timestamp).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.models import Project, Requirement, Sprint, StepResult, TestCase, TestRun
from tracker.test_cases.services import get_test_case
from tracker.test_runs.status import RESULTS, derive_requirement_status, derive_test_case_status

MAX_EXECUTOR = 120
MAX_TEXT = 5000
RUN_STATES = ("open", "completed")
HISTORY_LIMIT = 200


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


# --- derived statuses (read side) ------------------------------------------------


def latest_runs(test_case_ids: Iterable[int]) -> dict[int, TestRun]:
    """Latest run per test case id, step results loaded. Test cases never run are absent."""
    ids = sorted(set(test_case_ids))
    if not ids:
        return {}
    newest = (
        select(func.max(TestRun.id))
        .where(TestRun.test_case_id.in_(ids))
        .group_by(TestRun.test_case_id)
    )
    query = (
        select(TestRun).options(selectinload(TestRun.step_results)).where(TestRun.id.in_(newest))
    )
    return {run.test_case_id: run for run in db.session.scalars(query)}


def case_statuses(test_cases: Iterable[TestCase]) -> dict[int, str]:
    """{test case id: "passed" | "failed" | "not_run"} from each latest run."""
    test_cases = list(test_cases)
    runs = latest_runs(case.id for case in test_cases)
    statuses = {}
    for case in test_cases:
        run = runs.get(case.id)
        results = [step.result for step in run.step_results] if run else []
        statuses[case.id] = derive_test_case_status(results)
    return statuses


def requirement_statuses(requirements: Iterable[Requirement]) -> dict[int, str]:
    """{requirement id: board status key}; archived test cases are ignored.

    One bulk query for all latest runs. Callers with long lists should eager-load
    ``Requirement.test_cases`` so the links are not read one requirement at a time.
    """
    requirements = list(requirements)
    cases = {case.id: case for req in requirements for case in req.active_test_cases}
    by_case = case_statuses(cases.values())
    return {
        req.id: derive_requirement_status(by_case[case.id] for case in req.active_test_cases)
        for req in requirements
    }


# --- reading runs --------------------------------------------------------------


@dataclass(frozen=True)
class RunFilter:
    project_id: int | None = None
    test_case_id: int | None = None
    sprint_id: int | None = None
    state: str | None = None  # "open" (in progress) or "completed"


@dataclass(frozen=True)
class RunSummary:
    run: TestRun
    outcome: str  # "passed" | "failed" | "not_run", derived from the step results
    recorded: int  # steps with a result
    total: int


def summarize(run: TestRun) -> RunSummary:
    results = [step.result for step in run.step_results]
    recorded = sum(1 for result in results if result != "not_run")
    return RunSummary(run, derive_test_case_status(results), recorded, len(results))


def get_run(run_id: int) -> TestRun:
    run = db.session.get(TestRun, run_id)
    if run is None:
        raise NotFoundError("Test run not found.")
    return run


def get_step_result(run_id: int, step_result_id: int) -> StepResult:
    step_result = db.session.get(StepResult, step_result_id)
    if step_result is None or step_result.test_run_id != run_id:
        raise NotFoundError("Step result not found.")
    return step_result


def open_run(test_case_id: int) -> TestRun | None:
    """The run in progress of a test case, if any."""
    query = (
        select(TestRun)
        .where(TestRun.test_case_id == test_case_id, TestRun.completed_at.is_(None))
        .order_by(TestRun.id.desc())
    )
    return db.session.scalars(query).first()


def list_runs(filters: RunFilter | None = None) -> list[TestRun]:
    """Newest runs first (at most HISTORY_LIMIT), hiding runs of archived projects."""
    filters = filters or RunFilter()
    query = (
        select(TestRun)
        .join(TestRun.test_case)
        .join(TestCase.project)
        .options(
            selectinload(TestRun.test_case).selectinload(TestCase.project),
            selectinload(TestRun.sprint),
            selectinload(TestRun.step_results),
        )
        .where(Project.archived_at.is_(None))
        .order_by(TestRun.id.desc())
        .limit(HISTORY_LIMIT)
    )
    if filters.project_id is not None:
        query = query.where(TestCase.project_id == filters.project_id)
    if filters.test_case_id is not None:
        query = query.where(TestRun.test_case_id == filters.test_case_id)
    if filters.sprint_id is not None:
        query = query.where(TestRun.sprint_id == filters.sprint_id)
    if filters.state == "open":
        query = query.where(TestRun.completed_at.is_(None))
    elif filters.state == "completed":
        query = query.where(TestRun.completed_at.is_not(None))
    return list(db.session.scalars(query))


def available_sprints(test_case: TestCase) -> list[Sprint]:
    """Sprints of the test case's project that a run can be linked to (not completed)."""
    query = (
        select(Sprint)
        .where(Sprint.project_id == test_case.project_id, Sprint.state != "completed")
        .order_by(Sprint.id)
    )
    return list(db.session.scalars(query))


# --- rules ------------------------------------------------------------------------


def start_block_reason(test_case: TestCase) -> str | None:
    """Why a test case cannot be run right now, or None when it can."""
    if test_case.project.is_archived:
        return "Archived projects are read-only."
    if test_case.is_archived:
        return "Archived test cases cannot be run. Restore the test case first."
    if not test_case.steps:
        return "Add at least one step before running this test case."
    return None


def run_block_reason(run: TestRun) -> str | None:
    """Why a run can no longer be changed, or None while it can."""
    test_case = run.test_case
    if test_case.project.is_archived:
        return "Archived projects are read-only."
    if test_case.is_archived:
        return "Archived test cases are read-only. Restore the test case first."
    if run.completed_at is not None:
        return "This run is completed. Completed runs are read-only history."
    return None


def _check_executor(name: str | None) -> str:
    name = _clean(name)
    if not name:
        raise ServiceError("Executed by is required.")
    if len(name) > MAX_EXECUTOR:
        raise ServiceError(f"Executed by is limited to {MAX_EXECUTOR} characters.")
    return name


def _check_text(value: str | None, label: str) -> str | None:
    value = _clean(value)
    if value and len(value) > MAX_TEXT:
        raise ServiceError(f"{label} is limited to {MAX_TEXT} characters.")
    return value


def _resolve_sprint(test_case: TestCase, sprint_id: int | None) -> Sprint | None:
    if sprint_id is None:
        return None
    sprint = db.session.get(Sprint, sprint_id)
    if sprint is None or sprint.project_id != test_case.project_id:
        raise ServiceError("Choose a sprint of the test case's project.")
    if sprint.state == "completed":
        raise ServiceError("Completed sprints are read-only. Reopen the sprint first.")
    return sprint


# --- actions ------------------------------------------------------------------------


def start_run(
    test_case_id: int,
    executed_by: str,
    sprint_id: int | None = None,
    notes: str | None = None,
) -> TestRun:
    """Start a run: copy every step of the test case into a "not_run" step result."""
    test_case = get_test_case(test_case_id)
    reason = start_block_reason(test_case)
    if reason:
        raise ServiceError(reason)
    if open_run(test_case.id) is not None:
        raise ServiceError("This test case already has a run in progress. Continue it first.")
    name = _check_executor(executed_by)
    notes = _check_text(notes, "Notes")
    sprint = _resolve_sprint(test_case, sprint_id)
    run = TestRun(
        test_case_id=test_case.id,
        sprint_id=sprint.id if sprint else None,
        executed_by=name,
        notes=notes,
    )
    run.step_results.extend(
        StepResult(
            test_step_id=step.id,
            step_position=step.position,
            step_action=step.action,
            step_expected_result=step.expected_result,
            result="not_run",
        )
        for step in test_case.steps
    )
    db.session.add(run)
    db.session.commit()
    return run


def record_step_result(
    run_id: int, step_result_id: int, result: str, actual_result: str | None = None
) -> StepResult:
    """Record "passed", "failed" or "not_run" (reset) for one step of an open run.

    The commit is all that is needed for the live status: requirement and
    sprint board statuses are derived from the step results when a page is read.
    """
    run = get_run(run_id)
    step_result = get_step_result(run_id, step_result_id)
    reason = run_block_reason(run)
    if reason:
        raise ServiceError(reason)
    if result not in RESULTS:
        raise ServiceError("Unknown result.")
    text = _check_text(actual_result, "Actual result")  # validate before changing anything
    step_result.result = result
    step_result.actual_result = text
    db.session.commit()
    return step_result


def complete_run(run_id: int) -> TestRun:
    """Complete a run once every step has a result. Completed runs are read-only."""
    run = get_run(run_id)
    reason = run_block_reason(run)
    if reason:
        raise ServiceError(reason)
    missing = sum(1 for step in run.step_results if step.result == "not_run")
    if missing:
        raise ServiceError(f"Record a result for every step first ({missing} still not run).")
    run.completed_at = func.now()
    db.session.commit()
    return run
