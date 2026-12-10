"""Readable per-project keys such as EP-3, FR-12 and TC-7."""

from __future__ import annotations

from sqlalchemy import select

from tracker.extensions import db
from tracker.models import Project

_PREFIXES = {
    "epic": ("EP", "epic_seq"),
    "requirement": ("FR", "requirement_seq"),
    "test_case": ("TC", "test_case_seq"),
}


def next_key(project_id: int, kind: str) -> str:
    """Reserve the next key of ``kind`` in a project.

    The project row is locked (SELECT ... FOR UPDATE) until the surrounding
    transaction commits, so two concurrent requests can never get the same key.
    """
    prefix, counter = _PREFIXES[kind]
    project = db.session.execute(
        select(Project).where(Project.id == project_id).with_for_update()
    ).scalar_one()
    value = getattr(project, counter) + 1
    setattr(project, counter, value)
    return f"{prefix}-{value}"
