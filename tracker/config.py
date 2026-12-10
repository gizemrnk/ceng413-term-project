"""Application configuration, read only from environment variables.

No secret has a default value. When a required setting is missing the app still
starts (so the platform can report it), but /readyz returns 503 and every
data-changing request is refused. See docs/ARCHITECTURE.md.
"""

from __future__ import annotations

import os

# Hostname under the reserved ".invalid" TLD: it never resolves, so a missing
# DATABASE_URL can never silently connect to some other database.
UNCONFIGURED_DATABASE_URI = "postgresql+psycopg://unconfigured.invalid/unconfigured"

REQUIRED_SETTINGS = ("DATABASE_URL", "SECRET_KEY")


def normalize_database_url(url: str) -> str:
    """Return a SQLAlchemy URL that uses the psycopg 3 driver.

    Platforms usually inject ``postgres://`` or ``postgresql://`` URLs.
    """
    url = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def _env(environ: dict[str, str], name: str) -> str | None:
    value = environ.get(name, "").strip()
    return value or None


def _int_env(environ: dict[str, str], name: str, default: int) -> int:
    value = _env(environ, name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def build_config(environ: dict[str, str] | None = None) -> dict:
    """Build the Flask config mapping from an environment mapping."""
    environ = dict(os.environ if environ is None else environ)

    database_url = _env(environ, "DATABASE_URL")
    secret_key = _env(environ, "SECRET_KEY")
    missing = [name for name in REQUIRED_SETTINGS if _env(environ, name) is None]

    return {
        # A missing SECRET_KEY stays None: Flask sessions and CSRF tokens cannot
        # be created, and the write guard refuses data-changing requests.
        "SECRET_KEY": secret_key,
        "SQLALCHEMY_DATABASE_URI": (
            normalize_database_url(database_url) if database_url else UNCONFIGURED_DATABASE_URI
        ),
        "SQLALCHEMY_ENGINE_OPTIONS": {
            # Re-check pooled connections so a restarted database is reconnected.
            "pool_pre_ping": True,
            "pool_recycle": 300,
            "pool_size": _int_env(environ, "DB_POOL_SIZE", 5),
            "max_overflow": _int_env(environ, "DB_MAX_OVERFLOW", 5),
            "connect_args": {"connect_timeout": _int_env(environ, "DB_CONNECT_TIMEOUT", 5)},
        },
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "WTF_CSRF_ENABLED": True,
        "WTF_CSRF_TIME_LIMIT": None,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": _env(environ, "SESSION_COOKIE_SECURE") != "false",
        "MISSING_SETTINGS": missing,
        "DATABASE_CONFIGURED": database_url is not None,
        "WRITE_ENABLED": not missing,
    }
