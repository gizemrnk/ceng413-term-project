from unittest import mock

from tests.conftest import make_app
from tracker import boot
from tracker.config import UNCONFIGURED_DATABASE_URI
from tracker.ui import format_datetime, priority_badge_class


def test_dashboard_overview(client, make_epic):
    from tracker.requirements.services import create_requirement

    epic = make_epic()
    create_requirement(epic.project_id, epic.id, "Shown on dashboard")
    page = client.get("/")
    assert page.status_code == 200
    assert b"Shown on dashboard" in page.data
    assert b"Active projects" in page.data


def test_dashboard_empty_state(client):
    assert b"No requirements yet" in client.get("/").data


def test_dashboard_when_database_unreachable():
    app = make_app(SQLALCHEMY_DATABASE_URI=UNCONFIGURED_DATABASE_URI)
    page = app.test_client().get("/")
    assert page.status_code == 200
    assert b"Database unavailable" in page.data


def test_pages_show_503_when_database_unreachable():
    app = make_app(SQLALCHEMY_DATABASE_URI=UNCONFIGURED_DATABASE_URI)
    response = app.test_client().get("/projects")
    assert response.status_code == 503
    assert b"cannot be reached" in response.data


def test_unknown_page_is_404(client):
    assert client.get("/does-not-exist").status_code == 404


def test_ui_helpers():
    assert priority_badge_class("critical") == "text-bg-danger"
    assert priority_badge_class(None) == "text-bg-light"
    assert format_datetime(None) == ""


def test_boot_skips_migrations_without_database():
    app = make_app(DATABASE_CONFIGURED=False)
    upgrade = mock.Mock()
    assert boot.run_migrations(app, upgrade, attempts=3, delay=0) is True
    upgrade.assert_not_called()


def test_boot_retries_then_succeeds(migrated_database):
    app = make_app()
    upgrade = mock.Mock(side_effect=[ConnectionError("down"), None])
    sleep = mock.Mock()
    assert boot.run_migrations(app, upgrade, attempts=3, delay=2, sleep=sleep) is True
    assert upgrade.call_count == 2
    sleep.assert_called_once_with(2)


def test_boot_gives_up_after_attempts(migrated_database):
    app = make_app()
    upgrade = mock.Mock(side_effect=ConnectionError("down"))
    assert boot.run_migrations(app, upgrade, attempts=2, delay=0, sleep=mock.Mock()) is False
    assert upgrade.call_count == 2


def test_boot_main_execs_gunicorn(monkeypatch, migrated_database):
    monkeypatch.setattr(boot, "run_migrations", lambda *a, **k: True)
    execvp = mock.Mock()
    monkeypatch.setattr(boot.os, "execvp", execvp)
    boot.main()
    execvp.assert_called_once_with("gunicorn", boot.GUNICORN_ARGS)


def test_boot_main_exits_when_migrations_fail(monkeypatch, migrated_database):
    monkeypatch.setattr(boot, "run_migrations", lambda *a, **k: False)
    monkeypatch.setattr(boot.os, "execvp", mock.Mock())
    try:
        boot.main()
    except SystemExit as exit_:
        assert exit_.code == 1
    else:  # pragma: no cover
        raise AssertionError("expected SystemExit")


def test_int_env_fallback(monkeypatch):
    monkeypatch.setenv("MIGRATION_MAX_ATTEMPTS", "many")
    assert boot._int_env("MIGRATION_MAX_ATTEMPTS", 5) == 5
