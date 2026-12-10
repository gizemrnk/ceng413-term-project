"""Project business rules (FR-01 to FR-03). Routes call these functions only."""

from __future__ import annotations

from sqlalchemy import func, select

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.models import Project


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def list_projects(include_archived: bool = False) -> list[Project]:
    query = select(Project).order_by(Project.archived_at.is_not(None), func.lower(Project.name))
    if not include_archived:
        query = query.where(Project.archived_at.is_(None))
    return list(db.session.scalars(query))


def get_project(project_id: int) -> Project:
    project = db.session.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    return project


def _ensure_unique_name(name: str, exclude_id: int | None = None) -> None:
    query = select(Project.id).where(func.lower(Project.name) == name.lower())
    if exclude_id is not None:
        query = query.where(Project.id != exclude_id)
    if db.session.scalar(query) is not None:
        raise ServiceError(f'A project named "{name}" already exists.')


def create_project(name: str, description: str | None = None) -> Project:
    name = _clean(name)
    if not name:
        raise ServiceError("Project name is required.")
    _ensure_unique_name(name)
    project = Project(name=name, description=_clean(description))
    db.session.add(project)
    db.session.commit()
    return project


def update_project(project_id: int, name: str, description: str | None = None) -> Project:
    project = get_project(project_id)
    if project.is_archived:
        raise ServiceError("Archived projects are read-only. Restore the project first.")
    name = _clean(name)
    if not name:
        raise ServiceError("Project name is required.")
    _ensure_unique_name(name, exclude_id=project.id)
    project.name = name
    project.description = _clean(description)
    db.session.commit()
    return project


def archive_project(project_id: int) -> Project:
    project = get_project(project_id)
    if not project.is_archived:
        project.archived_at = func.now()
        db.session.commit()
    return project


def restore_project(project_id: int) -> Project:
    project = get_project(project_id)
    if project.is_archived:
        project.archived_at = None
        db.session.commit()
    return project
