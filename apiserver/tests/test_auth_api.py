import logging

import pytest
from conftest import TEST_MASTER_KEY
from fastapi.testclient import TestClient

from apiserver.core.config import Settings
from apiserver.main import create_app

PASSWORD = "correct-password"


def make_settings(**overrides) -> Settings:
    values = dict(
        _env_file=None,
        llm_provider="fake",
        settings_encryption_key=TEST_MASTER_KEY,
        database_path=":memory:",
        password_hash_time_cost=1,
        password_hash_memory_kib=32,
        session_cookie_name="session",
    )
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def app():
    return create_app(settings=make_settings(), bootstrap_admin=False)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def add_user(app, username="alice", role="user", must_change=False, password=PASSWORD):
    container = app.state.auth
    return container.users.create(
        username,
        container.passwords.hash(password),
        role,
        must_change_password=must_change,
        now=1,
    )


def login(client, username="alice", password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def test_login_success_sets_an_httponly_cookie_and_hides_secrets(app, client):
    add_user(app)

    response = login(client)

    assert response.status_code == 200
    set_cookie = response.headers["set-cookie"]
    assert set_cookie.startswith("session=")
    assert "httponly" in set_cookie.lower()
    token = client.cookies.get("session")
    assert token
    assert token not in response.text
    assert PASSWORD not in response.text


def test_wrong_password_is_401_without_a_cookie(app, client):
    add_user(app)

    response = login(client, password="wrong-password")

    assert response.status_code == 401
    assert "set-cookie" not in response.headers


def test_unknown_user_and_wrong_password_have_identical_bodies(app, client):
    add_user(app)

    wrong_password = login(client, password="wrong-password")
    unknown_user = login(client, username="nobody")

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


def test_me_returns_username_role_and_change_flag_without_hash(app, client):
    add_user(app, role="admin")
    login(client)

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "alice"
    assert body["role"] == "admin"
    assert body["must_change_password"] is False
    assert set(body) == {"username", "role", "must_change_password"}
    assert PASSWORD not in response.text
    assert "hash" not in response.text.lower()
    assert "argon2" not in response.text


def test_logout_invalidates_the_session(app, client):
    add_user(app)
    login(client)
    token = client.cookies.get("session")

    assert client.post("/api/v1/auth/logout").status_code == 204

    client.cookies.set("session", token)
    assert client.get("/api/v1/auth/me").status_code == 401


def test_me_without_a_session_is_401(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_forged_cookie_is_401(client):
    client.cookies.set("session", "forged-session-value")

    assert client.get("/api/v1/auth/me").status_code == 401


def test_change_password_success_flow(app, client):
    add_user(app)
    login(client)

    response = client.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "brand-new-password"},
    )

    assert response.status_code == 204
    client.cookies.clear()
    assert login(client).status_code == 401
    assert login(client, password="brand-new-password").status_code == 200


def test_change_password_rejects_a_seven_character_password(app, client):
    add_user(app)
    login(client)

    response = client.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "1234567"},
    )

    assert response.status_code == 422


def test_change_password_accepts_eight_digits(app, client):
    add_user(app)
    login(client)

    response = client.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "12345678"},
    )

    assert response.status_code == 204


def test_change_password_with_a_wrong_current_password_is_401(app, client):
    add_user(app)
    login(client)

    response = client.post(
        "/api/v1/auth/password",
        json={"current_password": "wrong-current", "new_password": "brand-new-password"},
    )

    assert response.status_code == 401
    client.cookies.clear()
    assert login(client).status_code == 200


def test_changing_the_password_invalidates_other_sessions(app):
    add_user(app)
    with TestClient(app) as first, TestClient(app) as second:
        login(first)
        login(second)

        first.post(
            "/api/v1/auth/password",
            json={"current_password": PASSWORD, "new_password": "brand-new-password"},
        )

        assert first.get("/api/v1/auth/me").status_code == 200
        assert second.get("/api/v1/auth/me").status_code == 401


def test_five_failures_lock_the_account_with_429_and_retry_after(app, client):
    add_user(app)

    for _ in range(5):
        assert login(client, password="wrong-password").status_code == 401
    response = login(client)

    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0
    assert response.json()["detail"]["code"] == "account_locked"


def test_must_change_password_can_still_use_me_and_change_the_password(app, client):
    add_user(app, must_change=True)
    login(client)

    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.get("/api/v1/auth/me").json()["must_change_password"] is True

    changed = client.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "brand-new-password"},
    )
    assert changed.status_code == 204
    assert client.get("/api/v1/auth/me").json()["must_change_password"] is False


def test_must_change_password_can_still_log_out(app, client):
    add_user(app, must_change=True)
    login(client)

    assert client.post("/api/v1/auth/logout").status_code == 204


def test_failed_login_log_has_the_username_but_never_the_password(app, client, caplog):
    add_user(app)

    with caplog.at_level(logging.DEBUG):
        login(client, password="very-secret-attempt")

    assert "very-secret-attempt" not in caplog.text
    assert "alice" in caplog.text


def test_error_bodies_never_contain_secrets(app, client):
    add_user(app)

    for response in (
        login(client, password="very-secret-attempt"),
        client.get("/api/v1/auth/me"),
    ):
        text = response.text.lower()
        assert "very-secret-attempt" not in text
        assert "argon2" not in text
        assert "traceback" not in text


def test_inactive_user_cannot_log_in(app, client):
    user = add_user(app)
    app.state.auth.users.set_active(user.id, False)

    assert login(client).status_code == 401
