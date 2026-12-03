import pytest
from conftest import TEST_MASTER_KEY
from fastapi.testclient import TestClient

from apiserver.core.config import Settings
from apiserver.main import create_app

PASSWORD = "correct-password"
TEMP_PASSWORD = "temporary-password"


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


def add_user(app, username, role="user", must_change=False, password=PASSWORD):
    container = app.state.auth
    return container.users.create(
        username,
        container.passwords.hash(password),
        role,
        must_change_password=must_change,
        now=1,
    )


def login(client, username, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


@pytest.fixture
def admin(app):
    add_user(app, "boss", role="admin")
    with TestClient(app) as client:
        assert login(client, "boss").status_code == 200
        yield client


@pytest.fixture
def anonymous(app):
    with TestClient(app) as client:
        yield client


ADMIN_ENDPOINTS = [
    ("get", "/api/v1/admin/users", None),
    ("post", "/api/v1/admin/users", {"username": "x", "password": "12345678", "role": "user"}),
    ("post", "/api/v1/admin/users/1/active", {"active": False}),
    ("post", "/api/v1/admin/users/1/password", {"password": "12345678"}),
]


def call(client, method, path, body):
    return getattr(client, method)(path, **({"json": body} if body is not None else {}))


@pytest.mark.parametrize("method,path,body", ADMIN_ENDPOINTS)
def test_a_regular_user_gets_403_on_every_admin_endpoint(app, method, path, body):
    add_user(app, "alice")
    with TestClient(app) as client:
        login(client, "alice")
        assert call(client, method, path, body).status_code == 403


@pytest.mark.parametrize("method,path,body", ADMIN_ENDPOINTS)
def test_anonymous_gets_401_on_every_admin_endpoint(anonymous, method, path, body):
    assert call(anonymous, method, path, body).status_code == 401


def test_an_admin_who_must_change_the_password_cannot_manage_accounts(app):
    add_user(app, "boss", role="admin", must_change=True)
    with TestClient(app) as client:
        login(client, "boss")
        assert client.get("/api/v1/admin/users").status_code == 403


def test_list_shows_the_fields_and_never_a_hash(app, admin):
    add_user(app, "alice")

    response = admin.get("/api/v1/admin/users")

    assert response.status_code == 200
    users = {u["username"]: u for u in response.json()}
    assert set(users) == {"boss", "alice"}
    assert users["alice"] == {
        "id": users["alice"]["id"],
        "username": "alice",
        "role": "user",
        "is_active": True,
        "must_change_password": False,
    }
    assert "argon2" not in response.text
    assert "hash" not in response.text.lower()


def test_create_returns_201_and_requires_a_password_change(app, admin):
    response = admin.post(
        "/api/v1/admin/users",
        json={"username": "carol", "password": TEMP_PASSWORD, "role": "user"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "carol"
    assert body["must_change_password"] is True
    assert body["is_active"] is True
    assert TEMP_PASSWORD not in response.text

    with TestClient(app) as client:
        assert login(client, "carol", TEMP_PASSWORD).status_code == 200


def test_duplicate_username_ignoring_case_is_409(app, admin):
    add_user(app, "alice")

    response = admin.post(
        "/api/v1/admin/users",
        json={"username": "Alice", "password": TEMP_PASSWORD, "role": "user"},
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"username": "dave", "password": "1234567", "role": "user"},
        {"username": "dave", "password": TEMP_PASSWORD, "role": "superuser"},
        {"username": "", "password": TEMP_PASSWORD, "role": "user"},
        {"password": TEMP_PASSWORD, "role": "user"},
    ],
)
def test_invalid_create_input_is_422(admin, body):
    assert admin.post("/api/v1/admin/users", json=body).status_code == 422


def test_create_accepts_an_eight_digit_password(app, admin):
    response = admin.post(
        "/api/v1/admin/users",
        json={"username": "erin", "password": "12345678", "role": "user"},
    )

    assert response.status_code == 201


def test_there_is_no_public_signup(anonymous):
    response = anonymous.post(
        "/api/v1/admin/users",
        json={"username": "mallory", "password": TEMP_PASSWORD, "role": "admin"},
    )

    assert response.status_code == 401


def test_deactivating_revokes_sessions_immediately_and_blocks_login(app, admin):
    alice = add_user(app, "alice")
    with TestClient(app) as alice_client:
        login(alice_client, "alice")
        assert alice_client.get("/api/v1/auth/me").status_code == 200

        response = admin.post(f"/api/v1/admin/users/{alice.id}/active", json={"active": False})

        assert response.status_code == 200
        assert response.json()["is_active"] is False
        assert alice_client.get("/api/v1/auth/me").status_code == 401
        alice_client.cookies.clear()
        assert login(alice_client, "alice").status_code == 401


def test_reactivating_allows_login_again(app, admin):
    alice = add_user(app, "alice")
    admin.post(f"/api/v1/admin/users/{alice.id}/active", json={"active": False})

    response = admin.post(f"/api/v1/admin/users/{alice.id}/active", json={"active": True})

    assert response.status_code == 200
    with TestClient(app) as client:
        assert login(client, "alice").status_code == 200


def test_an_admin_cannot_deactivate_themselves(app, admin):
    boss = app.state.auth.users.get_by_username("boss")
    add_user(app, "second", role="admin")

    response = admin.post(f"/api/v1/admin/users/{boss.id}/active", json={"active": False})

    assert response.status_code == 409
    assert app.state.auth.users.get_by_id(boss.id).is_active is True


def test_the_last_active_admin_cannot_be_deactivated(app, admin):
    other = add_user(app, "other-admin", role="admin")
    with TestClient(app) as other_client:
        login(other_client, "other-admin")
        boss = app.state.auth.users.get_by_username("boss")
        # other-admin 이 boss 를 비활성화하면 other-admin 만 남는다(허용).
        assert (
            other_client.post(
                f"/api/v1/admin/users/{boss.id}/active", json={"active": False}
            ).status_code
            == 200
        )
        # 이제 other-admin 은 마지막 활성 관리자라 자기 자신도, 다른 방법으로도 막혀야 한다.
        assert app.state.auth.users.count_active_admins() == 1
        response = other_client.post(
            f"/api/v1/admin/users/{other.id}/active", json={"active": False}
        )
        assert response.status_code == 409


def test_deactivating_the_last_active_admin_is_refused_even_by_another_admin_session(app):
    # 비활성 관리자가 이미 있고 활성 관리자는 한 명인 상태에서, 그 한 명을 막는다.
    add_user(app, "boss", role="admin")
    inactive = add_user(app, "old-admin", role="admin")
    app.state.auth.users.set_active(inactive.id, False)
    boss = app.state.auth.users.get_by_username("boss")

    with TestClient(app) as client:
        login(client, "boss")
        response = client.post(f"/api/v1/admin/users/{boss.id}/active", json={"active": False})

        assert response.status_code == 409


def test_reset_password_lets_the_user_in_with_the_temporary_one(app, admin):
    alice = add_user(app, "alice")
    with TestClient(app) as alice_client:
        login(alice_client, "alice")

        response = admin.post(
            f"/api/v1/admin/users/{alice.id}/password", json={"password": TEMP_PASSWORD}
        )

        assert response.status_code == 200
        assert response.json()["must_change_password"] is True
        assert TEMP_PASSWORD not in response.text
        # 기존 세션은 무효가 된다.
        assert alice_client.get("/api/v1/auth/me").status_code == 401

    with TestClient(app) as fresh:
        assert login(fresh, "alice", PASSWORD).status_code == 401
        response = login(fresh, "alice", TEMP_PASSWORD)
        assert response.status_code == 200
        assert response.json()["must_change_password"] is True


def test_reset_password_unlocks_a_locked_account(app, admin):
    alice = add_user(app, "alice")
    with TestClient(app) as client:
        for _ in range(5):
            assert login(client, "alice", "wrong-password").status_code == 401
        assert login(client, "alice").status_code == 429

        admin.post(f"/api/v1/admin/users/{alice.id}/password", json={"password": TEMP_PASSWORD})

        assert login(client, "alice", TEMP_PASSWORD).status_code == 200


def test_reset_password_enforces_the_policy(app, admin):
    alice = add_user(app, "alice")

    response = admin.post(f"/api/v1/admin/users/{alice.id}/password", json={"password": "1234567"})

    assert response.status_code == 422


def test_unknown_user_is_404(admin):
    assert admin.post("/api/v1/admin/users/9999/active", json={"active": False}).status_code == 404
    assert (
        admin.post("/api/v1/admin/users/9999/password", json={"password": TEMP_PASSWORD}).status_code
        == 404
    )


def test_there_is_no_delete_endpoint(app, admin):
    alice = add_user(app, "alice")

    assert admin.delete(f"/api/v1/admin/users/{alice.id}").status_code in (404, 405)
    assert app.state.auth.users.get_by_id(alice.id) is not None
    methods = {
        method
        for route in app.routes
        if getattr(route, "path", "").startswith("/api/v1/admin")
        for method in getattr(route, "methods", set())
    }
    assert "DELETE" not in methods
