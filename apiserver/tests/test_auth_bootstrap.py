import logging

import pytest
from conftest import TEST_MASTER_KEY
from fastapi.testclient import TestClient

from apiserver.core.config import Settings
from apiserver.main import create_app

ADMIN_PASSWORD = "initial-admin-pw"


def make_settings(tmp_path=None, **overrides) -> Settings:
    values = dict(
        _env_file=None,
        llm_provider="fake",
        settings_encryption_key=TEST_MASTER_KEY,
        database_path=":memory:" if tmp_path is None else str(tmp_path / "app.db"),
        password_hash_time_cost=1,
        password_hash_memory_kib=32,
        admin_username="root",
        admin_password=ADMIN_PASSWORD,
    )
    values.update(overrides)
    return Settings(**values)


def login(client, username="root", password=ADMIN_PASSWORD):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def test_admin_is_created_when_none_exists_and_must_change_the_password():
    app = create_app(settings=make_settings())

    user = app.state.auth.users.get_by_username("root")

    assert user is not None
    assert user.role == "admin"
    assert user.must_change_password is True
    assert user.is_active is True


def test_the_environment_credentials_can_log_in():
    app = create_app(settings=make_settings())

    with TestClient(app) as client:
        response = login(client)

        assert response.status_code == 200
        assert response.json()["role"] == "admin"
        assert response.json()["must_change_password"] is True


def test_existing_admin_makes_the_environment_values_ignored(tmp_path):
    first = create_app(settings=make_settings(tmp_path))
    with TestClient(first) as client:
        login(client)
        changed = client.post(
            "/api/v1/auth/password",
            json={"current_password": ADMIN_PASSWORD, "new_password": "changed-by-admin"},
        )
        assert changed.status_code == 204
    first.state.auth.db.close()

    second = create_app(settings=make_settings(tmp_path))  # 같은 환경변수로 재기동
    with TestClient(second) as client:
        assert login(client, password="changed-by-admin").status_code == 200
        client.cookies.clear()
        assert login(client, password=ADMIN_PASSWORD).status_code == 401
    second.state.auth.db.close()


def test_a_different_admin_username_does_not_create_another_account(tmp_path):
    first = create_app(settings=make_settings(tmp_path))
    first.state.auth.db.close()

    second = create_app(settings=make_settings(tmp_path, admin_username="someone-else"))
    try:
        usernames = [u.username for u in second.state.auth.users.list_all()]
        assert usernames == ["root"]
    finally:
        second.state.auth.db.close()


def test_a_seven_character_password_refuses_to_start_and_does_not_echo_it():
    settings = make_settings(admin_password="1234567")

    with pytest.raises(ValueError) as exc_info:
        create_app(settings=settings)

    message = str(exc_info.value)
    assert "ADMIN_PASSWORD" in message
    assert "8" in message
    assert "1234567" not in message


def test_an_eight_character_password_is_accepted():
    app = create_app(settings=make_settings(admin_password="12345678"))

    assert app.state.auth.users.get_by_username("root") is not None


def test_no_admin_and_no_environment_values_refuses_to_start():
    settings = make_settings(admin_username=None, admin_password=None)

    with pytest.raises(ValueError) as exc_info:
        create_app(settings=settings)

    message = str(exc_info.value)
    assert "ADMIN_USERNAME" in message
    assert "ADMIN_PASSWORD" in message


def test_only_one_of_the_two_values_refuses_to_start():
    settings = make_settings(admin_password=None)

    with pytest.raises(ValueError) as exc_info:
        create_app(settings=settings)

    assert "ADMIN_PASSWORD" in str(exc_info.value)


def test_existing_admin_lets_the_server_start_without_environment_values(tmp_path):
    first = create_app(settings=make_settings(tmp_path))
    first.state.auth.db.close()

    second = create_app(settings=make_settings(tmp_path, admin_username=None, admin_password=None))

    assert second.state.auth.users.count_admins() == 1
    second.state.auth.db.close()


def test_an_inactive_admin_still_counts_so_the_environment_is_not_a_back_door(tmp_path):
    first = create_app(settings=make_settings(tmp_path))
    admin = first.state.auth.users.get_by_username("root")
    first.state.auth.users.set_active(admin.id, False)
    first.state.auth.db.close()

    second = create_app(settings=make_settings(tmp_path, admin_username="newroot"))
    try:
        assert second.state.auth.users.get_by_username("newroot") is None
    finally:
        second.state.auth.db.close()


def test_startup_log_has_the_username_but_never_the_password(caplog):
    with caplog.at_level(logging.DEBUG):
        create_app(settings=make_settings())

    assert ADMIN_PASSWORD not in caplog.text
    assert "root" in caplog.text


def test_bootstrap_can_be_skipped_for_contract_generation():
    app = create_app(
        settings=make_settings(admin_username=None, admin_password=None),
        bootstrap_admin=False,
    )

    assert app.state.auth.users.count_admins() == 0
