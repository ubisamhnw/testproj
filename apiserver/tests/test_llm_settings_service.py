import socket

import pytest
from conftest import TEST_MASTER_KEY

from apiserver.auth.db import Database
from apiserver.auth.repository import UserRepository
from apiserver.llm.crypto import KeyCipher
from apiserver.llm.repository import LLMSettingsRepository
from apiserver.llm.service import LLMSettingsService, SettingsValidationError
from apiserver.llm.url_policy import BaseUrlPolicy

KEY = "sk-user-secret-key-9876"
OTHER_KEY = "sk-another-secret-key-5555"
CUSTOM_URL = "http://10.1.2.3:11434/v1"


def resolver(host: str):
    table = {"llm.corp": ["10.1.2.3"], "evil.corp": ["169.254.169.254"]}
    if host not in table:
        raise socket.gaierror(host)
    return table[host]


@pytest.fixture
def env():
    db = Database(":memory:")
    users = UserRepository(db)
    repo = LLMSettingsRepository(db)
    service = LLMSettingsService(
        repo=repo,
        cipher=KeyCipher(TEST_MASTER_KEY),
        url_policy=BaseUrlPolicy(resolver=resolver),
        clock=lambda: 1000,
    )
    alice = users.create("alice", "hash", "user", must_change_password=False, now=1)
    bob = users.create("bob", "hash", "user", must_change_password=False, now=1)
    yield service, repo, db, alice, bob
    db.close()


def test_get_without_settings_is_not_configured(env):
    service, _, _, alice, _ = env

    view = service.get(alice.id)

    assert view.configured is False
    assert view.api_key_set is False


def test_save_stores_ciphertext_and_no_plaintext_anywhere(env):
    service, repo, db, alice, _ = env

    service.save(alice.id, provider="openai", model="gpt-test", api_key=KEY)

    stored = repo.get(alice.id)
    assert stored.api_key_enc is not None
    assert KEY.encode() not in stored.api_key_enc
    for row in db.query_all("SELECT * FROM user_llm_settings"):
        for value in tuple(row):
            text = value.decode("latin-1") if isinstance(value, bytes) else str(value)
            assert KEY not in text


def test_same_key_for_two_users_gives_different_ciphertexts(env):
    service, repo, _, alice, bob = env

    service.save(alice.id, provider="openai", model="m", api_key=KEY)
    service.save(bob.id, provider="openai", model="m", api_key=KEY)

    assert repo.get(alice.id).api_key_enc != repo.get(bob.id).api_key_enc


def test_get_returns_masked_value_only(env):
    service, _, _, alice, _ = env
    service.save(alice.id, provider="openai", model="gpt-test", api_key=KEY)

    view = service.get(alice.id)

    assert view.configured is True
    assert (view.provider, view.model) == ("openai", "gpt-test")
    assert view.api_key_set is True
    assert view.api_key_masked == "********9876"
    assert KEY not in repr(view)
    assert view.updated_at == 1000


def test_omitting_api_key_keeps_the_key_for_same_provider_and_url(env):
    service, repo, _, alice, _ = env
    service.save(alice.id, provider="openai", model="gpt-a", api_key=KEY)
    before = repo.get(alice.id).api_key_enc

    service.save(alice.id, provider="openai", model="gpt-b", api_key=None)

    assert repo.get(alice.id).model == "gpt-b"
    assert repo.get(alice.id).api_key_enc == before
    assert service.get(alice.id).api_key_set is True


def test_blank_api_key_is_treated_as_omitted(env):
    service, repo, _, alice, _ = env
    service.save(alice.id, provider="openai", model="gpt-a", api_key=KEY)
    before = repo.get(alice.id).api_key_enc

    service.save(alice.id, provider="openai", model="gpt-b", api_key="   ")

    assert repo.get(alice.id).api_key_enc == before


def test_changing_provider_without_key_is_rejected_and_keeps_the_old_key(env):
    service, repo, _, alice, _ = env
    service.save(alice.id, provider="openai", model="gpt-a", api_key=KEY)
    before = repo.get(alice.id)

    with pytest.raises(SettingsValidationError):
        service.save(alice.id, provider="openrouter", model="m", api_key=None)

    assert repo.get(alice.id) == before


def test_changing_custom_base_url_without_key_is_rejected(env):
    service, repo, _, alice, _ = env
    service.save(alice.id, provider="custom", model="m", api_key=KEY, base_url=CUSTOM_URL)
    before = repo.get(alice.id)

    with pytest.raises(SettingsValidationError):
        service.save(
            alice.id, provider="custom", model="m", api_key=None, base_url="http://llm.corp/v1"
        )

    assert repo.get(alice.id) == before


def test_switching_to_fake_clears_the_previous_key(env):
    service, repo, _, alice, _ = env
    service.save(alice.id, provider="openai", model="m", api_key=KEY)

    service.save(alice.id, provider="fake", model="fake", api_key=None)

    stored = repo.get(alice.id)
    assert stored.provider == "fake"
    assert stored.api_key_enc is None
    assert stored.api_key_last4 is None
    assert service.get(alice.id).api_key_set is False


def test_custom_without_key_is_saved_and_reported_as_no_key(env):
    service, _, _, alice, _ = env

    service.save(alice.id, provider="custom", model="llama3", api_key=None, base_url=CUSTOM_URL)

    view = service.get(alice.id)
    assert view.provider == "custom"
    assert view.base_url == CUSTOM_URL
    assert view.api_key_set is False
    assert view.api_key_masked is None


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(provider="custom", model="m", api_key=None, base_url=None),
        dict(provider="custom", model="m", api_key=None, base_url="  "),
        dict(provider="openai", model="m", api_key=KEY, base_url=CUSTOM_URL),
        dict(provider="openrouter", model="m", api_key=KEY, base_url=CUSTOM_URL),
        dict(provider="fake", model="fake", api_key=None, base_url=CUSTOM_URL),
    ],
)
def test_base_url_requirements_are_enforced(env, kwargs):
    service, repo, _, alice, _ = env

    with pytest.raises(SettingsValidationError):
        service.save(alice.id, **kwargs)

    assert repo.get(alice.id) is None


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_key_required_providers_reject_a_missing_or_blank_key(env, provider):
    service, _, _, alice, _ = env

    for key in (None, "", "   "):
        with pytest.raises(SettingsValidationError):
            service.save(alice.id, provider=provider, model="m", api_key=key)


def test_unknown_provider_and_blank_model_are_rejected(env):
    service, _, _, alice, _ = env

    with pytest.raises(SettingsValidationError):
        service.save(alice.id, provider="anthropic", model="m", api_key=KEY)
    with pytest.raises(SettingsValidationError):
        service.save(alice.id, provider="openai", model="   ", api_key=KEY)


def test_delete_removes_settings_and_ciphertext(env):
    service, repo, db, alice, _ = env
    service.save(alice.id, provider="openai", model="m", api_key=KEY)

    assert service.delete(alice.id) is True

    assert service.get(alice.id).configured is False
    assert repo.get(alice.id) is None
    assert db.query_all("SELECT * FROM user_llm_settings") == []


def test_custom_base_url_is_checked_by_the_url_policy_on_save(env):
    service, repo, _, alice, _ = env

    for url in ("http://169.254.169.254/v1", "http://evil.corp/v1", "file:///etc/passwd"):
        with pytest.raises(SettingsValidationError) as exc_info:
            service.save(alice.id, provider="custom", model="m", api_key=None, base_url=url)
        assert url not in str(exc_info.value)

    assert repo.get(alice.id) is None


def test_other_users_settings_are_not_visible(env):
    service, _, _, alice, bob = env
    service.save(alice.id, provider="openai", model="alice-model", api_key=KEY)

    assert service.get(bob.id).configured is False
    service.save(bob.id, provider="openrouter", model="bob-model", api_key=OTHER_KEY)
    assert service.get(alice.id).model == "alice-model"
    assert service.get(bob.id).model == "bob-model"
    assert service.delete(bob.id) is True
    assert service.get(alice.id).configured is True
