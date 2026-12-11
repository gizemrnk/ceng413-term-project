"""Requirements, Sprints and Tests Tracker: Flask application factory."""

from __future__ import annotations

import logging
import os

from flask import Flask

from tracker.config import build_config
from tracker.extensions import csrf, db, migrate

log = logging.getLogger(__name__)

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "migrations")


def create_app(overrides: dict | None = None) -> Flask:
    """Create and configure the app. ``overrides`` is used by tests."""
    app = Flask(__name__)
    app.config.update(build_config())
    if overrides:
        app.config.update(overrides)
    _configure_logging(app)

    db.init_app(app)
    migrate.init_app(app, db, directory=MIGRATIONS_DIR)

    from tracker import models  # noqa: F401  (registers every table)
    from tracker.epics.routes import bp as epics_bp
    from tracker.errors import register_error_handlers
    from tracker.guards import register_write_guard
    from tracker.health.routes import bp as health_bp
    from tracker.main.routes import bp as main_bp
    from tracker.projects.routes import bp as projects_bp
    from tracker.requirements.routes import bp as requirements_bp
    from tracker.sprints.routes import bp as sprints_bp
    from tracker.test_cases.routes import bp as test_cases_bp
    from tracker.test_runs.routes import bp as test_runs_bp
    from tracker.test_runs.trace_routes import bp as traceability_bp
    from tracker.ui import register_template_helpers

    # Health probes first and outside CSRF: they must answer whatever else
    # (authentication, write guard) is added later.
    app.register_blueprint(health_bp)

    # The write guard must run before CSRF validation: without SECRET_KEY the
    # CSRF check cannot run, and the guard answers 503 instead.
    register_write_guard(app)
    csrf.init_app(app)
    csrf.exempt(health_bp)
    register_error_handlers(app)
    register_template_helpers(app)

    app.register_blueprint(main_bp)
    app.register_blueprint(projects_bp)
    app.register_blueprint(epics_bp)
    app.register_blueprint(requirements_bp)
    app.register_blueprint(sprints_bp)
    app.register_blueprint(test_cases_bp)
    app.register_blueprint(test_runs_bp)
    app.register_blueprint(traceability_bp)

    if app.config.get("MISSING_SETTINGS"):
        log.warning(
            "Missing required settings: %s. /readyz returns 503 and changes are blocked.",
            ", ".join(app.config["MISSING_SETTINGS"]),
        )
    return app


def _configure_logging(app: Flask) -> None:
    level = os.environ.get("LOG_LEVEL", "INFO").upper()
    if level not in logging.getLevelNamesMapping():
        level = "INFO"
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app.logger.setLevel(level)
