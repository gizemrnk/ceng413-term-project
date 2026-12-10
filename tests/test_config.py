from tracker.config import UNCONFIGURED_DATABASE_URI, build_config, normalize_database_url


def test_normalize_database_url_uses_psycopg_driver():
    assert normalize_database_url("postgres://u@h/db") == "postgresql+psycopg://u@h/db"
    assert normalize_database_url("postgresql://u@h/db") == "postgresql+psycopg://u@h/db"
    assert normalize_database_url("postgresql+psycopg://u@h/db") == "postgresql+psycopg://u@h/db"


def test_complete_config_enables_writes():
    config = build_config({"DATABASE_URL": "postgres://u@h/db", "SECRET_KEY": "x"})
    assert config["MISSING_SETTINGS"] == []
    assert config["WRITE_ENABLED"] is True
    assert config["DATABASE_CONFIGURED"] is True
    assert config["WTF_CSRF_ENABLED"] is True
    assert config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql+psycopg://")


def test_missing_settings_have_no_fallback_secret():
    config = build_config({})
    assert config["MISSING_SETTINGS"] == ["DATABASE_URL", "SECRET_KEY"]
    assert config["WRITE_ENABLED"] is False
    assert config["SECRET_KEY"] is None
    # CSRF protection stays on even when the configuration is incomplete.
    assert config["WTF_CSRF_ENABLED"] is True
    assert config["SQLALCHEMY_DATABASE_URI"] == UNCONFIGURED_DATABASE_URI


def test_blank_values_count_as_missing():
    config = build_config({"DATABASE_URL": "  ", "SECRET_KEY": ""})
    assert config["MISSING_SETTINGS"] == ["DATABASE_URL", "SECRET_KEY"]


def test_numeric_settings_fall_back_on_invalid_values():
    config = build_config({"DB_POOL_SIZE": "abc", "DB_CONNECT_TIMEOUT": "7"})
    options = config["SQLALCHEMY_ENGINE_OPTIONS"]
    assert options["pool_size"] == 5
    assert options["connect_args"]["connect_timeout"] == 7


def test_secure_cookie_can_be_disabled_for_local_http():
    assert build_config({})["SESSION_COOKIE_SECURE"] is True
    assert build_config({"SESSION_COOKIE_SECURE": "false"})["SESSION_COOKIE_SECURE"] is False
