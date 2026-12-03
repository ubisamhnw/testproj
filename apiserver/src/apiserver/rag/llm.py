"""기존 import 경로 호환용 모듈. 구현은 `apiserver.llm` 으로 옮겼다."""

from apiserver.core.config import Settings
from apiserver.llm.providers import LLM, FakeLLM, OpenAICompatibleLLM, OpenAILLM
from apiserver.llm.registry import ResolvedLLMConfig, get_provider

__all__ = ["LLM", "FakeLLM", "OpenAICompatibleLLM", "OpenAILLM", "build_llm"]


def build_llm(settings: Settings) -> LLM:
    """서버 기본 설정(`LLM_*`)으로 LLM 을 만든다."""
    config = ResolvedLLMConfig(
        provider=settings.llm_provider,
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        timeout_seconds=settings.llm_request_timeout_seconds,
    )
    return get_provider(settings.llm_provider).build(config)
