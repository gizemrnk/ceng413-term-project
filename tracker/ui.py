"""Shared template helpers: navigation, badges and date formatting."""

from __future__ import annotations

from datetime import datetime

from flask import Flask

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
    {"label": "Test Runs", "endpoint": None, "icon": "play", "section": "test_runs"},
)

PRIORITY_BADGES = {
    "low": "text-bg-secondary",
    "medium": "text-bg-info",
    "high": "text-bg-warning",
    "critical": "text-bg-danger",
}


def priority_badge_class(priority: str | None) -> str:
    return PRIORITY_BADGES.get(priority or "", "text-bg-light")


def format_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m-%d %H:%M")


def register_template_helpers(app: Flask) -> None:
    app.jinja_env.filters["datetime"] = format_datetime
    app.jinja_env.globals["priority_badge_class"] = priority_badge_class
    app.jinja_env.globals["NAV_ITEMS"] = NAV_ITEMS
