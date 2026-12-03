from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langchain_core.runnables import RunnableConfig

from apiserver.rag.retriever import Retriever
from apiserver.rag.schemas import ChatMessage, Document, SourceItem

SYSTEM_PROMPT = (
    "당신은 제공된 문서를 근거로 답하는 도우미입니다. "
    "문서에 없는 내용은 모른다고 답하세요."
)


class RagState(TypedDict, total=False):
    messages: Annotated[list[BaseMessage], add_messages]
    question: str
    documents: list[Document]
    answer: str


def _to_chat_messages(history: list[BaseMessage]) -> list[ChatMessage]:
    """LangChain 메시지를 우리 경계 타입으로 바꾼다."""
    converted: list[ChatMessage] = []
    for message in history:
        if isinstance(message, HumanMessage):
            converted.append(ChatMessage(role="user", content=str(message.content)))
        elif isinstance(message, AIMessage):
            converted.append(ChatMessage(role="assistant", content=str(message.content)))
    return converted


def _system_message(documents: list[Document]) -> ChatMessage:
    if documents:
        ids = ", ".join(document.id for document in documents)
        body = "\n\n".join(f"[{d.id}] {d.title}\n{d.content}" for d in documents)
        content = f"{SYSTEM_PROMPT}\n문서: {ids}\n\n{body}"
    else:
        content = f"{SYSTEM_PROMPT}\n검색된 문서 없음"
    return ChatMessage(role="system", content=content)


LLM_CONFIG_KEY = "llm"


def build_graph(
    retriever: Retriever,
    checkpointer: BaseCheckpointSaver | None = None,
) -> Any:
    """retrieve -> generate 두 노드로 이루어진 RAG 그래프를 만든다.

    LLM 은 그래프에 박지 않고 실행 시점의 `config["configurable"]["llm"]` 로 받는다. 그래야 사용자마다,
    질문마다 다른 LLM 을 쓰면서도 그래프와 체크포인터(대화 이력)를 공유한다.
    LLM 은 상태(`RagState`)에 넣지 않는다. 상태는 체크포인트에 저장되기 때문이다.

    외부로 나가는 이벤트는 `stream_mode="custom"` 으로 직접 내보낸다. 그래프 내부 상태의
    모양이 이벤트 규약으로 새지 않게 하려는 의도다.
    """

    def retrieve(state: RagState) -> dict[str, Any]:
        documents = retriever.search(state["question"])
        writer = get_stream_writer()
        writer(
            {
                "event": "sources",
                "sources": [SourceItem.from_document(d).model_dump() for d in documents],
            }
        )
        return {"documents": documents}

    async def generate(state: RagState, config: RunnableConfig) -> dict[str, Any]:
        llm = config["configurable"][LLM_CONFIG_KEY]
        writer = get_stream_writer()
        documents = state.get("documents", [])
        history = _to_chat_messages(state.get("messages", []))

        # 이력(messages)에는 이전 턴만 있다. 이번 질문을 마지막 user 메시지로 붙인다.
        prompt = [
            _system_message(documents),
            *history,
            ChatMessage(role="user", content=state["question"]),
        ]

        pieces: list[str] = []
        async for token in llm.astream(prompt):
            pieces.append(token)
            writer({"event": "token", "text": token})

        answer = "".join(pieces)
        return {
            "answer": answer,
            "messages": [
                HumanMessage(content=state["question"]),
                AIMessage(content=answer),
            ],
        }

    graph = StateGraph(RagState)
    graph.add_node("retrieve", retrieve)
    graph.add_node("generate", generate)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", END)

    return graph.compile(checkpointer=checkpointer or InMemorySaver())
