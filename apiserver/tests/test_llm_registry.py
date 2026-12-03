import pytest
from pydantic import SecretStr, ValidationError

from apiserver.core.config import SUPPORTED_PROVIDERS, Settings
from apiserver.llm.providers import FakeLLM, OpenAICompatibleLLM
from apiserver.llm.registry import (
    KeyRequirement,
    ResolvedLLMConfig,
    UnknownProviderError,
    UrlRequirement,
    get_provider,
    list_providers,
    provider_ids,
)
from apiserver.rag.schemas import ChatMessage

LLM_ENV_VARS = ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in LLM_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def make_settings(**kwargs) -> Settings:
    kwargs.setdefault("_env_file", None)
    return Settings(**kwargs)


def test_supported_providers_are_the_four_declared_ones():
    assert provider_ids() == ("fake", "openai", "openrouter", "custom")
    assert [spec.id for spec in list_providers()] == list(provider_ids())


@pytest.mark.parametrize(
    ("provider", "key", "url"),
    [
        ("fake", KeyRequirement.NONE, UrlRequirement.NONE),
        ("openai", KeyRequirement.REQUIRED, UrlRequirement.FIXED),
        ("openrouter", KeyRequirement.REQUIRED, UrlRequirement.FIXED),
        ("custom", KeyRequirement.OPTIONAL, UrlRequirement.REQUIRED),
    ],
)
def test_provider_requirements(provider, key, url):
    spec = get_provider(provider)

    assert spec.key == key
    assert spec.url == url


def test_fixed_url_providers_declare_their_address():
    assert get_provider("openai").fixed_base_url == "https://api.openai.com/v1"
    assert get_provider("openrouter").fixed_base_url == "https://openrouter.ai/api/v1"
    assert get_provider("fake").fixed_base_url is None
    assert get_provider("custom").fixed_base_url is None


def test_unknown_provider_lookup_is_an_error():
    with pytest.raises(UnknownProviderError):
        get_provider("anthropic")


async def test_fake_provider_builds_a_deterministic_llm():
    spec = get_provider("fake")
    config = ResolvedLLMConfig(provider="fake", model="fake")
    messages = [ChatMessage(role="user", content="안녕")]

    first_llm = spec.build(config)
    second_llm = spec.build(config)

    assert isinstance(first_llm, FakeLLM)
    first = [t async for t in first_llm.astream(messages)]
    second = [t async for t in second_llm.astream(messages)]
    assert first == second
    assert "fake" in "".join(first).lower()


def test_openai_compatible_providers_build_the_shared_adapter():
    for provider, url in (
        ("openai", None),
        ("openrouter", None),
        ("custom", "http://10.1.2.3:11434/v1"),
    ):
        config = ResolvedLLMConfig(
            provider=provider, model="m", api_key=SecretStr("sk-test"), base_url=url
        )

        assert isinstance(get_provider(provider).build(config), OpenAICompatibleLLM)


def test_static_models_exist_for_fake_openai_openrouter_but_not_custom():
    assert get_provider("fake").static_models == ("fake",)
    assert get_provider("openai").static_models
    assert get_provider("openrouter").static_models
    assert get_provider("custom").static_models == ()


def test_remote_model_listing_support():
    assert get_provider("fake").supports_remote_models is False
    for provider in ("openai", "openrouter", "custom"):
        assert get_provider(provider).supports_remote_models is True


def test_custom_has_url_hint_with_example_and_localhost_warning():
    hint = get_provider("custom").url_hint

    assert hint
    assert "http://" in hint
    assert "localhost" in hint
    for provider in ("fake", "openai", "openrouter"):
        assert get_provider(provider).url_hint is None


def test_server_default_provider_values_come_from_the_registry():
    assert tuple(SUPPORTED_PROVIDERS) == provider_ids()
    for provider in provider_ids():
        # 키와 주소 요구를 채우면 어느 provider 든 서버 기본값으로 쓸 수 있다.
        kwargs = {"llm_provider": provider}
        if get_provider(provider).key == KeyRequirement.REQUIRED:
            kwargs["llm_api_key"] = "sk-test"
        if get_provider(provider).url == UrlRequirement.REQUIRED:
            kwargs["llm_base_url"] = "http://10.1.2.3:11434/v1"
        assert make_settings(**kwargs).llm_provider == provider


def test_unknown_server_provider_lists_all_supported_values():
    with pytest.raises(ValidationError) as exc_info:
        make_settings(llm_provider="unknown")

    message = str(exc_info.value)
    assert "LLM_PROVIDER" in message
    for provider in provider_ids():
        assert provider in message


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_server_default_requires_api_key_for_key_required_providers(provider):
    with pytest.raises(ValidationError) as exc_info:
        make_settings(llm_provider=provider)

    assert "LLM_API_KEY" in str(exc_info.value)


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_server_default_rejects_blank_api_key(provider):
    with pytest.raises(ValidationError) as exc_info:
        make_settings(llm_provider=provider, llm_api_key="   ")

    assert "LLM_API_KEY" in str(exc_info.value)


def test_server_default_custom_requires_base_url():
    with pytest.raises(ValidationError) as exc_info:
        make_settings(llm_provider="custom")

    assert "LLM_BASE_URL" in str(exc_info.value)


def test_server_default_custom_works_without_api_key():
    settings = make_settings(llm_provider="custom", llm_base_url="http://localhost:11434/v1")

    assert settings.llm_provider == "custom"
    assert settings.llm_api_key is None


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_server_default_rejects_base_url_for_fixed_url_providers_and_points_to_custom(provider):
    with pytest.raises(ValidationError) as exc_info:
        make_settings(
            llm_provider=provider, llm_api_key="sk-test", llm_base_url="http://localhost:9999/v1"
        )

    message = str(exc_info.value)
    assert "LLM_BASE_URL" in message
    assert "custom" in message


def test_server_default_fake_accepts_no_requirements():
    settings = make_settings(llm_provider="fake")

    assert settings.llm_provider == "fake"
