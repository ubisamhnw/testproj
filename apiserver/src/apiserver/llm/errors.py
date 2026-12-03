"""LLM 어댑터가 던지는 분류된 예외. `ChatService` 는 provider SDK 예외 타입을 모른다.

메시지에는 키, 주소, 원본 예외 문자열을 담지 않는다.
"""


class LLMError(Exception):
    """분류된 LLM 호출 오류의 기반 클래스."""


class LLMAuthError(LLMError):
    """provider 가 키를 거부했다(401, 403)."""


class LLMTimeoutError(LLMError):
    """호출이 설정된 시간 안에 끝나지 않았다."""


class LLMConnectionError(LLMError):
    """서버에 연결할 수 없다(꺼져 있거나 주소가 틀림)."""
