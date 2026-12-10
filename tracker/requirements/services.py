"""Functional requirement business rules (FR-05 to FR-08)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.keys import next_key
from tracker.models import PRIORITIES, AcceptanceCriterion, Epic, Project, Requirement
from tracker.projects.services import get_project

MAX_CRITERIA = 50
LIKE_ESCAPE = "\\"


def _escape_like(text: str) -> str:
    """Escape LIKE wildcards so "%" and "_" in a search are matched literally."""
    for char in (LIKE_ESCAPE, "%", "_"):
        text = text.replace(char, LIKE_ESCAPE + char)
    return text


@dataclass(frozen=True)
class RequirementFilter:
    project_id: int | None = None
    epic_id: int | None = None
    priority: str | None = None
    search: str | None = None
    include_archived_projects: bool = False


def parse_criteria(text: str | None) -> list[str]:
    """One acceptance criterion per non-empty line, leading bullets removed."""
    criteria = []
    for line in (text or "").splitlines():
        line = line.strip().lstrip("-*•").strip()
        if line:
            criteria.append(line)
    if len(criteria) > MAX_CRITERIA:
        raise ServiceError(f"At most {MAX_CRITERIA} acceptance criteria are allowed.")
    return criteria


def criteria_text(requirement: Requirement) -> str:
    """Inverse of parse_criteria, used to prefill the edit form."""
    return "\n".join(c.text for c in requirement.acceptance_criteria)


def list_requirements(filters: RequirementFilter | None = None) -> list[Requirement]:
    filters = filters or RequirementFilter()
    query = (
        select(Requirement)
        .join(Requirement.project)
        .join(Requirement.epic)
        .options(
            selectinload(Requirement.epic),
            selectinload(Requirement.project),
            selectinload(Requirement.acceptance_criteria),
            selectinload(Requirement.test_cases),
        )
        .where(Requirement.archived_at.is_(None))
        .order_by(Project.name, Requirement.id)
    )
    if not filters.include_archived_projects:
        query = query.where(Project.archived_at.is_(None))
    if filters.project_id is not None:
        query = query.where(Requirement.project_id == filters.project_id)
    if filters.epic_id is not None:
        query = query.where(Requirement.epic_id == filters.epic_id)
    if filters.priority:
        query = query.where(Requirement.priority == filters.priority)
    if filters.search:
        # Bound parameter: user input is never concatenated into SQL.
        term = _escape_like(filters.search.strip())
        pattern = f"%{term}%"
        query = query.where(
            or_(
                Requirement.key.ilike(pattern, escape=LIKE_ESCAPE),
                Requirement.title.ilike(pattern, escape=LIKE_ESCAPE),
                Requirement.description.ilike(pattern, escape=LIKE_ESCAPE),
            )
        )
    return list(db.session.scalars(query))


def get_requirement(requirement_id: int) -> Requirement:
    requirement = db.session.get(Requirement, requirement_id)
    if requirement is None:
        raise NotFoundError("Requirement not found.")
    return requirement


def _validate(project_id: int, epic_id: int, title: str, priority: str) -> tuple[Project, str]:
    project = get_project(project_id)
    if project.is_archived:
        raise ServiceError("Archived projects are read-only.")
    epic = db.session.get(Epic, epic_id) if epic_id else None
    if epic is None or epic.project_id != project.id:
        raise ServiceError("Choose an epic that belongs to the selected project.")
    if epic.is_archived:
        raise ServiceError("Requirements cannot be added to an archived epic.")
    if priority not in PRIORITIES:
        raise ServiceError("Unknown priority.")
    title = (title or "").strip()
    if not title:
        raise ServiceError("Requirement title is required.")
    return project, title


def _set_criteria(requirement: Requirement, criteria: list[str]) -> None:
    # Replace the list. delete-orphan removes old rows; the flush between keeps
    # the (requirement_id, position) unique constraint satisfied.
    requirement.acceptance_criteria.clear()
    db.session.flush()
    requirement.acceptance_criteria.extend(
        AcceptanceCriterion(position=index, text=text)
        for index, text in enumerate(criteria, start=1)
    )


def create_requirement(
    project_id: int,
    epic_id: int,
    title: str,
    description: str | None = None,
    priority: str = "medium",
    criteria: str | None = None,
) -> Requirement:
    project, title = _validate(project_id, epic_id, title, priority)
    parsed = parse_criteria(criteria)
    requirement = Requirement(
        project_id=project.id,
        epic_id=epic_id,
        key=next_key(project.id, "requirement"),
        title=title,
        description=(description or "").strip() or None,
        priority=priority,
    )
    db.session.add(requirement)
    _set_criteria(requirement, parsed)
    db.session.commit()
    return requirement


def update_requirement(
    requirement_id: int,
    epic_id: int,
    title: str,
    description: str | None = None,
    priority: str = "medium",
    criteria: str | None = None,
) -> Requirement:
    """Edit a requirement. The project cannot change: keys are per project."""
    requirement = get_requirement(requirement_id)
    _, title = _validate(requirement.project_id, epic_id, title, priority)
    parsed = parse_criteria(criteria)
    requirement.epic_id = epic_id
    requirement.title = title
    requirement.description = (description or "").strip() or None
    requirement.priority = priority
    _set_criteria(requirement, parsed)
    db.session.commit()
    return requirement
