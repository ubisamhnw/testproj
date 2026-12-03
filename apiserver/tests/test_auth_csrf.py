import pytest
from conftest import TEST_MASTER_KEY
from fastapi.testclient import TestClient

from apiserver.core.config import Settings
from apiserver.main import create_app

PASSWORD = "correct-password"
ALLOWED = "http://localhost:5173"


@pytest.fixture
def app():
    settings = Settings(
        _env_file=None,
        llm_provider="fake",
        settings_encryption_key=TEST_MASTER_KEY,
        database_path=":memory:",
        password_hash_time_cost=1,
        password_hash_memory_kib=32,
        allowed_origins=[ALLOWED],
    )
    app = create_app(settings=settings, bootstrap_admin=False)
    container = app.state.auth
    container.users.create(
        "alice", container.passwords.hash(PASSWORD), "user", must_change_password=False, now=1
    )
    return app


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def login(client, origin=None):
    headers = {"Origin": origin} if origin else {}
    return client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": PASSWORD},
        headers=headers,
    )


def test_post_from_a_disallowed_origin_is_403(client):
    response = login(client, origin="http://evil.example")

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "origin_not_allowed"
    assert "set-cookie" not in response.headers


def test_post_from_an_allowed_origin_passes(client):
    assert login(client, origin=ALLOWED).status_code == 200


def test_origin_comparison_ignores_case_and_trailing_parts(client):
    assert login(client, origin="HTTP://LOCALHOST:5173").status_code == 200


def test_a_different_port_is_a_different_origin(client):
    assert login(client, origin="http://localhost:9999").status_code == 403


def test_post_without_an_origin_header_passes(client):
    assert login(client).status_code == 200


def test_get_is_not_checked(client):
    login(client)

    response = client.get("/api/v1/auth/me", headers={"Origin": "http://evil.example"})

    assert response.status_code == 200


def test_other_state_changing_endpoints_are_checked_too(client):
    login(client)

    response = client.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "brand-new-password"},
        headers={"Origin": "http://evil.example"},
    )

    assert response.status_code == 403
    # 거부됐으므로 비밀번호는 바뀌지 않았다.
    client.cookies.clear()
    assert login(client).status_code == 200


def test_logout_from_a_disallowed_origin_is_403(client):
    login(client)

    response = client.post("/api/v1/auth/logout", headers={"Origin": "http://evil.example"})

    assert response.status_code == 403
