from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tracker.extensions import db
from tracker.models.base import PRIORITIES, ArchivableMixin, IdMixin, TimestampMixin, in_check

if TYPE_CHECKING:
    from tracker.models.project import Project
    from tracker.models.requirement import Requirement


class Epic(IdMixin, TimestampMixin, ArchivableMixin, db.Model):
    """Main requirement of a project, entered by the PM. Parent of requirements."""

    __tablename__ = "epics"
    __table_args__ = (
        UniqueConstraint("project_id", "key"),
        CheckConstraint(in_check("priority", PRIORITIES), name="priority_allowed"),
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(
        String(10), nullable=False, default="medium", server_default="medium"
    )

    project: Mapped[Project] = relationship(back_populates="epics")
    requirements: Mapped[list[Requirement]] = relationship(
        back_populates="epic", order_by="Requirement.id"
    )

    def __repr__(self) -> str:
        return f"<Epic {self.key}>"
