from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tracker.extensions import db
from tracker.models.base import ArchivableMixin, IdMixin, TimestampMixin

if TYPE_CHECKING:
    from tracker.models.epic import Epic
    from tracker.models.requirement import Requirement
    from tracker.models.sprint import Sprint
    from tracker.models.test_case import TestCase


class Project(IdMixin, TimestampMixin, ArchivableMixin, db.Model):
    """Top of the hierarchy. Projects are archived, never deleted."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("epic_seq >= 0", name="epic_seq_non_negative"),
        CheckConstraint("requirement_seq >= 0", name="requirement_seq_non_negative"),
        CheckConstraint("test_case_seq >= 0", name="test_case_seq_non_negative"),
    )

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    # Per-project counters for readable keys (EP-1, FR-1, TC-1). They are
    # incremented under a row lock, see tracker/keys.py.
    epic_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    requirement_seq: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    test_case_seq: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    epics: Mapped[list[Epic]] = relationship(back_populates="project", order_by="Epic.id")
    requirements: Mapped[list[Requirement]] = relationship(
        back_populates="project", order_by="Requirement.id"
    )
    sprints: Mapped[list[Sprint]] = relationship(back_populates="project", order_by="Sprint.id")
    test_cases: Mapped[list[TestCase]] = relationship(
        back_populates="project", order_by="TestCase.id"
    )

    def __repr__(self) -> str:
        return f"<Project {self.id} {self.name!r}>"
