import dataclasses
import json
from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient

from apiserver.api.v1.chat import get_llm_resolver
from apiserver.llm import registry
from apiserver.llm.crypto import KeyCipher
from apiserver.rag.schemas import ChatMessage
from apiserver.rag.service import ConversationNotFoundError


def parse_sse(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.replace("\r\n", "\n").strip().split("\n\n"):
        name, data_lines = None, []
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:"):].strip())
        if name is not None:
            events.append((name, json.loads("\n".join(data_lines))))
    return events


@pytest.fixture
def client(logged_in_client):
    return logged_in_client


def post(client: TestClient, body: dict):
    return client.post("/api/v1/chat/stream", json=body)


def test_stream_returns_event_stream_with_expected_order(client):
    response = post(client, {"question": "RAG가 뭐야?"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    kinds = [name for name, _ in events]
    assert kinds[0] == "start"
    assert kinds[1] == "sources"
    assert kinds[-1] == "done"
    assert kinds.count("token") >= 1
    assert all(isinstance(data, dict) for _, data in events)


def test_token_events_have_text(client):
    events = parse_sse(post(client, {"question": "RAG가 뭐야?"}).text)

    tokens = [data for name, data in events if name == "token"]
    assert tokens
    assert all(isinstance(token["text"], str) for token in tokens)
    assert "".join(token["text"] for token in tokens).strip()


def test_start_event_has_new_conversation_id_when_omitted(client):
    events = parse_sse(post(client, {"question": "RAG가 뭐야?"}).text)

    name, data = events[0]
    assert name == "start"
    assert data["conversation_id"]


def test_given_conversation_id_is_echoed(client):
    events = parse_sse(post(client, {"question": "질문", "conversation_id": "abc-1_X"}).text)

    assert events[0][1]["conversation_id"] == "abc-1_X"


def test_sources_have_id_title_snippet(client):
    events = parse_sse(post(client, {"question": "RAG 검색 증강 생성이 뭐야"}).text)

    sources = dict(events)["sources"]["sources"]
    assert sources
    for source in sources:
        assert source["id"] and source["title"] and source["snippet"]


def test_unrelated_question_has_empty_sources_and_done(client):
    events = parse_sse(post(client, {"question": "zzqxj wvvk"}).text)

    assert dict(events)["sources"]["sources"] == []
    assert events[-1][0] == "done"


def test_same_conversation_reflects_history_and_others_do_not(client):
    post(client, {"question": "첫 질문", "conversation_id": "c1"})
    second = parse_sse(post(client, {"question": "두 번째", "conversation_id": "c1"}).text)
    other = parse_sse(post(client, {"question": "두 번째", "conversation_id": "c2"}).text)

    second_text = "".join(d["text"] for n, d in second if n == "token")
    other_text = "".join(d["text"] for n, d in other if n == "token")
    assert "이전 대화 1턴" in second_text
    assert "이전 대화 0턴" in other_text


@pytest.mark.parametrize(
    "body",
    [
        {"question": "   "},
        {"question": ""},
        {},
        {"question": "가" * 4001},
        {"question": "질문", "conversation_id": "../x"},
        {"question": "질문", "conversation_id": ""},
        {"question": "질문", "conversation_id": "a" * 65},
        {"question": "질문", "conversation_id": "공백 있음"},
    ],
)
def test_invalid_requests_are_rejected_with_422(client, body):
    response = post(client, body)

    assert response.status_code == 422
    assert not response.headers["content-type"].startswith("text/event-stream")


def test_question_at_max_length_is_accepted(client):
    response = post(client, {"question": "가" * 4000})

    assert response.status_code == 200


class FailingLLM:
    async def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        raise RuntimeError("upstream exploded sk-SECRET-KEY")
        yield  # pragma: no cover


class _FailingResolver:
    def resolve(self, user_id: int):
        return FailingLLM()


def test_llm_failure_ends_with_error_event_and_server_keeps_working(logged_in_client):
    client = logged_in_client
    app = client.app
    app.dependency_overrides[get_llm_resolver] = lambda: _FailingResolver()

    events = parse_sse(post(client, {"question": "RAG가 뭐야?"}).text)

    assert events[-1][0] == "error"
    assert "done" not in [name for name, _ in events]
    assert events[-1][1]["code"] == "llm_error"
    assert events[-1][1]["message"]
    assert "sk-SECRET-KEY" not in json.dumps(events, ensure_ascii=False)

    app.dependency_overrides.clear()
    healthy = parse_sse(post(client, {"question": "RAG가 뭐야?"}).text)
    assert healthy[-1][0] == "done"


def test_operation_id_is_chat_stream(client):
    schema = client.get("/openapi.json").json()

    operation = schema["paths"]["/api/v1/chat/stream"]["post"]
    assert operation["operationId"] == "chat_stream"
    assert "text/event-stream" in operation["responses"]["200"]["content"]


# --- 인증과 대화 소유권 -------------------------------------------------------------


def login_as(client, username, password="correct-password"):
    client.cookies.clear()
    response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response


def test_chat_without_a_session_is_401_and_not_an_event_stream(make_app):
    app = make_app()
    with TestClient(app) as anonymous:
        response = post(anonymous, {"question": "안녕"})

    assert response.status_code == 401
    assert not response.headers["content-type"].startswith("text/event-stream")


def test_chat_for_an_account_that_must_change_the_password_is_403(make_app, add_user):
    app = make_app()
    add_user(app, "newbie", must_change=True)
    with TestClient(app) as client:
        login_as(client, "newbie")
        response = post(client, {"question": "안녕"})

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "password_change_required"


@pytest.fixture
def two_user_app(make_app, add_user):
    app = make_app()
    add_user(app, "alice")
    add_user(app, "bob")
    return app


def test_another_users_conversation_is_404_and_not_an_event_stream(two_user_app):
    with TestClient(two_user_app) as client:
        login_as(client, "alice")
        post(client, {"question": "alice의 비밀 질문", "conversation_id": "c1"})

        login_as(client, "bob")
        response = post(client, {"question": "훔쳐보기", "conversation_id": "c1"})

    assert response.status_code == 404
    assert not response.headers["content-type"].startswith("text/event-stream")


def test_a_foreign_conversation_is_indistinguishable_from_one_that_never_existed(two_user_app):
    """bob 이 alice 의 id 로 요청한 결과가, 아무도 만든 적 없는 대화에 접근한 결과와 같아야 한다.

    소유 기록이 없는 id 는 새 대화가 되므로 "없는 대화"는 service 계층의 예외로 비교한다.
    """
    import asyncio

    app = two_user_app
    with TestClient(app) as client:
        login_as(client, "alice")
        post(client, {"question": "질문", "conversation_id": "c1"})
        login_as(client, "bob")
        foreign = post(client, {"question": "질문", "conversation_id": "c1"})

    service = app.state.chat_service

    async def run(user_id, conversation_id):
        try:
            async for _ in service.stream("질문", conversation_id, user_id, FailingLLM()):
                pass
        except ConversationNotFoundError as exc:
            return str(exc)
        return None

    alice_id = app.state.auth.users.get_by_username("alice").id
    bob_id = app.state.auth.users.get_by_username("bob").id
    foreign_message = asyncio.run(run(bob_id, "c1"))

    assert foreign.status_code == 404
    assert foreign.json()["detail"]["code"] == "conversation_not_found"
    assert foreign_message is not None
    assert "alice" not in foreign.text and str(alice_id) not in foreign.text


def test_own_conversation_continues(two_user_app):
    with TestClient(two_user_app) as client:
        login_as(client, "alice")
        post(client, {"question": "첫 질문", "conversation_id": "c1"})
        second = parse_sse(post(client, {"question": "두 번째", "conversation_id": "c1"}).text)

    text = "".join(d["text"] for n, d in second if n == "token")
    assert "이전 대화 1턴" in text


def test_the_other_users_history_never_reaches_the_llm(two_user_app):
    with TestClient(two_user_app) as client:
        login_as(client, "alice")
        post(client, {"question": "alice 의 첫 질문", "conversation_id": "c1"})
        post(client, {"question": "alice 의 둘째 질문", "conversation_id": "c1"})

        login_as(client, "bob")
        mine = parse_sse(post(client, {"question": "bob 의 질문", "conversation_id": "bobs"}).text)

    text = "".join(d["text"] for n, d in mine if n == "token")
    assert "이전 대화 0턴" in text
    assert "alice" not in text


def test_two_users_choosing_the_same_id_do_not_mix_histories(two_user_app):
    with TestClient(two_user_app) as client:
        login_as(client, "alice")
        post(client, {"question": "alice 질문", "conversation_id": "shared"})
        login_as(client, "bob")
        response = post(client, {"question": "bob 질문", "conversation_id": "shared"})

    # 먼저 쓴 사람(alice)이 소유하므로 bob 은 404 이고, alice 의 이력은 새지 않는다.
    assert response.status_code == 404
    assert "alice" not in response.text


# --- 사용자별 LLM 설정 ---------------------------------------------------------------


class MarkerLLM:
    """어느 설정으로 만든 LLM 인지 답변에 표시한다."""

    def __init__(self, marker: str) -> None:
        self.marker = marker

    async def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        history_turns = sum(1 for m in messages if m.role == "user") - 1
        yield f"[{self.marker}] turns={history_turns}"


@pytest.fixture
def marker_models(monkeypatch):
    """`openai` provider 의 팩토리를 가짜로 바꿔, 모델 이름이 답변에 나오게 한다."""
    real = registry.get_provider("openai")

    def build(config):
        return MarkerLLM(f"user-model:{config.model}")

    monkeypatch.setitem(registry._BY_ID, "openai", dataclasses.replace(real, build=build))


def answer_text(response) -> str:
    return "".join(d["text"] for n, d in parse_sse(response.text) if n == "token")


def user_id(app, name: str) -> int:
    return app.state.auth.users.get_by_username(name).id


def save_openai(app, name: str, model: str, key: str = "sk-user-key-1111") -> None:
    app.state.llm_settings.save(user_id(app, name), provider="openai", model=model, api_key=key)


def test_a_user_without_settings_chats_with_the_server_default_llm(two_user_app):
    with TestClient(two_user_app) as client:
        login_as(client, "alice")
        response = post(client, {"question": "기본 LLM 질문"})

    assert response.status_code == 200
    assert "[fake]" in answer_text(response)


def test_a_user_with_settings_uses_their_llm_and_others_are_unaffected(
    two_user_app, marker_models
):
    save_openai(two_user_app, "alice", "alice-model")
    with TestClient(two_user_app) as client:
        login_as(client, "alice")
        alice = post(client, {"question": "질문"})
        login_as(client, "bob")
        bob = post(client, {"question": "질문"})

    assert "[user-model:alice-model]" in answer_text(alice)
    assert "[fake]" in answer_text(bob)


def test_saved_settings_apply_from_the_next_question_without_a_restart(
    two_user_app, marker_models
):
    app = two_user_app
    with TestClient(app) as client:
        login_as(client, "alice")
        before = post(client, {"question": "질문"})
        save_openai(app, "alice", "new-model")
        after = post(client, {"question": "질문"})

    assert "[fake]" in answer_text(before)
    assert "[user-model:new-model]" in answer_text(after)


def test_history_continues_when_the_model_changes_mid_conversation(two_user_app, marker_models):
    app = two_user_app
    with TestClient(app) as client:
        login_as(client, "alice")
        save_openai(app, "alice", "model-a")
        first = post(client, {"question": "첫 질문", "conversation_id": "c1"})
        save_openai(app, "alice", "model-b", key=None)
        second = post(client, {"question": "둘째 질문", "conversation_id": "c1"})

    assert "[user-model:model-a] turns=0" in answer_text(first)
    assert "[user-model:model-b] turns=1" in answer_text(second)


def test_undecryptable_settings_end_with_409_json_before_streaming(two_user_app, marker_models):
    app = two_user_app
    save_openai(app, "alice", "m")
    stored = app.state.llm_settings_repo.get(user_id(app, "alice"))
    other_cipher = KeyCipher("ZHVtbXktY29udHJhY3Qta2V5LW5vdC1mb3ItdXNlISE=")
    app.state.llm_settings_repo.save(
        user_id(app, "alice"),
        provider=stored.provider,
        model=stored.model,
        api_key_enc=other_cipher.encrypt("sk-user-key-1111"),
        api_key_last4=stored.api_key_last4,
        base_url=None,
        now=5,
    )
    with TestClient(app) as client:
        login_as(client, "alice")
        response = post(client, {"question": "질문"})

    assert response.status_code == 409
    assert not response.headers["content-type"].startswith("text/event-stream")
    assert response.json()["detail"]["code"] == "llm_settings_unusable"
    assert "sk-user-key-1111" not in response.text


def test_a_stored_address_that_no_longer_passes_the_policy_is_409_without_the_address(
    two_user_app,
):
    app = two_user_app
    bad_url = "http://169.254.169.254/latest/meta-data"
    app.state.llm_settings_repo.save(
        user_id(app, "alice"),
        provider="custom",
        model="llama3",
        api_key_enc=None,
        api_key_last4=None,
        base_url=bad_url,
        now=5,
    )
    with TestClient(app) as client:
        login_as(client, "alice")
        response = post(client, {"question": "질문"})

    assert response.status_code == 409
    assert not response.headers["content-type"].startswith("text/event-stream")
    assert response.json()["detail"]["code"] == "llm_settings_unusable"
    assert "169.254" not in response.text
    assert bad_url not in response.text
