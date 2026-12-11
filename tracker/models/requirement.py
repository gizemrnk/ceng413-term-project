from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tracker.extensions import db
from tracker.models.base import PRIORITIES, ArchivableMixin, IdMixin, TimestampMixin, in_check

if TYPE_CHECKING:
    from tracker.models.epic import Epic
    from tracker.models.project import Project
    from tracker.models.sprint import Sprint
    from tracker.models.test_case import TestCase


class Requirement(IdMixin, TimestampMixin, ArchivableMixin, db.Model):
    """Functional requirement written by the business analyst under an epic.

    ``project_id`` is stored next to ``epic_id`` so keys are unique per project
    and filtering by project needs no join. The service layer checks that the
    epic belongs to the same project.
    """

    __tablename__ = "requirements"
    __table_args__ = (
        UniqueConstraint("project_id", "key"),
        CheckConstraint(in_check("priority", PRIORITIES), name="priority_allowed"),
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    epic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("epics.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(
        String(10), nullable=False, default="medium", server_default="medium"
    )

    project: Mapped[Project] = relationship(back_populates="requirements")
    epic: Mapped[Epic] = relationship(back_populates="requirements")
    acceptance_criteria: Mapped[list[AcceptanceCriterion]] = relationship(
        back_populates="requirement",
        order_by="AcceptanceCriterion.position",
        cascade="all, delete-orphan",
    )
    test_cases: Mapped[list[TestCase]] = relationship(
        secondary="test_case_requirements", back_populates="requirements", order_by="TestCase.id"
    )
    sprints: Mapped[list[Sprint]] = relationship(
        secondary="sprint_requirements", back_populates="requirements", order_by="Sprint.id"
    )

    @property
    def active_test_cases(self) -> list[TestCase]:
        """Linked test cases that are not archived (archived ones keep the link for history)."""
        return [test_case for test_case in self.test_cases if not test_case.is_archived]

    def __repr__(self) -> str:
        return f"<Requirement {self.key}>"


class AcceptanceCriterion(IdMixin, TimestampMixin, db.Model):
    """One ordered acceptance criterion of a requirement."""

    __tablename__ = "acceptance_criteria"
    __table_args__ = (
        UniqueConstraint("requirement_id", "position"),
        CheckConstraint("position >= 1", name="position_positive"),
    )

    requirement_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    requirement: Mapped[Requirement] = relationship(back_populates="acceptance_criteria")
