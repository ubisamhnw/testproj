import socket

import pytest

from apiserver.core.config import Settings
from apiserver.rag.llm import FakeLLM, OpenAILLM, build_llm
from apiserver.rag.schemas import ChatMessage


async def collect(llm, messages):
    return [token async for token in llm.astream(messages)]


def user(text: str) -> ChatMessage:
    return ChatMessage(role="user", content=text)


def assistant(text: str) -> ChatMessage:
    return ChatMessage(role="assistant", content=text)


def system(text: str) -> ChatMessage:
    return ChatMessage(role="system", content=text)


async def test_fake_llm_is_deterministic():
    messages = [system("문서: doc-a, doc-b"), user("RAG가 뭐야?")]

    first = await collect(FakeLLM(), messages)
    second = await collect(FakeLLM(), messages)

    assert first == second
    assert len(first) > 1


async def test_fake_llm_answer_is_nonempty_and_marked_fake():
    tokens = await collect(FakeLLM(), [user("안녕")])

    text = "".join(tokens)
    assert text.strip()
    assert "fake" in text.lower()


async def test_fake_llm_output_reflects_history_length():
    short = await collect(FakeLLM(), [user("첫 질문")])
    long = await collect(
        FakeLLM(), [user("첫 질문"), assistant("첫 답변"), user("두 번째 질문")]
    )

    assert short != long


async def test_fake_llm_output_reflects_documents_in_system_message():
    without_docs = await collect(FakeLLM(), [system("검색된 문서 없음"), user("질문")])
    with_docs = await collect(FakeLLM(), [system("문서: doc-a, doc-b"), user("질문")])

    assert without_docs != with_docs


async def test_fake_llm_makes_no_network_calls():
    # conftest 의 block_network 가 외부 연결을 막고 있으므로, 실제로 연결을 시도하면 예외가 난다.
    probe = socket.socket()
    try:
        with pytest.raises(RuntimeError, match="네트워크"):
            probe.connect(("93.184.216.34", 80))
    finally:
        probe.close()

    tokens = await collect(FakeLLM(), [user("네트워크 없이")])

    assert tokens


def test_build_llm_selects_fake():
    llm = build_llm(Settings(_env_file=None, llm_provider="fake"))

    assert isinstance(llm, FakeLLM)


def test_build_llm_selects_openai_without_network():
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm_api_key="sk-test",
        llm_model="gpt-test",
    )

    llm = build_llm(settings)

    assert isinstance(llm, OpenAILLM)


def test_build_llm_selects_custom_without_api_key():
    settings = Settings(
        _env_file=None,
        llm_provider="custom",
        llm_model="llama3",
        llm_base_url="http://localhost:9999/v1",
    )

    llm = build_llm(settings)

    assert isinstance(llm, OpenAILLM)
