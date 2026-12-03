import logging
import socket
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from apiserver.llm.models import ModelLister

KEY = "sk-user-secret-key-9876"
OTHER_KEY = "sk-another-secret-key-5555"
PRIVATE_URL = "http://10.1.2.3:11434/v1"
PASSWORD = "correct-password"

ALL_ENDPOINTS = [
    ("GET", "/api/v1/llm/providers"),
    ("GET", "/api/v1/llm/settings"),
    ("PUT", "/api/v1/llm/settings"),
    ("DELETE", "/api/v1/llm/settings"),
    ("POST", "/api/v1/llm/models"),
]


def login_as(client, username):
    client.cookies.clear()
    response = client.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
    assert response.status_code == 200


@pytest.fixture
def two_user_app(make_app, add_user):
    app = make_app()
    add_user(app, "alice")
    add_user(app, "bob")
    return app


@pytest.fixture
def client(two_user_app):
    with TestClient(two_user_app) as test_client:
        login_as(test_client, "alice")
        yield test_client


def put(client, **body):
    return client.put("/api/v1/llm/settings", json=body)


def openai_body(**overrides):
    body = {"provider": "openai", "model": "gpt-test", "api_key": KEY}
    body.update(overrides)
    return body


def test_all_endpoints_require_a_login(make_app):
    with TestClient(make_app()) as anonymous:
        for method, path in ALL_ENDPOINTS:
            assert anonymous.request(method, path, json={}).status_code == 401, (method, path)


def test_accounts_that_must_change_the_password_get_403(make_app, add_user):
    app = make_app()
    add_user(app, "newbie", must_change=True)
    with TestClient(app) as client:
        login_as(client, "newbie")
        for method, path in ALL_ENDPOINTS:
            assert client.request(method, path, json={}).status_code == 403, (method, path)


def test_providers_lists_the_four_with_their_requirements(client):
    response = client.get("/api/v1/llm/providers")

    assert response.status_code == 200
    providers = {item["id"]: item for item in response.json()}
    assert list(providers) == ["fake", "openai", "openrouter", "custom"]
    assert providers["fake"]["api_key"] == "none" and providers["fake"]["base_url"] == "none"
    assert providers["openai"]["api_key"] == "required"
    assert providers["openai"]["base_url"] == "fixed"
    assert providers["openrouter"]["api_key"] == "required"
    assert providers["custom"]["api_key"] == "optional"
    assert providers["custom"]["base_url"] == "required"
    assert "localhost" in providers["custom"]["base_url_hint"]
    assert providers["openai"]["base_url_hint"] is None
    assert "fixed_base_url" not in providers["openai"]


def test_settings_when_none_saved_is_configured_false(client):
    response = client.get("/api/v1/llm/settings")

    assert response.status_code == 200
    assert response.json()["configured"] is False
    assert response.json()["api_key_set"] is False


def test_put_then_get_returns_the_same_values_with_a_masked_key_only(client):
    saved = put(client, **openai_body())
    fetched = client.get("/api/v1/llm/settings")

    assert saved.status_code == 200
    data = fetched.json()
    assert data["configured"] is True
    assert (data["provider"], data["model"]) == ("openai", "gpt-test")
    assert data["api_key_set"] is True
    assert data["api_key_masked"] == "********9876"
    assert KEY not in saved.text and KEY not in fetched.text
    assert saved.json() == data


@pytest.mark.parametrize(
    "body",
    [
        {"provider": "anthropic", "model": "m", "api_key": KEY},
        {"provider": "openai", "model": "m"},
        {"provider": "openrouter", "model": "m"},
        {"provider": "custom", "model": "m"},
        {"provider": "openai", "model": "m", "api_key": KEY, "base_url": PRIVATE_URL},
        {"provider": "openai", "model": "   ", "api_key": KEY},
        {"provider": "custom", "model": "m", "base_url": "http://169.254.169.254/v1"},
        {"provider": "custom", "model": "m", "base_url": "file:///etc/passwd"},
    ],
)
def test_invalid_settings_are_422_and_never_echo_the_key(client, body):
    response = put(client, **body)

    assert response.status_code == 422
    assert KEY not in response.text
    assert "input" not in str(response.json())
    assert client.get("/api/v1/llm/settings").json()["configured"] is False


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PUT", "/api/v1/llm/settings", {"model": "m", "api_key": KEY}),
        ("PUT", "/api/v1/llm/settings", {"provider": "openai", "api_key": KEY}),
        ("PUT", "/api/v1/llm/settings", {"provider": "openai", "model": "m", "api_key": KEY * 300}),
        ("PUT", "/api/v1/llm/settings", {"provider": "openai", "model": "m", "api_key": 12345}),
        ("POST", "/api/v1/llm/models", {"api_key": KEY}),
        ("POST", "/api/v1/llm/models", {"provider": "openai", "api_key": [KEY]}),
    ],
)
def test_schema_validation_errors_never_echo_the_request_body(client, method, path, body):
    response = client.request(method, path, json=body)

    assert response.status_code == 422
    assert KEY not in response.text
    assert all("input" not in item for item in response.json()["detail"])
    assert all("ctx" not in item for item in response.json()["detail"])


def test_validation_errors_of_other_routes_keep_their_default_shape(client):
    response = client.post("/api/v1/chat/stream", json={"question": ""})

    assert response.status_code == 422
    assert any("input" in item for item in response.json()["detail"])


def test_custom_without_a_key_is_saved_and_reported_as_no_key(client):
    response = put(client, provider="custom", model="llama3", base_url=PRIVATE_URL)

    assert response.status_code == 200
    data = client.get("/api/v1/llm/settings").json()
    assert data["api_key_set"] is False
    assert data["api_key_masked"] is None
    assert data["base_url"] == PRIVATE_URL


def test_omitting_the_key_keeps_it_for_the_same_provider_and_address(client):
    put(client, **openai_body(model="gpt-a"))

    response = put(client, provider="openai", model="gpt-b")

    assert response.status_code == 200
    data = client.get("/api/v1/llm/settings").json()
    assert data["model"] == "gpt-b"
    assert data["api_key_masked"] == "********9876"


def test_changing_provider_or_address_without_a_key_is_422(client):
    put(client, **openai_body())
    assert put(client, provider="openrouter", model="m").status_code == 422

    put(client, provider="custom", model="m", api_key=KEY, base_url=PRIVATE_URL)
    changed = put(client, provider="custom", model="m", base_url="http://10.1.2.4:11434/v1")
    assert changed.status_code == 422
    assert client.get("/api/v1/llm/settings").json()["base_url"] == PRIVATE_URL


def test_delete_removes_the_settings(client):
    put(client, **openai_body())

    assert client.delete("/api/v1/llm/settings").status_code == 204

    assert client.get("/api/v1/llm/settings").json()["configured"] is False


def test_state_changing_calls_with_a_disallowed_origin_are_403(client):
    bad = {"Origin": "http://evil.example"}

    assert client.put("/api/v1/llm/settings", json=openai_body(), headers=bad).status_code == 403
    assert client.delete("/api/v1/llm/settings", headers=bad).status_code == 403
    assert (
        client.post("/api/v1/llm/models", json={"provider": "fake"}, headers=bad).status_code
        == 403
    )
    assert client.get("/api/v1/llm/settings").json()["configured"] is False


def test_the_key_never_reaches_the_server_log(client, caplog):
    with caplog.at_level(logging.DEBUG):
        put(client, **openai_body())
        put(client, provider="openai", model="m", api_key="")
        put(client, provider="anthropic", model="m", api_key=OTHER_KEY)
        client.get("/api/v1/llm/settings")

    assert KEY not in caplog.text
    assert OTHER_KEY not in caplog.text


def test_two_users_do_not_see_each_others_settings(two_user_app):
    with TestClient(two_user_app) as client:
        login_as(client, "alice")
        put(client, **openai_body(model="alice-model"))
        login_as(client, "bob")
        assert client.get("/api/v1/llm/settings").json()["configured"] is False
        put(client, provider="openrouter", model="bob-model", api_key=OTHER_KEY)
        login_as(client, "alice")
        assert client.get("/api/v1/llm/settings").json()["model"] == "alice-model"


def test_allowed_hosts_restrict_custom_addresses_to_422(make_app, add_user):
    app = make_app(llm_allowed_base_url_hosts="llm.corp")
    add_user(app, "alice")
    with TestClient(app) as client:
        login_as(client, "alice")

        outside = put(client, provider="custom", model="m", base_url=PRIVATE_URL)

    assert outside.status_code == 422


# --- 모델 조회 -----------------------------------------------------------------------------


class _Client:
    def __init__(self, names) -> None:
        self.models = SimpleNamespace(list=self._list)
        self._names = names

    async def _list(self):
        return SimpleNamespace(data=[SimpleNamespace(id=n) for n in self._names])


def use_models(app, names):
    lister: ModelLister = app.state.model_lister
    lister._client_factory = lambda **kwargs: _Client(names)


def test_models_endpoint_returns_remote_models(two_user_app):
    use_models(two_user_app, ["llama3:8b", "qwen2.5"])
    with TestClient(two_user_app) as client:
        login_as(client, "alice")
        response = client.post(
            "/api/v1/llm/models", json={"provider": "custom", "base_url": PRIVATE_URL}
        )

    assert response.status_code == 200
    assert response.json() == {
        "models": ["llama3:8b", "qwen2.5"],
        "source": "remote",
        "remote_error": False,
        "auth_failed": False,
    }


def test_models_endpoint_for_fake_is_static(client):
    response = client.post("/api/v1/llm/models", json={"provider": "fake"})

    assert response.status_code == 200
    assert response.json()["models"] == ["fake"]
    assert response.json()["source"] == "static"


def test_models_endpoint_rejects_a_dangerous_address_with_422_and_no_key_echo(client):
    response = client.post(
        "/api/v1/llm/models",
        json={"provider": "custom", "base_url": "http://169.254.169.254/v1", "api_key": KEY},
    )

    assert response.status_code == 422
    assert KEY not in response.text
    assert "169.254.169.254" not in response.text


def test_models_request_does_not_store_the_key(client):
    use_models(client.app, ["gpt-a"])

    client.post("/api/v1/llm/models", json={"provider": "openai", "api_key": KEY})

    assert client.get("/api/v1/llm/settings").json()["configured"] is False


def test_models_endpoint_with_an_unresolvable_name_is_422(client, monkeypatch):
    def failing(host):
        raise socket.gaierror(host)

    monkeypatch.setattr("apiserver.llm.url_policy.default_resolver", failing)
    client.app.state.url_policy._resolver = failing

    response = client.post(
        "/api/v1/llm/models", json={"provider": "custom", "base_url": "http://nope.invalid/v1"}
    )

    assert response.status_code == 422
