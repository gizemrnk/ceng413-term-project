"""Sprint business rules (FR-14 to FR-17).

A sprint is a time box of one project. The PM creates it, plans requirements
of the same project into it and moves it through its states:

    planned -> active -> completed
       ^--------'  ^---------'      (back steps: un-start, reopen)

Rules:
* sprint names are unique per project (case-insensitive);
* the end date is not before the start date;
* at most one active sprint per project;
* a completed sprint and every sprint of an archived project are read-only
  (no edits, no requirement changes) until the sprint is reopened.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import selectinload

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.models import SPRINT_STATES, Project, Requirement, Sprint, sprint_requirements
from tracker.projects.services import get_project

MAX_NAME = 120

# Allowed state changes. Statuses of tests and requirements are derived, the
# sprint state is the only status a person sets by hand.
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "planned": ("active",),
    "active": ("completed", "planned"),
    "completed": ("active",),
}
TRANSITION_LABELS = {
    ("planned", "active"): "Start sprint",
    ("active", "completed"): "Complete sprint",
    ("active", "planned"): "Move back to planned",
    ("completed", "active"): "Reopen sprint",
}


def allowed_transitions(state: str) -> tuple[str, ...]:
    return TRANSITIONS.get(state, ())


def transition_actions(sprint: Sprint) -> list[tuple[str, str]]:
    """(target state, button label) pairs for the sprint's current state."""
    return [
        (target, TRANSITION_LABELS[(sprint.state, target)])
        for target in allowed_transitions(sprint.state)
    ]


@dataclass(frozen=True)
class SprintFilter:
    project_id: int | None = None
    state: str | None = None


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def list_sprints(filters: SprintFilter | None = None) -> list[Sprint]:
    """Sprints of active projects: active first, then planned, then completed."""
    filters = filters or SprintFilter()
    state_order = case((Sprint.state == "active", 0), (Sprint.state == "planned", 1), else_=2)
    query = (
        select(Sprint)
        .join(Sprint.project)
        .options(selectinload(Sprint.project), selectinload(Sprint.requirements))
        .where(Project.archived_at.is_(None))
        .order_by(
            func.lower(Project.name),
            state_order,
            Sprint.start_date.is_(None),
            Sprint.start_date,
            Sprint.id,
        )
    )
    if filters.project_id is not None:
        query = query.where(Sprint.project_id == filters.project_id)
    if filters.state:
        query = query.where(Sprint.state == filters.state)
    return list(db.session.scalars(query))


def get_sprint(sprint_id: int) -> Sprint:
    sprint = db.session.get(Sprint, sprint_id)
    if sprint is None:
        raise NotFoundError("Sprint not found.")
    return sprint


def is_read_only(sprint: Sprint) -> bool:
    return sprint.project.is_archived or sprint.state == "completed"


def _ensure_open(sprint: Sprint) -> None:
    if sprint.project.is_archived:
        raise ServiceError("Archived projects are read-only.")
    if sprint.state == "completed":
        raise ServiceError("Completed sprints are read-only. Reopen the sprint first.")


def _check_fields(
    project_id: int,
    name: str | None,
    start_date: date | None,
    end_date: date | None,
    exclude_id: int | None = None,
) -> str:
    name = _clean(name)
    if not name:
        raise ServiceError("Sprint name is required.")
    if len(name) > MAX_NAME:
        raise ServiceError(f"Sprint name is limited to {MAX_NAME} characters.")
    if start_date and end_date and end_date < start_date:
        raise ServiceError("The end date cannot be before the start date.")
    query = select(Sprint.id).where(
        Sprint.project_id == project_id, func.lower(Sprint.name) == name.lower()
    )
    if exclude_id is not None:
        query = query.where(Sprint.id != exclude_id)
    if db.session.scalar(query) is not None:
        raise ServiceError(f'This project already has a sprint named "{name}".')
    return name


def create_sprint(
    project_id: int,
    name: str,
    goal: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> Sprint:
    project = get_project(project_id)
    if project.is_archived:
        raise ServiceError("Sprints cannot be added to an archived project.")
    name = _check_fields(project.id, name, start_date, end_date)
    sprint = Sprint(
        project_id=project.id,
        name=name,
        goal=_clean(goal),
        start_date=start_date,
        end_date=end_date,
        state="planned",
    )
    db.session.add(sprint)
    db.session.commit()
    return sprint


def update_sprint(
    sprint_id: int,
    name: str,
    goal: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> Sprint:
    """Edit name, goal and dates. The project never changes; the state has its own action."""
    sprint = get_sprint(sprint_id)
    _ensure_open(sprint)
    sprint.name = _check_fields(sprint.project_id, name, start_date, end_date, sprint.id)
    sprint.goal = _clean(goal)
    sprint.start_date = start_date
    sprint.end_date = end_date
    db.session.commit()
    return sprint


def change_state(sprint_id: int, new_state: str) -> Sprint:
    sprint = get_sprint(sprint_id)
    if sprint.project.is_archived:
        raise ServiceError("Archived projects are read-only.")
    if new_state not in SPRINT_STATES:
        raise ServiceError("Unknown sprint state.")
    if new_state == sprint.state:
        return sprint
    if new_state not in allowed_transitions(sprint.state):
        raise ServiceError(f"A {sprint.state} sprint cannot be moved to {new_state}.")
    if new_state == "active":
        other = db.session.scalar(
            select(Sprint.name).where(
                Sprint.project_id == sprint.project_id,
                Sprint.state == "active",
                Sprint.id != sprint.id,
            )
        )
        if other is not None:
            raise ServiceError(
                f'Sprint "{other}" is already active. Complete it before starting another one.'
            )
    sprint.state = new_state
    db.session.commit()
    return sprint


def available_requirements(sprint: Sprint) -> list[Requirement]:
    """Active requirements of the sprint's project that are not in the sprint yet."""
    planned = select(sprint_requirements.c.requirement_id).where(
        sprint_requirements.c.sprint_id == sprint.id
    )
    query = (
        select(Requirement)
        .options(selectinload(Requirement.epic))
        .where(
            Requirement.project_id == sprint.project_id,
            Requirement.archived_at.is_(None),
            Requirement.id.not_in(planned),
        )
        .order_by(Requirement.id)
    )
    return list(db.session.scalars(query))


def add_requirements(sprint_id: int, requirement_ids: Iterable[int]) -> int:
    """Plan requirements into the sprint. Returns how many were added.

    Requirements already in the sprint are skipped. Every requirement must be an
    active requirement of the sprint's project; otherwise nothing is added.
    """
    sprint = get_sprint(sprint_id)
    _ensure_open(sprint)
    ids = sorted({int(value) for value in requirement_ids})
    if not ids:
        raise ServiceError("Choose at least one requirement.")
    requirements = list(db.session.scalars(select(Requirement).where(Requirement.id.in_(ids))))
    if len(requirements) != len(ids) or any(
        r.project_id != sprint.project_id or r.is_archived for r in requirements
    ):
        raise ServiceError("Only active requirements of the sprint's project can be added.")
    already = {r.id for r in sprint.requirements}
    added = [r for r in requirements if r.id not in already]
    sprint.requirements.extend(added)
    db.session.commit()
    return len(added)


def remove_requirement(sprint_id: int, requirement_id: int) -> Requirement:
    """Take a requirement out of the sprint. The requirement itself is unchanged."""
    sprint = get_sprint(sprint_id)
    _ensure_open(sprint)
    requirement = next((r for r in sprint.requirements if r.id == requirement_id), None)
    if requirement is None:
        raise ServiceError("This requirement is not part of the sprint.")
    sprint.requirements.remove(requirement)
    db.session.commit()
    return requirement
