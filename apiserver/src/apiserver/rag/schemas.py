from typing import Annotated, Literal

from pydantic import BaseModel, Field

SNIPPET_LENGTH = 120


class Document(BaseModel):
    id: str
    title: str
    content: str


class SourceItem(BaseModel):
    """클라이언트에 전달되는 참고 문서 요약."""

    id: str
    title: str
    snippet: str

    @classmethod
    def from_document(cls, document: Document) -> "SourceItem":
        snippet = document.content.strip()
        if len(snippet) > SNIPPET_LENGTH:
            snippet = snippet[:SNIPPET_LENGTH].rstrip() + "..."
        return cls(id=document.id, title=document.title, snippet=snippet)


class ChatMessage(BaseModel):
    """LLM 경계에서 쓰는 단순 메시지. LangChain 타입과 분리되어 있다."""

    role: Literal["system", "user", "assistant"]
    content: str


class StartEvent(BaseModel):
    event: Literal["start"] = "start"
    conversation_id: str


class SourcesEvent(BaseModel):
    event: Literal["sources"] = "sources"
    sources: list[SourceItem]


class TokenEvent(BaseModel):
    event: Literal["token"] = "token"
    text: str


class DoneEvent(BaseModel):
    event: Literal["done"] = "done"


class ErrorEvent(BaseModel):
    event: Literal["error"] = "error"
    code: Literal["llm_error", "llm_auth_error", "retrieval_error", "internal_error"]
    message: str


ChatEvent = Annotated[
    StartEvent | SourcesEvent | TokenEvent | DoneEvent | ErrorEvent,
    Field(discriminator="event"),
]
