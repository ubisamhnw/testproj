import socket

import pytest
from conftest import TEST_MASTER_KEY

from apiserver.auth.db import Database
from apiserver.auth.repository import UserRepository
from apiserver.llm.crypto import KeyCipher, KeyDecryptionError
from apiserver.llm.providers import FakeLLM, OpenAICompatibleLLM
from apiserver.llm.repository import LLMSettingsRepository
from apiserver.llm.service import LLMResolver, LLMSettingsService, UnusableSettingsError
from apiserver.llm.url_policy import BaseUrlPolicy

KEY = "sk-user-secret-key-9876"
CUSTOM_URL = "http://llm.corp:11434/v1"


class DnsTable:
    """호출 시점마다 다시 판정하는지 보려고 도중에 바꿀 수 있는 가짜 DNS."""

    def __init__(self) -> None:
        self.table = {"llm.corp": ["10.1.2.3"]}

    def __call__(self, host: str):
        if host not in self.table:
            raise socket.gaierror(host)
        return self.table[host]


@pytest.fixture
def env():
    db = Database(":memory:")
    users = UserRepository(db)
    dns = DnsTable()
    cipher = KeyCipher(TEST_MASTER_KEY)
    policy = BaseUrlPolicy(resolver=dns)
    repo = LLMSettingsRepository(db)
    service = LLMSettingsService(repo=repo, cipher=cipher, url_policy=policy)
    default_llm = FakeLLM()
    resolver = LLMResolver(
        repo=repo,
        cipher=cipher,
        url_policy=policy,
        default_llm=default_llm,
        request_timeout_seconds=42.0,
    )
    alice = users.create("alice", "hash", "user", must_change_password=False, now=1)
    bob = users.create("bob", "hash", "user", must_change_password=False, now=1)
    yield resolver, service, repo, dns, default_llm, alice, bob
    db.close()


def test_without_settings_the_server_default_llm_is_returned(env):
    resolver, _, _, _, default_llm, alice, _ = env

    assert resolver.resolve(alice.id) is default_llm


def test_with_settings_a_new_llm_is_built_from_them(env):
    resolver, service, _, _, default_llm, alice, _ = env
    service.save(alice.id, provider="openai", model="gpt-user", api_key=KEY)

    llm = resolver.resolve(alice.id)

    assert isinstance(llm, OpenAICompatibleLLM)
    assert llm is not default_llm


def test_fake_settings_build_a_fake_llm_distinct_from_the_default(env):
    resolver, service, _, _, default_llm, alice, _ = env
    service.save(alice.id, provider="fake", model="fake")

    llm = resolver.resolve(alice.id)

    assert isinstance(llm, FakeLLM)
    assert llm is not default_llm


def test_changed_settings_apply_from_the_next_resolution(env):
    resolver, service, _, _, _, alice, _ = env
    service.save(alice.id, provider="openai", model="model-a", api_key=KEY)
    first = resolver.resolve(alice.id)

    service.save(alice.id, provider="openai", model="model-b", api_key=None)
    second = resolver.resolve(alice.id)

    assert first is not second
    assert second._model.model_name == "model-b"


def test_other_users_settings_do_not_affect_a_user(env):
    resolver, service, _, _, default_llm, alice, bob = env
    service.save(alice.id, provider="openai", model="alice-model", api_key=KEY)

    assert resolver.resolve(bob.id) is default_llm


def test_decryption_failure_raises_key_decryption_error(env):
    resolver, service, repo, _, _, alice, _ = env
    service.save(alice.id, provider="openai", model="m", api_key=KEY)
    stored = repo.get(alice.id)
    repo.save(
        alice.id,
        provider=stored.provider,
        model=stored.model,
        api_key_enc=KeyCipher(
            "ZHVtbXktY29udHJhY3Qta2V5LW5vdC1mb3ItdXNlISE="
        ).encrypt(KEY),
        api_key_last4=stored.api_key_last4,
        base_url=None,
        now=5,
    )

    with pytest.raises(KeyDecryptionError):
        resolver.resolve(alice.id)


def test_custom_base_url_is_rechecked_at_call_time(env):
    resolver, service, _, dns, _, alice, _ = env
    service.save(alice.id, provider="custom", model="llama3", base_url=CUSTOM_URL)
    resolver.resolve(alice.id)

    dns.table["llm.corp"] = ["169.254.169.254"]

    with pytest.raises(UnusableSettingsError) as exc_info:
        resolver.resolve(alice.id)

    assert CUSTOM_URL not in str(exc_info.value)
    assert "llm.corp" not in str(exc_info.value)


def test_server_default_base_url_is_not_subject_to_the_url_policy():
    db = Database(":memory:")
    try:
        policy = BaseUrlPolicy(restrict_to_public=True, resolver=lambda host: ["10.0.0.1"])
        resolver = LLMResolver(
            repo=LLMSettingsRepository(db),
            cipher=KeyCipher(TEST_MASTER_KEY),
            url_policy=policy,
            default_llm=FakeLLM(),
        )
        user = UserRepository(db).create(
            "carol", "hash", "user", must_change_password=False, now=1
        )

        assert isinstance(resolver.resolve(user.id), FakeLLM)
    finally:
        db.close()


def test_custom_without_key_uses_a_placeholder_that_never_leaks(env):
    resolver, service, repo, _, _, alice, _ = env
    service.save(alice.id, provider="custom", model="llama3", base_url=CUSTOM_URL)

    llm = resolver.resolve(alice.id)

    assert isinstance(llm, OpenAICompatibleLLM)
    assert repo.get(alice.id).api_key_enc is None
    assert "not-needed" not in repr(llm)
    assert "not-needed" not in str(llm)
    assert "not-needed" not in str(service.get(alice.id))


def test_resolved_llm_does_not_expose_the_key_in_any_representation(env):
    resolver, service, _, _, _, alice, _ = env
    service.save(alice.id, provider="openai", model="m", api_key=KEY)

    llm = resolver.resolve(alice.id)

    assert KEY not in repr(llm)
    assert KEY not in str(llm)
    assert KEY not in repr(vars(llm))


def test_calls_use_the_configured_timeout_and_do_not_follow_redirects(env):
    resolver, service, _, _, _, alice, _ = env
    service.save(alice.id, provider="custom", model="llama3", base_url=CUSTOM_URL)

    llm = resolver.resolve(alice.id)

    chat_model = llm._model
    assert chat_model.request_timeout == 42.0
    assert chat_model.max_retries == 0
    http_client = chat_model.http_async_client
    assert http_client is not None
    assert http_client.follow_redirects is False
