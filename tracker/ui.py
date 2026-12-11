"""Shared template helpers: navigation, badges and date formatting."""

from __future__ import annotations

from datetime import datetime

from flask import Flask

from tracker.sprints.board import BOARD_COLUMNS

# Sidebar entries. Modules owned by later team members are listed with
# ``endpoint=None`` and shown as "Soon" until they are implemented.
NAV_ITEMS = (
    {"label": "Dashboard", "endpoint": "main.index", "icon": "grid", "section": "main"},
    {"label": "Projects", "endpoint": "projects.index", "icon": "folder", "section": "projects"},
    {"label": "Epics", "endpoint": "epics.index", "icon": "layers", "section": "epics"},
    {
        "label": "Requirements",
        "endpoint": "requirements.index",
        "icon": "list",
        "section": "requirements",
    },
    {"label": "Sprints", "endpoint": "sprints.index", "icon": "calendar", "section": "sprints"},
    {
        "label": "Test Cases",
        "endpoint": "test_cases.index",
        "icon": "check",
        "section": "test_cases",
    },
    {"label": "Test Runs", "endpoint": "test_runs.index", "icon": "play", "section": "test_runs"},
    {
        "label": "Traceability",
        "endpoint": "traceability.index",
        "icon": "link",
        "section": "traceability",
    },
)

PRIORITY_BADGES = {
    "low": "text-bg-secondary",
    "medium": "text-bg-info",
    "high": "text-bg-warning",
    "critical": "text-bg-danger",
}


# Step result / test case status -> (label, tone for the status_badge macro).
RESULT_BADGES = {
    "passed": ("Passed", "success"),
    "failed": ("Failed", "danger"),
    "not_run": ("Not run", "secondary"),
}
# Derived requirement status -> (label, tone). Same keys and labels as the sprint board.
REQUIREMENT_BADGES = {key: (label, tone) for key, label, tone in BOARD_COLUMNS}


def priority_badge_class(priority: str | None) -> str:
    return PRIORITY_BADGES.get(priority or "", "text-bg-light")


def result_meta(result: str | None) -> tuple[str, str]:
    """(label, tone) of a step result or test case status."""
    return RESULT_BADGES.get(result or "", (result or "", "secondary"))


def requirement_status_meta(status: str | None) -> tuple[str, str]:
    """(label, tone) of a derived requirement status."""
    return REQUIREMENT_BADGES.get(status or "", (status or "", "secondary"))


def format_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m-%d %H:%M")


def register_template_helpers(app: Flask) -> None:
    app.jinja_env.filters["datetime"] = format_datetime
    app.jinja_env.globals["priority_badge_class"] = priority_badge_class
    app.jinja_env.globals["result_meta"] = result_meta
    app.jinja_env.globals["requirement_status_meta"] = requirement_status_meta
    app.jinja_env.globals["NAV_ITEMS"] = NAV_ITEMS
