from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tracker.extensions import db
from tracker.models.base import ArchivableMixin, IdMixin, TimestampMixin

if TYPE_CHECKING:
    from tracker.models.project import Project
    from tracker.models.requirement import Requirement
    from tracker.models.test_run import TestRun

# Traceability link: requirement <-> test case (many-to-many).
test_case_requirements = Table(
    "test_case_requirements",
    db.metadata,
    Column(
        "test_case_id",
        BigInteger,
        ForeignKey("test_cases.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "requirement_id",
        BigInteger,
        ForeignKey("requirements.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    ),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)


class TestCase(IdMixin, TimestampMixin, ArchivableMixin, db.Model):
    """Test case written by the QA analyst. Implemented later (FR-09 to FR-13)."""

    __test__ = False  # not a pytest test class
    __tablename__ = "test_cases"
    __table_args__ = (UniqueConstraint("project_id", "key"),)

    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    preconditions: Mapped[str | None] = mapped_column(Text)
    # Set when a test case is created with "copy" (FR-13).
    copied_from_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("test_cases.id", ondelete="SET NULL")
    )

    project: Mapped[Project] = relationship(back_populates="test_cases")
    requirements: Mapped[list[Requirement]] = relationship(
        secondary=test_case_requirements, back_populates="test_cases", order_by="Requirement.id"
    )
    steps: Mapped[list[TestStep]] = relationship(
        back_populates="test_case", order_by="TestStep.position", cascade="all, delete-orphan"
    )
    test_runs: Mapped[list[TestRun]] = relationship(
        back_populates="test_case", order_by="TestRun.started_at"
    )
    copied_from: Mapped[TestCase | None] = relationship(remote_side="TestCase.id")

    def __repr__(self) -> str:
        return f"<TestCase {self.key}>"


class TestStep(IdMixin, TimestampMixin, db.Model):
    """Ordered step of a test case.

    The (test_case_id, position) unique constraint is checked at commit time
    (DEFERRABLE INITIALLY DEFERRED), so steps can be reordered in one transaction.
    """

    __test__ = False
    __tablename__ = "test_steps"
    __table_args__ = (
        UniqueConstraint("test_case_id", "position", deferrable=True, initially="DEFERRED"),
        CheckConstraint("position >= 1", name="position_positive"),
    )

    test_case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("test_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    expected_result: Mapped[str | None] = mapped_column(Text)

    test_case: Mapped[TestCase] = relationship(back_populates="steps")
