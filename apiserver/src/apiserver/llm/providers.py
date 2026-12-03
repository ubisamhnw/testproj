"""LLM 프로토콜과 어댑터(`FakeLLM`, `OpenAICompatibleLLM`).

이 모듈은 `core.config` 를 import 하지 않는다(config 가 레지스트리를 통해 이 모듈을 import 한다).
"""

import re
from collections.abc import AsyncIterator
from typing import Protocol

from apiserver.llm.errors import LLMAuthError, LLMConnectionError, LLMTimeoutError
from apiserver.rag.schemas import ChatMessage

_DOC_LINE = re.compile(r"^문서:\s*(?P<ids>.+)$", re.MULTILINE)

# 키 없는 `custom` 에 넣는 자리표시 값. 실제 키가 아니며 저장도 응답도 하지 않는다.
PLACEHOLDER_API_KEY = "not-needed"


class LLM(Protocol):
    def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]: ...


class FakeLLM:
    """외부 호출 없이 입력에만 의존하는 결정적인 가짜 LLM.

    이력 길이와 system 메시지의 문서 id 를 답변에 포함해, 테스트가 맥락이 어떻게
    전달됐는지 확인할 수 있게 한다.
    """

    async def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        for token in self._tokens(messages):
            yield token

    def _tokens(self, messages: list[ChatMessage]) -> list[str]:
        question = next((m.content for m in reversed(messages) if m.role == "user"), "")
        history_turns = sum(1 for m in messages if m.role == "user") - 1
        document_ids = self._document_ids(messages)

        parts = [
            "[fake]",
            f"질문 '{question.strip()}'에 대한 답변입니다.",
            f"이전 대화 {max(history_turns, 0)}턴을 참고했습니다.",
        ]
        if document_ids:
            parts.append(f"참고 문서: {', '.join(document_ids)}.")
        else:
            parts.append("참고할 문서가 없습니다.")
        parts.append("이 답변은 fake 제공자가 만든 예시입니다.")

        # 공백 단위로 나누되 공백을 보존해 토큰을 이어 붙이면 원문이 복원되게 한다.
        text = " ".join(parts)
        return re.findall(r"\S+\s*", text)

    @staticmethod
    def _document_ids(messages: list[ChatMessage]) -> list[str]:
        for message in messages:
            if message.role != "system":
                continue
            match = _DOC_LINE.search(message.content)
            if match:
                return [item.strip() for item in match.group("ids").split(",") if item.strip()]
        return []


class OpenAICompatibleLLM:
    """OpenAI 호환 API 어댑터. LangChain 타입은 이 클래스 안에서만 쓴다.

    OpenAI, OpenRouter, 사설 호환 서버(Ollama, LM Studio)가 모두 이 어댑터 하나를 쓴다.
    """

    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str | None = None,
        timeout: float | None = None,
    ) -> None:
        # 지연 import: fake 제공자만 쓰는 환경에서 LangChain 초기화 비용을 피한다.
        import httpx
        from langchain_openai import ChatOpenAI

        # 리다이렉트를 따르지 않는다: 허용된 주소가 위험한 주소로 보내는 우회를 막는다.
        # 재시도도 하지 않아 시간 초과가 타임아웃의 몇 배로 늘어나지 않게 한다.
        self._model = ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url=base_url,
            streaming=True,
            request_timeout=timeout,
            max_retries=0,
            http_async_client=httpx.AsyncClient(follow_redirects=False, timeout=timeout),
        )

    async def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        try:
            async for chunk in self._model.astream(self._to_langchain(messages)):
                text = chunk.content
                if isinstance(text, str) and text:
                    yield text
        except Exception as exc:
            raise self._translate(exc) from None

    @staticmethod
    def _translate(exc: Exception) -> Exception:
        """SDK 예외를 분류된 예외로 바꾼다. 원본 메시지(키의 일부나 주소)는 버린다."""
        import httpx
        import openai

        if isinstance(exc, (openai.AuthenticationError, openai.PermissionDeniedError)):
            return LLMAuthError("provider 가 키를 거부했습니다.")
        if isinstance(exc, (openai.APITimeoutError, httpx.TimeoutException)):
            return LLMTimeoutError("LLM 응답 시간이 초과되었습니다.")
        if isinstance(exc, (openai.APIConnectionError, httpx.TransportError)):
            return LLMConnectionError("LLM 서버에 연결할 수 없습니다.")
        return exc

    @staticmethod
    def _to_langchain(messages: list[ChatMessage]):
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

        mapping = {"system": SystemMessage, "user": HumanMessage, "assistant": AIMessage}
        return [mapping[m.role](content=m.content) for m in messages]


# 기존 이름 호환 별칭.
OpenAILLM = OpenAICompatibleLLM
