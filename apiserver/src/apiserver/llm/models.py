"""모델 목록 조회: 원격 먼저, 실패하면 정적 목록.

원본 오류 문자열과 키는 결과에 담지 않는다. 요청의 키는 저장하지 않는다.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from apiserver.llm.crypto import KeyCipher, KeyDecryptionError
from apiserver.llm.providers import PLACEHOLDER_API_KEY
from apiserver.llm.repository import LLMSettingsRepository
from apiserver.llm.service import blank_to_none, check_base_url, lookup_provider
from apiserver.llm.url_policy import BaseUrlPolicy


@dataclass(frozen=True)
class ModelListResult:
    models: list[str]
    source: Literal["remote", "static"]
    remote_error: bool = False
    auth_failed: bool = False


def _default_client_factory(**kwargs: Any):
    import openai

    return openai.AsyncOpenAI(**kwargs)


class ModelLister:
    def __init__(
        self,
        repo: LLMSettingsRepository,
        cipher: KeyCipher,
        url_policy: BaseUrlPolicy,
        timeout_seconds: float = 10.0,
        client_factory: Callable[..., Any] = _default_client_factory,
    ) -> None:
        self._repo = repo
        self._cipher = cipher
        self._url_policy = url_policy
        self._timeout = timeout_seconds
        self._client_factory = client_factory

    async def list_models(
        self,
        user_id: int,
        *,
        provider: str,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> ModelListResult:
        spec = lookup_provider(provider)
        base_url = blank_to_none(base_url)
        check_base_url(self._url_policy, spec, base_url)
        static = sorted(spec.static_models)

        if not spec.supports_remote_models:
            return ModelListResult(models=static, source="static")

        key = self._key_for(user_id, spec.id, blank_to_none(api_key), base_url)
        target = spec.fixed_base_url or base_url

        try:
            names = await self._fetch(key, target)
        except Exception as exc:  # noqa: BLE001 - 어떤 실패든 목록 조회는 200 으로 끝낸다
            return self._failure(exc, static)
        return ModelListResult(models=sorted(set(names)), source="remote")

    def _key_for(
        self, user_id: int, provider: str, api_key: str | None, base_url: str | None
    ) -> str:
        if api_key is not None:
            return api_key
        stored = self._repo.get(user_id)
        # 같은 provider 와 같은 주소로 저장된 키만 쓴다(키가 엉뚱한 서버로 가는 것을 막는다).
        if (
            stored is not None
            and stored.provider == provider
            and stored.base_url == base_url
            and stored.api_key_enc is not None
        ):
            try:
                return self._cipher.decrypt(stored.api_key_enc)
            except KeyDecryptionError:
                pass
        return PLACEHOLDER_API_KEY

    async def _fetch(self, key: str, base_url: str | None) -> list[str]:
        import httpx

        client = self._client_factory(
            api_key=key,
            base_url=base_url,
            timeout=self._timeout,
            max_retries=0,
            # 허용된 주소가 위험한 주소로 리다이렉트하는 우회를 막는다.
            http_client=httpx.AsyncClient(follow_redirects=False, timeout=self._timeout),
        )
        response = await client.models.list()
        return [str(item.id) for item in response.data]

    @staticmethod
    def _failure(exc: Exception, static: list[str]) -> ModelListResult:
        import openai

        auth = isinstance(exc, (openai.AuthenticationError, openai.PermissionDeniedError))
        return ModelListResult(
            models=static, source="static", remote_error=not auth, auth_failed=auth
        )
