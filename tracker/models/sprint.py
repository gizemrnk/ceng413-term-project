from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tracker.extensions import db
from tracker.models.base import SPRINT_STATES, IdMixin, TimestampMixin, in_check

if TYPE_CHECKING:
    from tracker.models.project import Project
    from tracker.models.requirement import Requirement
    from tracker.models.test_run import TestRun

# Requirements planned into a sprint (many-to-many).
sprint_requirements = Table(
    "sprint_requirements",
    db.metadata,
    Column(
        "sprint_id",
        BigInteger,
        ForeignKey("sprints.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "requirement_id",
        BigInteger,
        ForeignKey("requirements.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    ),
    Column("added_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)


class Sprint(IdMixin, TimestampMixin, db.Model):
    """Time box opened by the PM. Implemented by a later team member (FR-14 to FR-17)."""

    __tablename__ = "sprints"
    __table_args__ = (
        UniqueConstraint("project_id", "name"),
        CheckConstraint(in_check("state", SPRINT_STATES), name="state_allowed"),
        CheckConstraint(
            "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
            name="dates_ordered",
        ),
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    goal: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    state: Mapped[str] = mapped_column(
        String(10), nullable=False, default="planned", server_default="planned"
    )

    project: Mapped[Project] = relationship(back_populates="sprints")
    requirements: Mapped[list[Requirement]] = relationship(
        secondary=sprint_requirements, back_populates="sprints", order_by="Requirement.id"
    )
    test_runs: Mapped[list[TestRun]] = relationship(back_populates="sprint")

    def __repr__(self) -> str:
        return f"<Sprint {self.id} {self.name!r}>"
