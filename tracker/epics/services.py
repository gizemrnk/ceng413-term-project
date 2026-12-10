"""Minimal epic support needed by the Requirement module.

Only creating and listing epics is implemented here. The complete Epic module
(FR-04: edit, archive, epic pages) belongs to the second team member and
should extend this file.
"""

from __future__ import annotations

from sqlalchemy import select

from tracker.errors import ServiceError
from tracker.extensions import db
from tracker.keys import next_key
from tracker.models import PRIORITIES, Epic, Project
from tracker.projects.services import get_project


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


def create_epic(
    project_id: int, title: str, description: str | None = None, priority: str = "medium"
) -> Epic:
    project = get_project(project_id)
    if project.is_archived:
        raise ServiceError("Epics cannot be added to an archived project.")
    title = (title or "").strip()
    if not title:
        raise ServiceError("Epic title is required.")
    if priority not in PRIORITIES:
        raise ServiceError("Unknown priority.")
    epic = Epic(
        project_id=project.id,
        key=next_key(project.id, "epic"),
        title=title,
        description=(description or "").strip() or None,
        priority=priority,
    )
    db.session.add(epic)
    db.session.commit()
    return epic
