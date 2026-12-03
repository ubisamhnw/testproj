"""사용자별 LLM 설정의 저장, 조회, 삭제.

키는 저장 전에 암호화하고, 조회에는 마스킹된 값(저장해 둔 끝 4자리)만 나간다.
오류 메시지에는 입력한 키와 주소를 되풀이하지 않는다.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import SecretStr

from apiserver.llm.crypto import KeyCipher, mask_from_tail, visible_tail
from apiserver.llm.providers import LLM
from apiserver.llm.registry import (
    KeyRequirement,
    ProviderSpec,
    ResolvedLLMConfig,
    UnknownProviderError,
    UrlRequirement,
    get_provider,
)
from apiserver.llm.repository import LLMSettingsRepository, StoredLLMSettings
from apiserver.llm.url_policy import BaseUrlPolicy, UrlRejectedError


class SettingsValidationError(ValueError):
    """설정 저장 요청이 provider 의 선언이나 주소 정책에 맞지 않는다(422 에 해당)."""


class UnusableSettingsError(Exception):
    """저장된 설정을 지금은 쓸 수 없다(저장 뒤 정책에 맞지 않게 된 주소 등).

    메시지에 저장된 주소를 되풀이하지 않는다(409 `llm_settings_unusable` 에 해당).
    """

    def __init__(self) -> None:
        super().__init__("저장된 LLM 설정을 사용할 수 없습니다.")


@dataclass(frozen=True)
class LLMSettingsView:
    """조회 응답용. 키 원문은 담지 않는다."""

    configured: bool
    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key_set: bool = False
    api_key_masked: str | None = field(default=None)
    updated_at: int | None = None


def blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def lookup_provider(provider_id: str) -> ProviderSpec:
    try:
        return get_provider(provider_id)
    except UnknownProviderError:
        raise SettingsValidationError("지원하지 않는 provider 입니다.") from None


def check_base_url(policy: BaseUrlPolicy, spec: ProviderSpec, base_url: str | None) -> None:
    """provider 선언에 맞는 주소인지, `custom` 이면 주소 정책을 통과하는지 검사한다."""
    if spec.url == UrlRequirement.REQUIRED:
        if base_url is None:
            raise SettingsValidationError(f"{spec.id} 에는 base_url 이 필요합니다.")
        try:
            policy.check(base_url)
        except UrlRejectedError as exc:
            raise SettingsValidationError(f"base_url 을 사용할 수 없습니다: {exc}") from None
    elif base_url is not None:
        # 고정 주소 provider 의 주소를 바꾸는 우회를 막는다.
        raise SettingsValidationError(f"{spec.id} 에는 base_url 을 지정할 수 없습니다.")


class LLMSettingsService:
    def __init__(
        self,
        repo: LLMSettingsRepository,
        cipher: KeyCipher,
        url_policy: BaseUrlPolicy,
        clock: Callable[[], int] = lambda: int(time.time()),
    ) -> None:
        self._repo = repo
        self._cipher = cipher
        self._url_policy = url_policy
        self._clock = clock

    def get(self, user_id: int) -> LLMSettingsView:
        stored = self._repo.get(user_id)
        if stored is None:
            return LLMSettingsView(configured=False)
        has_key = stored.api_key_enc is not None
        return LLMSettingsView(
            configured=True,
            provider=stored.provider,
            model=stored.model,
            base_url=stored.base_url,
            api_key_set=has_key,
            api_key_masked=mask_from_tail(stored.api_key_last4) if has_key else None,
            updated_at=stored.updated_at,
        )

    def delete(self, user_id: int) -> bool:
        return self._repo.delete(user_id)

    def save(
        self,
        user_id: int,
        *,
        provider: str,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> LLMSettingsView:
        spec = lookup_provider(provider)
        model = (model or "").strip()
        if not model:
            raise SettingsValidationError("모델 이름이 비어 있습니다.")
        api_key = blank_to_none(api_key)
        base_url = blank_to_none(base_url)
        check_base_url(self._url_policy, spec, base_url)

        key_enc, key_last4 = self._resolve_key(user_id, spec, api_key, base_url)

        self._repo.save(
            user_id,
            provider=spec.id,
            model=model,
            api_key_enc=key_enc,
            api_key_last4=key_last4,
            base_url=base_url,
            now=self._clock(),
        )
        return self.get(user_id)

    def _resolve_key(
        self,
        user_id: int,
        spec: ProviderSpec,
        api_key: str | None,
        base_url: str | None,
    ) -> tuple[bytes | None, str | None]:
        if spec.key == KeyRequirement.NONE:
            # 키가 필요 없는 provider 로 바꾸면 이전 키를 지운다.
            return None, None

        if api_key is not None:
            return self._cipher.encrypt(api_key), visible_tail(api_key)

        stored = self._repo.get(user_id)
        keeps_target = (
            stored is not None
            and stored.provider == spec.id
            and stored.base_url == base_url
            and stored.api_key_enc is not None
        )
        if keeps_target:
            assert stored is not None
            return stored.api_key_enc, stored.api_key_last4

        if spec.key == KeyRequirement.REQUIRED:
            raise SettingsValidationError(f"{spec.id} 에는 api_key 가 필요합니다.")

        # OPTIONAL(custom): 저장된 키가 다른 대상(provider, 주소)의 것이면 엉뚱한 서버로 보내지 않도록
        # 조용히 버리지 않고 거부해 키를 다시 입력하게 한다. 키를 쓰지 않던 설정은 그대로 키 없음이다.
        if self._has_key_for_other_target(stored):
            raise SettingsValidationError("대상이 바뀌었으므로 api_key 를 다시 입력해야 합니다.")
        return None, None

    @staticmethod
    def _has_key_for_other_target(stored: StoredLLMSettings | None) -> bool:
        return stored is not None and stored.api_key_enc is not None


class LLMResolver:
    """채팅 요청 하나를 위한 LLM 을 고른다.

    설정이 없으면 서버 기본 LLM(앱 기동 시 만든 것)을 재사용한다. 설정이 있으면 요청마다
    복호화해 새로 만든다(키가 메모리에 오래 남지 않고 설정 변경이 바로 반영된다).
    """

    def __init__(
        self,
        repo: LLMSettingsRepository,
        cipher: KeyCipher,
        url_policy: BaseUrlPolicy,
        default_llm: LLM,
        request_timeout_seconds: float | None = None,
    ) -> None:
        self._repo = repo
        self._cipher = cipher
        self._url_policy = url_policy
        self._default_llm = default_llm
        self._timeout = request_timeout_seconds

    def resolve(self, user_id: int) -> LLM:
        stored = self._repo.get(user_id)
        if stored is None:
            # 서버 소유자가 정한 값이므로 주소 정책을 적용하지 않는다.
            return self._default_llm

        spec = get_provider(stored.provider)
        api_key: SecretStr | None = None
        if stored.api_key_enc is not None:
            # KeyDecryptionError 는 그대로 올린다(호출부가 409 로 바꾼다).
            api_key = SecretStr(self._cipher.decrypt(stored.api_key_enc))

        if spec.url == UrlRequirement.REQUIRED:
            # 저장 이후 DNS 등이 바뀌었을 수 있으므로 호출 시점마다 다시 검사한다.
            try:
                self._url_policy.check(stored.base_url or "")
            except UrlRejectedError:
                raise UnusableSettingsError() from None

        return spec.build(
            ResolvedLLMConfig(
                provider=stored.provider,
                model=stored.model,
                api_key=api_key,
                base_url=stored.base_url,
                timeout_seconds=self._timeout,
            )
        )
