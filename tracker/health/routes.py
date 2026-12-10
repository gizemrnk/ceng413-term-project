"""Liveness and readiness probes for VibeHub.

Registered before any other blueprint and exempt from CSRF and the write guard,
so future authentication middleware can never block them.
"""

from __future__ import annotations

import logging

from flask import Blueprint, current_app, jsonify
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from tracker.extensions import db

bp = Blueprint("health", __name__)
log = logging.getLogger(__name__)


@bp.get("/healthz")
def healthz():
    """Liveness: the process is running and can answer HTTP."""
    return jsonify(status="ok"), 200


def database_ready() -> bool:
    if not current_app.config.get("DATABASE_CONFIGURED"):
        return False
    try:
        db.session.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        log.warning("Readiness check: database is not reachable")
        db.session.rollback()
        return False


@bp.get("/readyz")
def readyz():
    """Readiness: required settings are present and the database answers.

    Only setting names are reported, never values.
    """
    missing = list(current_app.config.get("MISSING_SETTINGS", []))
    checks = {
        "config": "ok" if not missing else "missing",
        "database": "ok" if database_ready() else "unavailable",
    }
    ready = all(value == "ok" for value in checks.values())
    body = {"status": "ready" if ready else "not_ready", "checks": checks}
    if missing:
        body["missing_settings"] = missing
    return jsonify(body), 200 if ready else 503
