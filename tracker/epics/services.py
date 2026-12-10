"""Epic business rules (FR-04): create, list, edit, archive/restore, priority.

An epic is the PM's main requirement inside a project. Functional requirements
are written under it by the business analyst. Epics are archived, never
deleted, so the traceability chain epic -> requirement -> test stays intact.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import case, func, select
from sqlalchemy.orm import selectinload

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.keys import next_key
from tracker.models import PRIORITIES, Epic, Project
from tracker.projects.services import get_project

# Sort order "most important first": critical, high, medium, low.
_PRIORITY_RANK = {value: rank for rank, value in enumerate(reversed(PRIORITIES))}


def priority_rank(priority: str) -> int:
    """0 for critical up to 3 for low; unknown values sort last."""
    return _PRIORITY_RANK.get(priority, len(PRIORITIES))


@dataclass(frozen=True)
class EpicFilter:
    project_id: int | None = None
    priority: str | None = None
    include_archived: bool = False


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _check_fields(title: str | None, priority: str) -> str:
    title = _clean(title)
    if not title:
        raise ServiceError("Epic title is required.")
    if priority not in PRIORITIES:
        raise ServiceError("Unknown priority.")
    return title


def list_selectable_epics(project_id: int | None = None) -> list[Epic]:
    """Active epics of active projects, used by the requirement form and filters."""
    query = (
        select(Epic)
        .join(Epic.project)
        .where(Epic.archived_at.is_(None), Project.archived_at.is_(None))
        .order_by(Project.name, Epic.id)
    )
    if project_id is not None:
        query = query.where(Epic.project_id == project_id)
    return list(db.session.scalars(query))


def list_epics(filters: EpicFilter | None = None) -> list[Epic]:
    """Epics of active projects, most important first, then by key order.

    Archived epics are left out unless ``include_archived`` is set; epics of
    archived projects are never listed (the project itself is hidden).
    """
    filters = filters or EpicFilter()
    rank = case(
        *((Epic.priority == value, rank) for value, rank in _PRIORITY_RANK.items()),
        else_=len(PRIORITIES),
    )
    query = (
        select(Epic)
        .join(Epic.project)
        .options(selectinload(Epic.project), selectinload(Epic.requirements))
        .where(Project.archived_at.is_(None))
        .order_by(Epic.archived_at.is_not(None), func.lower(Project.name), rank, Epic.id)
    )
    if not filters.include_archived:
        query = query.where(Epic.archived_at.is_(None))
    if filters.project_id is not None:
        query = query.where(Epic.project_id == filters.project_id)
    if filters.priority:
        query = query.where(Epic.priority == filters.priority)
    return list(db.session.scalars(query))


def get_epic(epic_id: int) -> Epic:
    epic = db.session.get(Epic, epic_id)
    if epic is None:
        raise NotFoundError("Epic not found.")
    return epic


def active_requirements(epic: Epic) -> list:
    """Requirements of the epic that are not archived (epic detail page)."""
    return [r for r in epic.requirements if not r.is_archived]


def create_epic(
    project_id: int, title: str, description: str | None = None, priority: str = "medium"
) -> Epic:
    project = get_project(project_id)
    if project.is_archived:
        raise ServiceError("Epics cannot be added to an archived project.")
    title = _check_fields(title, priority)
    epic = Epic(
        project_id=project.id,
        key=next_key(project.id, "epic"),
        title=title,
        description=_clean(description),
        priority=priority,
    )
    db.session.add(epic)
    db.session.commit()
    return epic


def _ensure_editable(epic: Epic) -> None:
    if epic.project.is_archived:
        raise ServiceError("Archived projects are read-only.")
    if epic.is_archived:
        raise ServiceError("Archived epics are read-only. Restore the epic first.")


def update_epic(
    epic_id: int, title: str, description: str | None = None, priority: str = "medium"
) -> Epic:
    """Edit title, description and priority. Project and key never change."""
    epic = get_epic(epic_id)
    _ensure_editable(epic)
    epic.title = _check_fields(title, priority)
    epic.description = _clean(description)
    epic.priority = priority
    db.session.commit()
    return epic


def set_priority(epic_id: int, priority: str) -> Epic:
    """Change only the priority (quick action on the epic list)."""
    epic = get_epic(epic_id)
    _ensure_editable(epic)
    if priority not in PRIORITIES:
        raise ServiceError("Unknown priority.")
    epic.priority = priority
    db.session.commit()
    return epic


def archive_epic(epic_id: int) -> Epic:
    """Hide the epic from forms and lists. Its requirements stay unchanged."""
    epic = get_epic(epic_id)
    if epic.project.is_archived:
        raise ServiceError("Archived projects are read-only.")
    if not epic.is_archived:
        epic.archived_at = func.now()
        db.session.commit()
    return epic


def restore_epic(epic_id: int) -> Epic:
    epic = get_epic(epic_id)
    if epic.project.is_archived:
        raise ServiceError("Restore the project before restoring its epics.")
    if epic.is_archived:
        epic.archived_at = None
        db.session.commit()
    return epic
