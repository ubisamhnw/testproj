import logging
import uuid
from collections.abc import AsyncIterator
from typing import Literal

from langgraph.checkpoint.base import BaseCheckpointSaver

from apiserver.llm.errors import LLMAuthError, LLMConnectionError, LLMTimeoutError
from apiserver.llm.providers import LLM
from apiserver.rag.graph import LLM_CONFIG_KEY, build_graph
from apiserver.rag.retriever import Retriever
from apiserver.rag.schemas import (
    ChatEvent,
    DoneEvent,
    ErrorEvent,
    SourceItem,
    SourcesEvent,
    StartEvent,
    TokenEvent,
)

logger = logging.getLogger(__name__)

ErrorCode = Literal["llm_error", "llm_auth_error", "retrieval_error", "internal_error"]

# 클라이언트에 보내는 문구는 고정한다. 원본 예외 문자열, 스택, 경로는 로그에만 남긴다.
ERROR_MESSAGES: dict[str, str] = {
    "llm_error": "답변을 생성하는 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.",
    "llm_auth_error": "LLM provider 가 API 키를 거부했습니다. 설정에서 키를 확인해 주세요.",
    "retrieval_error": "관련 문서를 검색하는 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.",
    "internal_error": "요청을 처리하는 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.",
}


# 새 이벤트 코드를 만들지 않고 llm_error 의 메시지로 시간 초과와 연결 실패를 구분한다.
LLM_TIMEOUT_MESSAGE = "LLM 응답 시간이 초과되었습니다. 잠시 후 다시 시도하거나 설정을 확인해 주세요."
LLM_CONNECTION_MESSAGE = (
    "LLM 서버에 연결할 수 없습니다. 설정의 주소와 서버 상태를 확인해 주세요."
)


class ConversationNotFoundError(Exception):
    """없는 대화이거나 다른 사용자의 대화다. 두 경우를 구분하지 않는다(존재 여부를 숨긴다)."""

    def __init__(self) -> None:
        super().__init__("대화를 찾을 수 없습니다.")


class _StageTracker:
    """그래프 노드 어디까지 진행됐는지 기록해 예외를 단계별로 분류한다."""

    def __init__(self) -> None:
        self.sources_sent = False


class ChatService:
    """그래프를 실행해 `ChatEvent` 비동기 스트림으로 바꾼다. API 계층은 LangGraph 를 모른다."""

    def __init__(
        self,
        retriever: Retriever,
        checkpointer: BaseCheckpointSaver | None = None,
    ) -> None:
        self._graph = build_graph(retriever=retriever, checkpointer=checkpointer)
        # conversation_id -> 소유자 user_id. 이력과 같은 수명(메모리)이다.
        self._owners: dict[str, int] = {}

    def claim(self, conversation_id: str | None, user_id: int) -> str:
        """대화를 사용자에게 묶고 쓸 conversation_id 를 돌려준다.

        스트림을 시작하기 전에 호출해야 한다. 소유자가 다르면 이력에 접근하기 전에
        `ConversationNotFoundError` 를 낸다. 소유 기록이 없는 id 는 처음 쓴 사용자가 소유한다.
        """
        if conversation_id is None:
            conversation_id = uuid.uuid4().hex
        owner = self._owners.setdefault(conversation_id, user_id)
        if owner != user_id:
            raise ConversationNotFoundError()
        return conversation_id

    async def stream(
        self,
        question: str,
        conversation_id: str | None,
        user_id: int | None,
        llm: LLM,
    ) -> AsyncIterator[ChatEvent]:
        """`llm` 은 호출마다 받는다(사용자별 설정으로 만든 것이거나 서버 기본 LLM)."""
        if user_id is None:
            raise ValueError("user_id 가 필요합니다.")
        conversation_id = self.claim(conversation_id, user_id)
        yield StartEvent(conversation_id=conversation_id)

        tracker = _StageTracker()
        # 내부 thread_id 에 user_id 를 넣어, 소유 맵이 뿜리더라도 이력이 섞이지 않게 한다(이중 방어).
        config = {
            "configurable": {
                "thread_id": f"{user_id}:{conversation_id}",
                LLM_CONFIG_KEY: llm,
            }
        }
        events = self._graph.astream({"question": question}, config, stream_mode="custom")

        try:
            async for raw in events:
                kind = raw.get("event")
                if kind == "sources":
                    tracker.sources_sent = True
                    yield SourcesEvent(
                        sources=[SourceItem(**source) for source in raw["sources"]]
                    )
                elif kind == "token":
                    yield TokenEvent(text=raw["text"])
            yield DoneEvent()
        except Exception as exc:  # noqa: BLE001 - 스트림 중 모든 오류를 이벤트로 바꾼다
            code = self._classify(tracker, exc)
            # 예외 메시지와 스택은 기록하지 않는다(SDK 오류 문자열에 키의 일부나 주소가 섞일 수 있다).
            # 예외 클래스 이름과 상태 코드만 남긴다.
            logger.error(
                "chat stream failed (code=%s, conversation_id=%s, error=%s, status=%s)",
                code,
                conversation_id,
                type(exc).__name__,
                getattr(exc, "status_code", None),
            )
            yield ErrorEvent(code=code, message=self._message(code, exc))
        finally:
            # 소비자가 중간에 닫으면 GeneratorExit 가 여기로 오고, 그래프 스트림도 함께 정리한다.
            await events.aclose()

    @staticmethod
    def _classify(tracker: _StageTracker, exc: Exception) -> ErrorCode:
        # sources 이벤트가 나가기 전이면 검색 단계, 이후면 생성 단계의 실패다.
        if not tracker.sources_sent:
            return "retrieval_error"
        if isinstance(exc, LLMAuthError):
            return "llm_auth_error"
        return "llm_error"

    @staticmethod
    def _message(code: ErrorCode, exc: Exception) -> str:
        if isinstance(exc, LLMTimeoutError):
            return LLM_TIMEOUT_MESSAGE
        if isinstance(exc, LLMConnectionError):
            return LLM_CONNECTION_MESSAGE
        return ERROR_MESSAGES[code]
