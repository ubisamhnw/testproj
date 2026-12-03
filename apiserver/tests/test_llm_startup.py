import pytest
from cryptography.fernet import Fernet

from apiserver.main import create_app
from conftest import TEST_MASTER_KEY, make_test_settings


def test_missing_master_key_fails_startup_with_guidance():
    settings = make_test_settings(settings_encryption_key=None)

    with pytest.raises(ValueError) as exc_info:
        create_app(settings=settings, bootstrap_admin=False)

    message = str(exc_info.value)
    assert "SETTINGS_ENCRYPTION_KEY" in message
    assert "Fernet.generate_key" in message


def test_malformed_master_key_fails_startup_without_leaking_value():
    secret = "definitely-not-a-fernet-key"
    settings = make_test_settings(settings_encryption_key=secret)

    with pytest.raises(ValueError) as exc_info:
        create_app(settings=settings, bootstrap_admin=False)

    assert "SETTINGS_ENCRYPTION_KEY" in str(exc_info.value)
    assert secret not in str(exc_info.value)


def test_valid_master_key_starts_the_app():
    app = create_app(
        settings=make_test_settings(settings_encryption_key=Fernet.generate_key().decode()),
        bootstrap_admin=False,
    )
    try:
        assert app.state.settings.settings_encryption_key is not None
    finally:
        app.state.auth.db.close()


def test_fixed_test_master_key_is_valid():
    app = create_app(
        settings=make_test_settings(settings_encryption_key=TEST_MASTER_KEY),
        bootstrap_admin=False,
    )
    app.state.auth.db.close()


def test_startup_failure_closes_the_database(monkeypatch):
    from apiserver.auth import db as db_module

    opened = []
    real_database = db_module.Database

    class TrackingDatabase(real_database):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.closed = False
            opened.append(self)

        def close(self):
            self.closed = True
            super().close()

    monkeypatch.setattr("apiserver.auth.container.Database", TrackingDatabase)

    with pytest.raises(ValueError):
        create_app(
            settings=make_test_settings(settings_encryption_key="broken"),
            bootstrap_admin=False,
        )

    assert all(database.closed for database in opened)
