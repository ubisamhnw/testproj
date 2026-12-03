"""provider 선언. 이 목록이 유일한 provider 목록이다.

`GET /llm/providers`, 설정 입력 검증, 서버 기본 `LLM_PROVIDER` 의 허용값이 모두 여기서 나온다.
이 모듈은 `core.config` 를 import 하지 않는다.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import SecretStr

from apiserver.llm.providers import LLM, PLACEHOLDER_API_KEY, FakeLLM, OpenAICompatibleLLM


class KeyRequirement(StrEnum):
    NONE = "none"
    OPTIONAL = "optional"
    REQUIRED = "required"


class UrlRequirement(StrEnum):
    NONE = "none"
    FIXED = "fixed"
    REQUIRED = "required"


class UnknownProviderError(LookupError):
    """선언되지 않은 provider id."""


@dataclass(frozen=True)
class ResolvedLLMConfig:
    """채팅 요청 하나 동안만 존재하는, 복호화된 키를 포함한 LLM 설정."""

    provider: str
    model: str
    api_key: SecretStr | None = field(default=None, repr=False)
    base_url: str | None = None
    timeout_seconds: float | None = None


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    display_name: str
    key: KeyRequirement
    url: UrlRequirement
    fixed_base_url: str | None
    url_hint: str | None
    static_models: tuple[str, ...]
    build: Callable[[ResolvedLLMConfig], LLM]
    supports_remote_models: bool


def _build_fake(config: ResolvedLLMConfig) -> LLM:
    return FakeLLM()


def _build_openai_compatible(spec_fixed_url: str | None) -> Callable[[ResolvedLLMConfig], LLM]:
    def build(config: ResolvedLLMConfig) -> LLM:
        key = config.api_key.get_secret_value() if config.api_key else ""
        return OpenAICompatibleLLM(
            model=config.model,
            api_key=key or PLACEHOLDER_API_KEY,
            base_url=spec_fixed_url or config.base_url,
            timeout=config.timeout_seconds,
        )

    return build


_CUSTOM_URL_HINT = (
    "OpenAI 호환 사설 서버 주소입니다. 예: Ollama http://10.1.2.3:11434/v1, "
    "LM Studio http://192.168.0.5:1234/v1. 주의: 이 주소는 서버가 접속합니다. "
    "서버의 localhost 와 사용자 PC 의 localhost 는 다르므로 "
    "사용자 PC 의 LM Studio 는 그 PC 의 사내 IP 를 쓰세요."
)

_PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        id="fake",
        display_name="Fake",
        key=KeyRequirement.NONE,
        url=UrlRequirement.NONE,
        fixed_base_url=None,
        url_hint=None,
        static_models=("fake",),
        build=_build_fake,
        supports_remote_models=False,
    ),
    ProviderSpec(
        id="openai",
        display_name="OpenAI",
        key=KeyRequirement.REQUIRED,
        url=UrlRequirement.FIXED,
        fixed_base_url="https://api.openai.com/v1",
        url_hint=None,
        static_models=("gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"),
        build=_build_openai_compatible("https://api.openai.com/v1"),
        supports_remote_models=True,
    ),
    ProviderSpec(
        id="openrouter",
        display_name="OpenRouter",
        key=KeyRequirement.REQUIRED,
        url=UrlRequirement.FIXED,
        fixed_base_url="https://openrouter.ai/api/v1",
        url_hint=None,
        static_models=(
            "openai/gpt-4o-mini",
            "anthropic/claude-3.5-sonnet",
            "google/gemini-flash-1.5",
        ),
        build=_build_openai_compatible("https://openrouter.ai/api/v1"),
        supports_remote_models=True,
    ),
    ProviderSpec(
        id="custom",
        display_name="사설 호환 서버",
        key=KeyRequirement.OPTIONAL,
        url=UrlRequirement.REQUIRED,
        fixed_base_url=None,
        url_hint=_CUSTOM_URL_HINT,
        static_models=(),
        build=_build_openai_compatible(None),
        supports_remote_models=True,
    ),
)

_BY_ID = {spec.id: spec for spec in _PROVIDERS}


def list_providers() -> tuple[ProviderSpec, ...]:
    return _PROVIDERS


def provider_ids() -> tuple[str, ...]:
    return tuple(spec.id for spec in _PROVIDERS)


def get_provider(provider_id: str) -> ProviderSpec:
    try:
        return _BY_ID[provider_id]
    except KeyError:
        raise UnknownProviderError(provider_id) from None
