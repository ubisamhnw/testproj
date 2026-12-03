import logging
from collections.abc import AsyncIterator

import httpx
import openai
import pytest

from apiserver.llm.errors import LLMAuthError, LLMConnectionError, LLMTimeoutError
from apiserver.llm.providers import OpenAICompatibleLLM
from apiserver.rag.llm import FakeLLM
from apiserver.rag.retriever import InMemoryRetriever
from apiserver.rag.schemas import ChatMessage, ErrorEvent
from apiserver.rag.service import ChatService

# conftest 가 anyio 마커를 수집 마지막에 붙이므로, parametrize 와 함께 쓰는 async 테스트를 위해 명시한다.
pytestmark = pytest.mark.anyio

LEAKED_KEY = "sk-LEAK-0123456789"
LEAKED_URL = "http://10.9.8.7:11434/v1"
LEAK_TEXT = f"boom {LEAKED_KEY} {LEAKED_URL}"


class RaisingLLM:
    def __init__(self, error: Exception) -> None:
        self._error = error

    async def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        raise self._error
        yield  # pragma: no cover


async def collect(llm):
    service = ChatService(retriever=InMemoryRetriever())
    return [event async for event in service.stream("RAG 질문", None, 1, llm)]


@pytest.mark.parametrize(
    ("error", "code", "keyword"),
    [
        (LLMAuthError(LEAK_TEXT), "llm_auth_error", "키"),
        (LLMTimeoutError(LEAK_TEXT), "llm_error", "시간"),
        (LLMConnectionError(LEAK_TEXT), "llm_error", "연결"),
        (RuntimeError(LEAK_TEXT), "llm_error", "문제가 발생"),
    ],
)
async def test_provider_errors_are_classified_with_fixed_messages(error, code, keyword):
    events = await collect(RaisingLLM(error))

    last = events[-1]
    assert isinstance(last, ErrorEvent)
    assert last.code == code
    assert keyword in last.message
    assert "done" not in [event.event for event in events]


async def test_auth_error_message_tells_to_check_the_key_in_settings():
    last = (await collect(RaisingLLM(LLMAuthError("x"))))[-1]

    assert "설정" in last.message


async def test_timeout_and_connection_messages_differ():
    timeout = (await collect(RaisingLLM(LLMTimeoutError("x"))))[-1]
    connection = (await collect(RaisingLLM(LLMConnectionError("x"))))[-1]
    other = (await collect(RaisingLLM(RuntimeError("x"))))[-1]

    assert len({timeout.message, connection.message, other.message}) == 3
    assert "설정" in connection.message


@pytest.mark.parametrize(
    "error",
    [LLMAuthError(LEAK_TEXT), LLMTimeoutError(LEAK_TEXT), LLMConnectionError(LEAK_TEXT),
     RuntimeError(LEAK_TEXT)],
)
async def test_no_key_or_address_in_the_event_or_the_logs(error, caplog):
    with caplog.at_level(logging.DEBUG):
        events = await collect(RaisingLLM(error))

    assert LEAKED_KEY not in events[-1].model_dump_json()
    assert LEAKED_URL not in events[-1].model_dump_json()
    assert LEAKED_KEY not in caplog.text
    assert LEAKED_URL not in caplog.text
    assert "10.9.8.7" not in caplog.text
    assert type(error).__name__ in caplog.text


async def test_status_code_is_logged_without_the_message(caplog):
    class WithStatus(RuntimeError):
        status_code = 429

    with caplog.at_level(logging.DEBUG):
        await collect(RaisingLLM(WithStatus(LEAK_TEXT)))

    assert "429" in caplog.text
    assert LEAKED_KEY not in caplog.text


@pytest.mark.parametrize(
    "error",
    [LLMAuthError("x"), LLMTimeoutError("x"), LLMConnectionError("x"), RuntimeError("x")],
)
async def test_the_next_request_is_fine_after_each_error(error):
    service = ChatService(retriever=InMemoryRetriever())

    first = [e async for e in service.stream("질문", None, 1, RaisingLLM(error))]
    second = [e async for e in service.stream("다음 질문", None, 1, FakeLLM())]

    assert first[-1].event == "error"
    assert second[-1].event == "done"


# --- 어댑터가 SDK 예외를 우리 예외로 바꾼다 ------------------------------------------------


def _llm_with_transport(handler):
    llm = OpenAICompatibleLLM(model="m", api_key="sk-test", base_url="http://127.0.0.1:9/v1")
    transport = httpx.MockTransport(handler)
    llm._model.root_async_client._client = httpx.AsyncClient(transport=transport)
    llm._model.async_client = openai.AsyncOpenAI(
        api_key="sk-test",
        base_url="http://127.0.0.1:9/v1",
        http_client=httpx.AsyncClient(transport=transport),
        max_retries=0,
    ).chat.completions
    return llm


async def _drain(llm):
    return [token async for token in llm.astream([ChatMessage(role="user", content="hi")])]


@pytest.mark.parametrize("status", [401, 403])
async def test_adapter_maps_auth_errors(status):
    llm = _llm_with_transport(
        lambda request: httpx.Response(status, json={"error": {"message": LEAK_TEXT}})
    )

    with pytest.raises(LLMAuthError) as exc_info:
        await _drain(llm)

    assert LEAKED_KEY not in str(exc_info.value)


async def test_adapter_maps_timeouts():
    def handler(request):
        raise httpx.ReadTimeout(LEAK_TEXT, request=request)

    with pytest.raises(LLMTimeoutError) as exc_info:
        await _drain(_llm_with_transport(handler))

    assert LEAKED_KEY not in str(exc_info.value)


async def test_adapter_maps_connection_errors():
    def handler(request):
        raise httpx.ConnectError(LEAK_TEXT, request=request)

    with pytest.raises(LLMConnectionError) as exc_info:
        await _drain(_llm_with_transport(handler))

    assert LEAKED_KEY not in str(exc_info.value)
    assert LEAKED_URL not in str(exc_info.value)


async def test_adapter_leaves_other_errors_as_generic_failures():
    llm = _llm_with_transport(
        lambda request: httpx.Response(500, json={"error": {"message": "server broke"}})
    )

    with pytest.raises(Exception) as exc_info:
        await _drain(llm)

    assert not isinstance(
        exc_info.value, (LLMAuthError, LLMTimeoutError, LLMConnectionError)
    )
