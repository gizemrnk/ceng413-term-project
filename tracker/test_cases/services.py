"""Test case business rules (FR-09 to FR-13).

A test case is written by the QA analyst inside a project. It is linked to one
or more requirements of the same project (traceability: epic -> requirement ->
test case -> step -> result) and holds an ordered list of steps.

Rules:
* every test case is linked to at least one active requirement of its project;
* the project never changes after creation (keys are per project);
* test cases are archived, never deleted, because test runs keep their history;
* an archived test case and every test case of an archived project are
  read-only (no edits, no step changes) until restored;
* steps are numbered 1, 2, 3 ... without gaps; deleting or moving a step
  renumbers the others in the same transaction (the unique position constraint
  is checked at commit time, see docs/DATABASE.md);
* copying creates a new test case (new key) with the same text, steps and
  active requirement links, and remembers the source in ``copied_from``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.keys import next_key
from tracker.models import Project, Requirement, TestCase, TestStep, test_case_requirements
from tracker.projects.services import get_project
from tracker.requirements.services import LIKE_ESCAPE, _escape_like

MAX_TITLE = 200
MAX_STEPS = 100
COPY_PREFIX = "Copy of "
MOVE_DIRECTIONS = ("up", "down")


@dataclass(frozen=True)
class TestCaseFilter:
    __test__ = False  # not a pytest test class

    project_id: int | None = None
    requirement_id: int | None = None
    search: str | None = None
    include_archived: bool = False


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


# --- reading -----------------------------------------------------------------


def list_test_cases(filters: TestCaseFilter | None = None) -> list[TestCase]:
    """Test cases of active projects, ordered by project name and key number."""
    filters = filters or TestCaseFilter()
    query = (
        select(TestCase)
        .join(TestCase.project)
        .options(
            selectinload(TestCase.project),
            selectinload(TestCase.requirements),
            selectinload(TestCase.steps),
        )
        .where(Project.archived_at.is_(None))
        .order_by(func.lower(Project.name), TestCase.id)
    )
    if not filters.include_archived:
        query = query.where(TestCase.archived_at.is_(None))
    if filters.project_id is not None:
        query = query.where(TestCase.project_id == filters.project_id)
    if filters.requirement_id is not None:
        linked = select(test_case_requirements.c.test_case_id).where(
            test_case_requirements.c.requirement_id == filters.requirement_id
        )
        query = query.where(TestCase.id.in_(linked))
    if filters.search:
        # Bound parameter: user input is never concatenated into SQL.
        pattern = f"%{_escape_like(filters.search.strip())}%"
        query = query.where(
            or_(
                TestCase.key.ilike(pattern, escape=LIKE_ESCAPE),
                TestCase.title.ilike(pattern, escape=LIKE_ESCAPE),
                TestCase.description.ilike(pattern, escape=LIKE_ESCAPE),
            )
        )
    return list(db.session.scalars(query))


def get_test_case(test_case_id: int) -> TestCase:
    test_case = db.session.get(TestCase, test_case_id)
    if test_case is None:
        raise NotFoundError("Test case not found.")
    return test_case


def is_read_only(test_case: TestCase) -> bool:
    return test_case.project.is_archived or test_case.is_archived


def _ensure_open(test_case: TestCase) -> None:
    if test_case.project.is_archived:
        raise ServiceError("Archived projects are read-only.")
    if test_case.is_archived:
        raise ServiceError("Archived test cases are read-only. Restore the test case first.")


def linkable_requirements(project_id: int | None = None) -> list[Requirement]:
    """Active requirements of active projects that a test case can be linked to."""
    query = (
        select(Requirement)
        .join(Requirement.project)
        .options(selectinload(Requirement.epic))
        .where(Requirement.archived_at.is_(None), Project.archived_at.is_(None))
        .order_by(func.lower(Project.name), Requirement.id)
    )
    if project_id is not None:
        query = query.where(Requirement.project_id == project_id)
    return list(db.session.scalars(query))


# --- test cases ----------------------------------------------------------------


def _check_title(title: str | None) -> str:
    title = _clean(title)
    if not title:
        raise ServiceError("Test case title is required.")
    if len(title) > MAX_TITLE:
        raise ServiceError(f"Test case title is limited to {MAX_TITLE} characters.")
    return title


def _resolve_requirements(project_id: int, requirement_ids: Iterable[int]) -> list[Requirement]:
    """Requirements to link: at least one, all active and of the same project."""
    ids = sorted({int(value) for value in requirement_ids or ()})
    if not ids:
        raise ServiceError("Link the test case to at least one requirement.")
    requirements = list(
        db.session.scalars(
            select(Requirement).where(Requirement.id.in_(ids)).order_by(Requirement.id)
        )
    )
    if len(requirements) != len(ids) or any(
        r.project_id != project_id or r.is_archived for r in requirements
    ):
        raise ServiceError("Only active requirements of the test case's project can be linked.")
    return requirements


def create_test_case(
    project_id: int,
    title: str,
    requirement_ids: Iterable[int],
    description: str | None = None,
    preconditions: str | None = None,
) -> TestCase:
    project = get_project(project_id)
    if project.is_archived:
        raise ServiceError("Test cases cannot be added to an archived project.")
    title = _check_title(title)
    requirements = _resolve_requirements(project.id, requirement_ids)
    test_case = TestCase(
        project_id=project.id,
        key=next_key(project.id, "test_case"),
        title=title,
        description=_clean(description),
        preconditions=_clean(preconditions),
    )
    # Add to the session first, so the requirement side of the link sees it.
    db.session.add(test_case)
    test_case.requirements.extend(requirements)
    db.session.commit()
    return test_case


def update_test_case(
    test_case_id: int,
    title: str,
    requirement_ids: Iterable[int],
    description: str | None = None,
    preconditions: str | None = None,
) -> TestCase:
    """Edit text and requirement links. The project and the key never change."""
    test_case = get_test_case(test_case_id)
    _ensure_open(test_case)
    test_case.title = _check_title(title)
    test_case.requirements = _resolve_requirements(test_case.project_id, requirement_ids)
    test_case.description = _clean(description)
    test_case.preconditions = _clean(preconditions)
    db.session.commit()
    return test_case


def archive_test_case(test_case_id: int) -> TestCase:
    test_case = get_test_case(test_case_id)
    if test_case.project.is_archived:
        raise ServiceError("Archived projects are read-only.")
    if not test_case.is_archived:
        test_case.archived_at = func.now()
        db.session.commit()
    return test_case


def restore_test_case(test_case_id: int) -> TestCase:
    test_case = get_test_case(test_case_id)
    if test_case.project.is_archived:
        raise ServiceError("Restore the project first.")
    if test_case.is_archived:
        test_case.archived_at = None
        db.session.commit()
    return test_case


def copy_title(title: str) -> str:
    """Return "Copy of <title>", cut to the column length."""
    return (COPY_PREFIX + title)[:MAX_TITLE]


def copy_test_case(test_case_id: int) -> TestCase:
    """Copy a test case (FR-13): new key, same text, steps and active requirement links.

    The copy is always active, even when the source is archived. Requirements that
    were archived since are not linked again; at least one active one must remain.
    """
    source = get_test_case(test_case_id)
    if source.project.is_archived:
        raise ServiceError("Archived projects are read-only.")
    requirements = [r for r in source.requirements if not r.is_archived]
    if not requirements:
        raise ServiceError("The test case has no active requirement left to link the copy to.")
    copy = TestCase(
        project_id=source.project_id,
        key=next_key(source.project_id, "test_case"),
        title=copy_title(source.title),
        description=source.description,
        preconditions=source.preconditions,
        copied_from_id=source.id,
    )
    db.session.add(copy)
    copy.requirements.extend(requirements)
    copy.steps.extend(
        TestStep(position=step.position, action=step.action, expected_result=step.expected_result)
        for step in source.steps
    )
    db.session.commit()
    return copy


# --- steps -------------------------------------------------------------------


def _check_action(action: str | None) -> str:
    action = _clean(action)
    if not action:
        raise ServiceError("The step action is required.")
    return action


def _get_step(test_case: TestCase, step_id: int) -> TestStep:
    step = next((s for s in test_case.steps if s.id == step_id), None)
    if step is None:
        raise NotFoundError("Step not found.")
    return step


def get_step(test_case_id: int, step_id: int) -> TestStep:
    return _get_step(get_test_case(test_case_id), step_id)


def _renumber(test_case: TestCase) -> None:
    for position, step in enumerate(test_case.steps, start=1):
        step.position = position


def add_step(test_case_id: int, action: str, expected_result: str | None = None) -> TestStep:
    """Append a step at the end of the list."""
    test_case = get_test_case(test_case_id)
    _ensure_open(test_case)
    if len(test_case.steps) >= MAX_STEPS:
        raise ServiceError(f"A test case can have at most {MAX_STEPS} steps.")
    step = TestStep(
        position=len(test_case.steps) + 1,
        action=_check_action(action),
        expected_result=_clean(expected_result),
    )
    test_case.steps.append(step)
    db.session.commit()
    return step


def update_step(
    test_case_id: int, step_id: int, action: str, expected_result: str | None = None
) -> TestStep:
    test_case = get_test_case(test_case_id)
    _ensure_open(test_case)
    step = _get_step(test_case, step_id)
    step.action = _check_action(action)
    step.expected_result = _clean(expected_result)
    db.session.commit()
    return step


def delete_step(test_case_id: int, step_id: int) -> int:
    """Delete a step and close the gap. Returns the deleted step's position.

    Results of earlier runs keep a copy of the step text (step_results), so the
    history is not lost.
    """
    test_case = get_test_case(test_case_id)
    _ensure_open(test_case)
    step = _get_step(test_case, step_id)
    position = step.position
    test_case.steps.remove(step)
    _renumber(test_case)
    db.session.commit()
    return position


def move_step(test_case_id: int, step_id: int, direction: str) -> TestStep:
    """Swap a step with its neighbour ("up" or "down"). At the edge nothing changes."""
    if direction not in MOVE_DIRECTIONS:
        raise ServiceError("Unknown direction.")
    test_case = get_test_case(test_case_id)
    _ensure_open(test_case)
    step = _get_step(test_case, step_id)
    steps = test_case.steps
    index = steps.index(step)
    other = index - 1 if direction == "up" else index + 1
    if 0 <= other < len(steps):
        # Swap the two positions only; the list itself is not touched, so the
        # delete-orphan cascade never sees a step leave the collection.
        neighbour = steps[other]
        step.position, neighbour.position = neighbour.position, step.position
        db.session.commit()
    return step
