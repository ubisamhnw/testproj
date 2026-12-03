import asyncio
from collections.abc import AsyncIterator

from apiserver.rag.llm import FakeLLM
from apiserver.rag.retriever import InMemoryRetriever
from apiserver.rag.schemas import (
    ChatMessage,
    DoneEvent,
    ErrorEvent,
    SourcesEvent,
    StartEvent,
    TokenEvent,
)
from apiserver.rag.service import ChatService

SECRET = "sk-LEAK-ME-12345 C:\\secret\\path\\file.py"


class FailingLLM:
    async def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        raise RuntimeError(f"upstream exploded {SECRET}")
        yield  # pragma: no cover


class FailingRetriever:
    def search(self, query: str, k: int = 3):
        raise RuntimeError(f"index corrupted {SECRET}")


class CountingLLM:
    """토큰을 하나씩 천천히 내보내고, 몇 개까지 만들었는지 기록한다."""

    def __init__(self, total: int = 50) -> None:
        self.total = total
        self.produced = 0

    async def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        for index in range(self.total):
            self.produced += 1
            yield f"t{index} "
            await asyncio.sleep(0.01)


class _BoundService:
    """서비스와 기본 LLM 을 묶는다. LLM 은 생성자가 아니라 `stream` 호출마다 넘긴다."""

    def __init__(self, service: ChatService, llm) -> None:
        self.service = service
        self.llm = llm

    def stream(self, question, conversation_id, user_id, llm=None):
        return self.service.stream(question, conversation_id, user_id, llm or self.llm)


def make_service(llm=None, retriever=None) -> _BoundService:
    service = ChatService(retriever=retriever or InMemoryRetriever())
    return _BoundService(service, llm or FakeLLM())


USER_ID = 1


async def collect(service, question: str, conversation_id=None, user_id=USER_ID, llm=None):
    return [event async for event in service.stream(question, conversation_id, user_id, llm)]


async def test_event_order_is_start_sources_tokens_done():
    events = await collect(make_service(), "RAG 검색 증강 생성이 뭐야")

    kinds = [event.event for event in events]
    assert kinds[0] == "start"
    assert kinds[1] == "sources"
    assert kinds[-1] == "done"
    assert all(kind == "token" for kind in kinds[2:-1])
    assert kinds.count("token") >= 1
    assert isinstance(events[0], StartEvent)
    assert isinstance(events[1], SourcesEvent)
    assert isinstance(events[-1], DoneEvent)


async def test_new_conversation_id_is_generated_when_missing():
    first = (await collect(make_service(), "질문 하나"))[0]
    second = (await collect(make_service(), "질문 하나"))[0]

    assert first.conversation_id
    assert second.conversation_id
    assert first.conversation_id != second.conversation_id


async def test_given_conversation_id_is_used_as_is():
    events = await collect(make_service(), "질문", conversation_id="my-conv_1")

    assert events[0].conversation_id == "my-conv_1"


async def test_history_is_kept_per_conversation_in_same_service():
    service = make_service()

    await collect(service, "첫 질문입니다", conversation_id="c1")
    events = await collect(service, "두 번째 질문입니다", conversation_id="c1")

    text = "".join(e.text for e in events if isinstance(e, TokenEvent))
    assert "이전 대화 1턴" in text


async def test_llm_error_becomes_error_event_without_done():
    events = await collect(make_service(llm=FailingLLM()), "질문")

    kinds = [event.event for event in events]
    assert kinds[0] == "start"
    assert kinds[-1] == "error"
    assert "done" not in kinds
    error = events[-1]
    assert isinstance(error, ErrorEvent)
    assert error.code == "llm_error"
    assert error.message


async def test_retrieval_error_becomes_error_event():
    events = await collect(make_service(retriever=FailingRetriever()), "질문")

    assert events[-1].event == "error"
    assert events[-1].code == "retrieval_error"
    assert "done" not in [event.event for event in events]


async def test_error_message_does_not_leak_internal_details():
    for service in (
        make_service(llm=FailingLLM()),
        make_service(retriever=FailingRetriever()),
    ):
        events = await collect(service, "질문")
        error_json = events[-1].model_dump_json()

        assert "sk-LEAK-ME" not in error_json
        assert "secret" not in error_json
        assert ".py" not in error_json
        assert "Traceback" not in error_json
        assert "upstream exploded" not in error_json
        assert "index corrupted" not in error_json


async def test_closing_stream_early_stops_generation():
    llm = CountingLLM(total=50)
    service = make_service(llm=llm)

    stream = service.stream("질문", None, USER_ID)  # 묶인 기본 LLM 사용
    seen_tokens = 0
    async for event in stream:
        if isinstance(event, TokenEvent):
            seen_tokens += 1
            if seen_tokens == 3:
                break
    await stream.aclose()

    produced_at_close = llm.produced
    await asyncio.sleep(0.2)

    assert produced_at_close < 50
    assert llm.produced == produced_at_close  # 닫은 뒤에는 더 만들지 않는다


async def test_history_continues_when_a_different_llm_is_given_on_the_second_question():
    service = make_service()
    other = CountingLLM(total=2)

    await collect(service, "첫 질문입니다", conversation_id="c-switch")
    events = await collect(service, "두 번째입니다", conversation_id="c-switch", llm=other)

    assert other.produced == 2
    assert events[-1].event == "done"


async def test_the_llm_given_per_call_is_the_one_used():
    service = make_service(llm=CountingLLM(total=1))
    other = CountingLLM(total=3)

    await collect(service, "질문", llm=other)

    assert other.produced == 3
    assert service.llm.produced == 0


async def test_service_keeps_working_after_error():
    service = make_service(llm=FailingLLM())
    await collect(service, "첫 요청")

    healthy = make_service()
    events = await collect(healthy, "다음 요청")

    assert events[-1].event == "done"
