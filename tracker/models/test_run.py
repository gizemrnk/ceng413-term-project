from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tracker.extensions import db
from tracker.models.base import STEP_RESULTS, IdMixin, TimestampMixin, in_check

if TYPE_CHECKING:
    from tracker.models.sprint import Sprint
    from tracker.models.test_case import TestCase, TestStep


class TestRun(IdMixin, TimestampMixin, db.Model):
    """One execution of a test case (FR-18 to FR-24, implemented later).

    Runs are the execution history. Test, requirement and sprint statuses are
    derived from the latest runs at read time and are not stored.
    """

    __test__ = False
    __tablename__ = "test_runs"
    __table_args__ = (
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= started_at", name="completed_after_start"
        ),
    )

    test_case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("test_cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sprint_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sprints.id", ondelete="SET NULL"), index=True
    )
    # Free text until authentication exists.
    executed_by: Mapped[str | None] = mapped_column(String(120))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)

    test_case: Mapped[TestCase] = relationship(back_populates="test_runs")
    sprint: Mapped[Sprint | None] = relationship(back_populates="test_runs")
    step_results: Mapped[list[StepResult]] = relationship(
        back_populates="test_run", order_by="StepResult.step_position", cascade="all, delete-orphan"
    )


class StepResult(IdMixin, TimestampMixin, db.Model):
    """Result of one step in one run.

    The step's position, action and expected result are copied at run time, so
    editing or deleting a step later does not change the recorded history.
    """

    __tablename__ = "step_results"
    __table_args__ = (
        UniqueConstraint("test_run_id", "step_position"),
        CheckConstraint(in_check("result", STEP_RESULTS), name="result_allowed"),
        CheckConstraint("step_position >= 1", name="step_position_positive"),
    )

    test_run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_step_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("test_steps.id", ondelete="SET NULL"), index=True
    )
    step_position: Mapped[int] = mapped_column(Integer, nullable=False)
    step_action: Mapped[str] = mapped_column(Text, nullable=False)
    step_expected_result: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str] = mapped_column(
        String(10), nullable=False, default="not_run", server_default="not_run"
    )
    actual_result: Mapped[str | None] = mapped_column(Text)

    test_run: Mapped[TestRun] = relationship(back_populates="step_results")
    test_step: Mapped[TestStep | None] = relationship()
