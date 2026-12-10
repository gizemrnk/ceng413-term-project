"""Service-layer exceptions and HTTP error pages."""

from __future__ import annotations

import logging

from flask import Flask, render_template
from flask_wtf.csrf import CSRFError
from sqlalchemy.exc import OperationalError

log = logging.getLogger(__name__)


class ServiceError(Exception):
    """A business rule was broken. The message is safe to show to the user."""


class NotFoundError(ServiceError):
    """The requested record does not exist."""


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(NotFoundError)
    def service_not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(CSRFError)
    def csrf_error(_error):
        return render_template("errors/400.html", reason="The form expired or is invalid."), 400

    @app.errorhandler(OperationalError)
    def database_unavailable(_error):
        log.warning("Database unavailable while handling a request")
        return render_template("errors/503.html", reason="database"), 503

    @app.errorhandler(500)
    def server_error(_error):
        return render_template("errors/500.html"), 500
