import socket
from types import SimpleNamespace

import httpx
import openai
import pytest
from conftest import TEST_MASTER_KEY

from apiserver.auth.db import Database
from apiserver.auth.repository import UserRepository
from apiserver.llm.crypto import KeyCipher
from apiserver.llm.models import ModelLister
from apiserver.llm.repository import LLMSettingsRepository
from apiserver.llm.service import LLMSettingsService, SettingsValidationError
from apiserver.llm.url_policy import BaseUrlPolicy

pytestmark = pytest.mark.anyio

KEY = "sk-user-secret-key-9876"
PRIVATE_URL = "http://10.1.2.3:11434/v1"


class FakeClient:
    """`AsyncOpenAI` 대역. 만들어질 때의 인자를 기록하고, models.list() 결과나 예외를 돌려준다."""

    def __init__(self, behavior, **kwargs) -> None:
        self.kwargs = kwargs
        self._behavior = behavior
        self.models = SimpleNamespace(list=self._list)
        self.listed = False

    async def _list(self):
        self.listed = True
        if isinstance(self._behavior, Exception):
            raise self._behavior
        return SimpleNamespace(data=[SimpleNamespace(id=name) for name in self._behavior])


class Factory:
    def __init__(self, behavior=()) -> None:
        self.behavior = behavior
        self.clients: list[FakeClient] = []

    def __call__(self, **kwargs):
        client = FakeClient(self.behavior, **kwargs)
        self.clients.append(client)
        return client


def _status_error(cls, status):
    request = httpx.Request("GET", "http://x/v1/models")
    response = httpx.Response(status, request=request, json={"error": {"message": f"leak {KEY}"}})
    return cls(f"leak {KEY}", response=response, body=None)


@pytest.fixture
def env():
    db = Database(":memory:")
    cipher = KeyCipher(TEST_MASTER_KEY)
    policy = BaseUrlPolicy(resolver=lambda host: (_ for _ in ()).throw(socket.gaierror(host)))
    repo = LLMSettingsRepository(db)
    service = LLMSettingsService(repo=repo, cipher=cipher, url_policy=policy)
    alice = UserRepository(db).create("alice", "hash", "user", must_change_password=False, now=1)
    factory = Factory()
    lister = ModelLister(
        repo=repo, cipher=cipher, url_policy=policy, timeout_seconds=7.0, client_factory=factory
    )
    yield lister, factory, service, repo, alice
    db.close()


async def test_remote_success_returns_ids_and_source_remote(env):
    lister, factory, _, _, alice = env
    factory.behavior = ["gpt-b", "gpt-a"]

    result = await lister.list_models(alice.id, provider="openai", api_key=KEY)

    assert [m for m in result.models] == ["gpt-a", "gpt-b"]
    assert result.source == "remote"
    assert result.remote_error is False
    assert result.auth_failed is False


async def test_custom_private_address_works_without_a_key(env):
    lister, factory, _, _, alice = env
    factory.behavior = ["llama3:8b", "qwen2.5"]

    result = await lister.list_models(alice.id, provider="custom", base_url=PRIVATE_URL)

    assert result.models == ["llama3:8b", "qwen2.5"]
    assert result.source == "remote"
    assert factory.clients[0].kwargs["base_url"] == PRIVATE_URL


@pytest.mark.parametrize(
    "error",
    [
        openai.APIConnectionError(request=httpx.Request("GET", "http://x")),
        openai.APITimeoutError(request=httpx.Request("GET", "http://x")),
        _status_error(openai.NotFoundError, 404),
    ],
)
async def test_openai_failures_fall_back_to_the_static_list(env, error):
    lister, factory, _, _, alice = env
    factory.behavior = error

    result = await lister.list_models(alice.id, provider="openai", api_key=KEY)

    assert result.source == "static"
    assert result.remote_error is True
    assert result.auth_failed is False
    assert result.models


async def test_custom_failure_gives_an_empty_list_and_a_failure_flag(env):
    lister, factory, _, _, alice = env
    factory.behavior = openai.APIConnectionError(request=httpx.Request("GET", "http://x"))

    result = await lister.list_models(alice.id, provider="custom", base_url=PRIVATE_URL)

    assert result.models == []
    assert result.remote_error is True


@pytest.mark.parametrize(
    "error",
    [_status_error(openai.AuthenticationError, 401), _status_error(openai.PermissionDeniedError, 403)],
)
async def test_auth_failure_is_flagged_without_leaking_anything(env, error):
    lister, factory, _, _, alice = env
    factory.behavior = error

    result = await lister.list_models(alice.id, provider="openai", api_key=KEY)

    assert result.auth_failed is True
    assert result.models
    assert KEY not in repr(result)
    assert "leak" not in repr(result)


async def test_fake_never_calls_out_and_is_static(env):
    lister, factory, _, _, alice = env

    result = await lister.list_models(alice.id, provider="fake")

    assert result.models == ["fake"]
    assert result.source == "static"
    assert result.remote_error is False
    assert factory.clients == []


async def test_omitted_key_uses_the_stored_key_for_same_provider_and_address(env):
    lister, factory, service, _, alice = env
    service.save(alice.id, provider="openai", model="m", api_key=KEY)
    factory.behavior = ["gpt-a"]

    await lister.list_models(alice.id, provider="openai")

    assert factory.clients[0].kwargs["api_key"] == KEY


async def test_stored_key_is_not_used_for_another_provider_or_address(env):
    lister, factory, service, _, alice = env
    service.save(alice.id, provider="openai", model="m", api_key=KEY)
    factory.behavior = ["x"]

    await lister.list_models(alice.id, provider="openrouter")

    assert factory.clients[0].kwargs["api_key"] != KEY

    service.save(alice.id, provider="openai", model="m", api_key=KEY)
    await lister.list_models(alice.id, provider="custom", base_url=PRIVATE_URL)
    assert factory.clients[1].kwargs["api_key"] != KEY


async def test_custom_base_url_is_checked_before_any_request_is_made(env):
    lister, factory, _, _, alice = env

    for url in ("http://169.254.169.254/v1", "file:///etc/passwd"):
        with pytest.raises(SettingsValidationError) as exc_info:
            await lister.list_models(alice.id, provider="custom", base_url=url)
        assert url not in str(exc_info.value)

    assert factory.clients == []


async def test_requires_a_base_url_for_custom_and_forbids_it_for_fixed_providers(env):
    lister, _, _, _, alice = env

    with pytest.raises(SettingsValidationError):
        await lister.list_models(alice.id, provider="custom")
    with pytest.raises(SettingsValidationError):
        await lister.list_models(alice.id, provider="openai", api_key=KEY, base_url=PRIVATE_URL)
    with pytest.raises(SettingsValidationError):
        await lister.list_models(alice.id, provider="unknown")


async def test_client_does_not_follow_redirects_and_uses_the_models_timeout(env):
    lister, factory, _, _, alice = env
    factory.behavior = ["m"]

    await lister.list_models(alice.id, provider="custom", base_url=PRIVATE_URL)

    kwargs = factory.clients[0].kwargs
    assert kwargs["timeout"] == 7.0
    assert kwargs["max_retries"] == 0
    assert kwargs["http_client"].follow_redirects is False


async def test_the_key_of_this_request_is_not_stored(env):
    lister, factory, _, repo, alice = env
    factory.behavior = ["gpt-a"]

    await lister.list_models(alice.id, provider="openai", api_key=KEY)

    assert repo.get(alice.id) is None
