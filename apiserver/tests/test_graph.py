from collections.abc import AsyncIterator

from langgraph.checkpoint.memory import InMemorySaver

from apiserver.rag.graph import build_graph
from apiserver.rag.llm import FakeLLM
from apiserver.rag.retriever import InMemoryRetriever
from apiserver.rag.schemas import ChatMessage


class RecordingLLM:
    """FakeLLM 을 감싸 generate 노드가 넘긴 메시지를 기록한다."""

    def __init__(self) -> None:
        self.calls: list[list[ChatMessage]] = []
        self._inner = FakeLLM()

    async def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        self.calls.append(list(messages))
        async for token in self._inner.astream(messages):
            yield token


class _Bound:
    """그래프와 기본 LLM 을 묶는다. LLM 은 그래프가 아니라 호출마다 전달한다."""

    def __init__(self, graph, llm) -> None:
        self.graph = graph
        self.llm = llm

    def astream(self, inputs, config, stream_mode):
        config = {"configurable": {**config["configurable"], "llm": self.llm}}
        return self.graph.astream(inputs, config, stream_mode=stream_mode)


def make_graph(llm=None, retriever=None, checkpointer=None):
    llm = llm or RecordingLLM()
    retriever = retriever or InMemoryRetriever()
    graph = build_graph(retriever=retriever, checkpointer=checkpointer)
    return _Bound(graph, llm), llm


async def run(graph, question: str, thread_id: str, llm=None) -> list[dict]:
    events: list[dict] = []
    if llm is not None:
        graph = _Bound(graph.graph, llm)
    config = {"configurable": {"thread_id": thread_id}}
    async for event in graph.astream(
        {"question": question}, config, stream_mode="custom"
    ):
        events.append(event)
    return events


async def test_sources_event_comes_before_tokens():
    graph, _ = make_graph()

    events = await run(graph, "RAG 검색 증강 생성이 뭐야", "t1")

    kinds = [event["event"] for event in events]
    assert kinds[0] == "sources"
    assert "token" in kinds
    assert kinds.index("sources") < kinds.index("token")
    assert kinds.count("sources") == 1


async def test_sources_contain_id_title_snippet():
    graph, _ = make_graph()

    events = await run(graph, "RAG 검색 증강 생성이 뭐야", "t1")

    sources = events[0]["sources"]
    assert len(sources) >= 1
    for source in sources:
        assert source["id"] and source["title"] and source["snippet"]


async def test_second_question_in_same_thread_includes_history():
    graph, llm = make_graph()

    await run(graph, "첫 번째 RAG 질문", "same")
    await run(graph, "두 번째 질문", "same")

    second_call = llm.calls[1]
    contents = [m.content for m in second_call]
    assert any("첫 번째 RAG 질문" in c for c in contents)
    first_answer = "".join(
        e["text"] for e in await _tokens_of(llm.calls[0])
    )
    assert any(first_answer.strip() and first_answer.strip() in c for c in contents)
    assert any("두 번째 질문" in c for c in contents)


async def _tokens_of(messages):
    return [{"text": token} async for token in FakeLLM().astream(messages)]


async def test_different_threads_do_not_share_history():
    graph, llm = make_graph()

    await run(graph, "c1 만의 질문", "c1")
    await run(graph, "c2 질문", "c2")

    c2_contents = [m.content for m in llm.calls[1]]
    assert not any("c1 만의 질문" in c for c in c2_contents)


async def test_no_related_documents_gives_empty_sources_and_finishes():
    graph, _ = make_graph()

    events = await run(graph, "zzqxj wvvk", "t-empty")

    assert events[0]["event"] == "sources"
    assert events[0]["sources"] == []
    assert any(e["event"] == "token" for e in events)


async def test_llm_given_per_call_is_the_one_used():
    graph, first_llm = make_graph()
    second_llm = RecordingLLM()

    await run(graph, "첫 질문", "t-per-call")
    await run(graph, "두 번째 질문", "t-per-call", llm=second_llm)

    assert len(first_llm.calls) == 1
    assert len(second_llm.calls) == 1


async def test_history_continues_when_the_llm_changes_between_questions():
    graph, _ = make_graph()
    other = RecordingLLM()

    await run(graph, "이어지는 첫 질문", "t-switch")
    await run(graph, "모델을 바꾼 질문", "t-switch", llm=other)

    contents = [m.content for m in other.calls[0]]
    assert any("이어지는 첫 질문" in c for c in contents)


async def test_checkpoints_do_not_store_the_llm_object_or_key():
    saver = InMemorySaver()
    secret_llm = RecordingLLM()
    secret_llm.api_key = "sk-CHECKPOINT-LEAK-999"
    graph, _ = make_graph(llm=secret_llm, checkpointer=saver)

    await run(graph, "체크포인트 검사 질문", "t-ckpt")

    stored_text = repr(saver.storage) + repr(saver.blobs) + repr(saver.writes)
    assert "sk-CHECKPOINT-LEAK-999" not in stored_text
    assert "RecordingLLM" not in stored_text
    for checkpoint in saver.list({"configurable": {"thread_id": "t-ckpt"}}):
        assert "llm" not in checkpoint.config["configurable"]
        assert "llm" not in checkpoint.metadata


async def test_documents_are_passed_to_llm_in_system_message():
    graph, llm = make_graph()

    await run(graph, "RAG 검색 증강 생성이 뭐야", "t-doc")

    system_messages = [m.content for m in llm.calls[0] if m.role == "system"]
    assert system_messages
    assert any("문서:" in content for content in system_messages)
