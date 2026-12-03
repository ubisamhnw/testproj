import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints
from sse_starlette.sse import EventSourceResponse

from apiserver.auth.deps import check_origin, error_detail, require_password_changed
from apiserver.auth.service import AuthContext
from apiserver.llm.crypto import KeyDecryptionError
from apiserver.llm.service import LLMResolver, UnusableSettingsError
from apiserver.rag.schemas import ChatEvent
from apiserver.rag.service import ChatService, ConversationNotFoundError

router = APIRouter(tags=["chat"], dependencies=[Depends(check_origin)])

MAX_QUESTION_LENGTH = 4000
CONVERSATION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


class ChatRequest(BaseModel):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_LENGTH),
    ] = Field(description="사용자 질문 (앞뒤 공백 제거 후 1~4000자)")
    conversation_id: str | None = Field(
        default=None,
        pattern=CONVERSATION_ID_PATTERN,
        description="이어갈 대화 식별자. 생략하면 서버가 새로 만든다.",
    )


def get_chat_service(request: Request) -> ChatService:
    return request.app.state.chat_service


def get_llm_resolver(request: Request) -> LLMResolver:
    return request.app.state.llm_resolver


def _serialize(event: ChatEvent) -> dict[str, str]:
    # event 이름은 SSE 필드로, 나머지는 data(JSON 객체)로 보낸다.
    payload = event.model_dump(exclude={"event"})
    return {"event": event.event, "data": json.dumps(payload, ensure_ascii=False)}


@router.post(
    "/chat/stream",
    operation_id="chat_stream",
    response_class=EventSourceResponse,
    summary="질문에 대한 답변을 SSE 로 스트리밍한다",
    responses={
        200: {
            "description": (
                "SSE 스트림. 이벤트: start(conversation_id), sources(sources), "
                "token(text), done 또는 error(code, message)."
            ),
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        },
        401: {"description": "로그인하지 않았거나 세션이 만료됨"},
        403: {"description": "비밀번호 변경이 필요함"},
        404: {"description": "대화를 찾을 수 없음(다른 사용자의 대화 포함)"},
        409: {"description": "저장된 LLM 설정을 사용할 수 없음(다시 저장 필요)"},
    },
)
async def chat_stream(
    body: ChatRequest,
    service: Annotated[ChatService, Depends(get_chat_service)],
    resolver: Annotated[LLMResolver, Depends(get_llm_resolver)],
    context: Annotated[AuthContext, Depends(require_password_changed)],
) -> EventSourceResponse:
    # 스트림을 시작하기 전에 소유권을 확인해, 거부될 때는 text/event-stream 이 아니라 일반 JSON 404 가 나가게 한다.
    user_id = context.user.id
    try:
        conversation_id = service.claim(body.conversation_id, user_id)
    except ConversationNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=error_detail("conversation_not_found", "대화를 찾을 수 없습니다."),
        ) from None

    # 사용자의 LLM 을 스트림 시작 전에 해석해, 실패하면 text/event-stream 이 아니라 JSON 409 가 나가게 한다.
    # 응답에는 저장된 주소와 키를 담지 않는다.
    try:
        llm = resolver.resolve(user_id)
    except (KeyDecryptionError, UnusableSettingsError):
        raise HTTPException(
            status_code=409,
            detail=error_detail(
                "llm_settings_unusable",
                "저장된 LLM 설정을 사용할 수 없습니다. 설정을 다시 확인해 저장해 주세요.",
            ),
        ) from None

    async def event_source() -> AsyncIterator[dict[str, str]]:
        async for event in service.stream(body.question, conversation_id, user_id, llm):
            yield _serialize(event)

    return EventSourceResponse(event_source())
