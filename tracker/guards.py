"""Write guard: refuse data-changing work while required settings are missing.

CSRF protection is never turned off and no fallback secret is used. Instead,
when DATABASE_URL or SECRET_KEY is missing:

* every POST/PUT/PATCH/DELETE request gets a 503 page (global safety net, also
  covers routes added later by other modules), and
* pages that show an edit form are refused too (``write_required``).
"""

from __future__ import annotations

from functools import wraps

from flask import Flask, current_app, render_template, request

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# Endpoints that must keep working while the app is not fully configured.
ALWAYS_ALLOWED = frozenset({"health.healthz", "health.readyz", "static"})


def write_enabled() -> bool:
    return bool(current_app.config.get("WRITE_ENABLED"))


def _config_page():
    return render_template("errors/503.html", reason="configuration"), 503


def write_required(view):
    """Decorator for views that render or submit forms."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not write_enabled():
            return _config_page()
        return view(*args, **kwargs)

    return wrapper


def register_write_guard(app: Flask) -> None:
    @app.before_request
    def block_writes_when_unconfigured():
        if request.endpoint in ALWAYS_ALLOWED:
            return None
        if not app.config.get("DATABASE_CONFIGURED") and request.endpoint != "main.index":
            return _config_page()
        if request.method not in SAFE_METHODS and not write_enabled():
            return _config_page()
        return None

    @app.context_processor
    def inject_write_state():
        return {
            "write_enabled": write_enabled(),
            "missing_settings": app.config.get("MISSING_SETTINGS", []),
        }
