from tests.conftest import make_app
from tracker.config import UNCONFIGURED_DATABASE_URI


def test_healthz_is_always_ok(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_readyz_ok_when_configured_and_database_reachable(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.get_json()["checks"] == {"config": "ok", "database": "ok"}


def test_readyz_503_lists_missing_setting_names_only(migrated_database):
    app = make_app(SECRET_KEY=None, MISSING_SETTINGS=["SECRET_KEY"], WRITE_ENABLED=False)
    response = app.test_client().get("/readyz")
    assert response.status_code == 503
    body = response.get_json()
    assert body["status"] == "not_ready"
    assert body["missing_settings"] == ["SECRET_KEY"]
    assert body["checks"]["config"] == "missing"


def test_readyz_503_when_database_not_configured():
    app = make_app(
        SQLALCHEMY_DATABASE_URI=UNCONFIGURED_DATABASE_URI,
        DATABASE_CONFIGURED=False,
        MISSING_SETTINGS=["DATABASE_URL"],
        WRITE_ENABLED=False,
    )
    client = app.test_client()
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.get_json()["checks"]["database"] == "unavailable"
    # Liveness is independent of configuration.
    assert client.get("/healthz").status_code == 200


def test_readyz_503_when_database_unreachable():
    app = make_app(SQLALCHEMY_DATABASE_URI=UNCONFIGURED_DATABASE_URI)
    response = app.test_client().get("/readyz")
    assert response.status_code == 503
    body = response.get_json()
    assert body["checks"]["database"] == "unavailable"
    assert "unconfigured.invalid" not in response.get_data(as_text=True)


def test_health_endpoints_ignore_csrf(migrated_database):
    app = make_app(WTF_CSRF_ENABLED=True)
    client = app.test_client()
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200
