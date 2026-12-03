import pytest
from conftest import TEST_MASTER_KEY
from fastapi.testclient import TestClient

from apiserver.core.config import Settings
from apiserver.main import create_app


@pytest.fixture
def app():
    settings = Settings(
        _env_file=None,
        llm_provider="fake",
        settings_encryption_key=TEST_MASTER_KEY,
        database_path=":memory:",
        password_hash_time_cost=1,
        password_hash_memory_kib=32,
    )
    return create_app(settings=settings, bootstrap_admin=False)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def test_health_returns_ok(client):
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["content-type"].startswith("application/json")


def test_health_requires_no_authentication(client):
    response = client.get("/api/v1/health", headers={})

    assert response.status_code == 200


def test_health_without_version_prefix_is_not_found(client):
    response = client.get("/health")

    assert response.status_code == 404


def test_health_rejects_post(client):
    response = client.post("/api/v1/health")

    assert response.status_code == 405


def test_health_works_without_a_session_cookie(client):
    client.cookies.clear()

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_works_for_an_account_that_must_change_the_password(app, client):
    container = app.state.auth
    container.users.create(
        "newbie",
        container.passwords.hash("temporary-password"),
        "user",
        must_change_password=True,
        now=1,
    )
    login = client.post(
        "/api/v1/auth/login", json={"username": "newbie", "password": "temporary-password"}
    )
    assert login.status_code == 200
    assert login.json()["must_change_password"] is True

    response = client.get("/api/v1/health")

    assert response.status_code == 200


def test_health_ignores_a_forged_session_cookie(client):
    client.cookies.set("session", "forged-session-value")

    assert client.get("/api/v1/health").status_code == 200


def test_health_does_not_touch_the_database(app, client):
    app.state.auth.db.close()

    assert client.get("/api/v1/health").status_code == 200
