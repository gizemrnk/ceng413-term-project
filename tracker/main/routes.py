"""/: landing dashboard with an overview and navigation."""

from __future__ import annotations

import logging

from flask import Blueprint, current_app, render_template
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from tracker.extensions import db
from tracker.models import Epic, Project, Requirement, Sprint, TestCase, TestRun
from tracker.sprints.board import STATUS_KEYS
from tracker.test_runs import services as run_services

bp = Blueprint("main", __name__)
log = logging.getLogger(__name__)


def _active_count(model, *joins) -> int:
    query = select(func.count()).select_from(model)
    for join in joins:
        query = query.join(join)
    query = query.where(Project.archived_at.is_(None))
    if model is not Project:
        query = query.where(model.archived_at.is_(None))
    return db.session.scalar(query) or 0


def _active_sprint_count() -> int:
    """Sprints have no archive flag: count the running sprints of active projects."""
    query = (
        select(func.count())
        .select_from(Sprint)
        .join(Sprint.project)
        .where(Project.archived_at.is_(None), Sprint.state == "active")
    )
    return db.session.scalar(query) or 0


def _run_count(*conditions) -> int:
    """Runs of test cases in active projects (archived projects are hidden everywhere)."""
    query = (
        select(func.count())
        .select_from(TestRun)
        .join(TestRun.test_case)
        .join(TestCase.project)
        .where(Project.archived_at.is_(None), *conditions)
    )
    return db.session.scalar(query) or 0


def _execution_overview() -> dict:
    """Test execution numbers: derived requirement statuses and run counts."""
    requirements = db.session.scalars(
        select(Requirement)
        .join(Requirement.project)
        .options(selectinload(Requirement.test_cases))
        .where(Project.archived_at.is_(None), Requirement.archived_at.is_(None))
    ).all()
    statuses = list(run_services.requirement_statuses(requirements).values())
    counts = {key: statuses.count(key) for key in STATUS_KEYS}
    return {
        "status_counts": counts,
        "verified_percent": round(100 * counts["verified"] / len(statuses)) if statuses else 0,
        "runs": _run_count(),
        "runs_in_progress": _run_count(TestRun.completed_at.is_(None)),
        "recent_runs": [run_services.summarize(r) for r in run_services.list_runs()[:5]],
    }


def _overview() -> dict | None:
    """Counts and recent items, or None when the database is unavailable."""
    if not current_app.config.get("DATABASE_CONFIGURED"):
        return None
    try:
        recent = db.session.scalars(
            select(Requirement)
            .join(Requirement.project)
            .options(selectinload(Requirement.project), selectinload(Requirement.epic))
            .where(Project.archived_at.is_(None), Requirement.archived_at.is_(None))
            .order_by(Requirement.created_at.desc(), Requirement.id.desc())
            .limit(5)
        ).all()
        return {
            "projects": _active_count(Project),
            "epics": _active_count(Epic, Epic.project),
            "requirements": _active_count(Requirement, Requirement.project),
            "active_sprints": _active_sprint_count(),
            "test_cases": _active_count(TestCase, TestCase.project),
            "recent_requirements": recent,
            "execution": _execution_overview(),
        }
    except SQLAlchemyError:
        log.warning("Dashboard: database is not reachable")
        db.session.rollback()
        return None


@bp.get("/")
def index():
    return render_template("dashboard.html", overview=_overview())
