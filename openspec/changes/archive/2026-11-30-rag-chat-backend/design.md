# Design

## Context

동기와 범위는 `proposal.md`를, 요구사항은 `specs/rag-chat`, `specs/llm-config`, 그리고 추가되는 `specs/api-contract`를 참고한다. 챗봇 화면은 후속 change `rag-chat-ui`가 다룬다.

현재 상태 (확인한 사실):

- `apiserver`: `create_app()`이 `/api/v1` prefix로 라우터를 등록한다. 엔드포인트는 `GET /api/v1/health` 하나다. 설정 모듈, LLM 코드, 환경변수 처리는 없다. 의존성은 `fastapi`, `uvicorn[standard]`와 dev의 `pytest`, `httpx`다.
- 계약 흐름: `contract.render_openapi()`가 `contracts/openapi.json`을 만들고, `tests/test_contract.py`가 드리프트와 `operationId` 고유성을 검사한다. 새 라우트는 `operation_id`를 명시해야 한다.
- 개발 호스트는 Windows이고 셸은 Git Bash 또는 PowerShell이다.

설계 전에 실측한 사실 (임시 환경에서 확인하고 정리함):

- `langgraph 1.2.24`, `langchain-core 1.8.5`, `langchain-openai 1.8.5`, `pydantic-settings 2.16.3`, `sse-starlette 3.7.1`이 Python 3.12에서 해석된다.
- LangGraph `stream_mode="custom"`과 `get_stream_writer()`로 노드 안에서 토큰을 내보낼 수 있고, `astream`도 동일하게 동작한다. `InMemorySaver` 체크포인터와 `thread_id`로 같은 대화의 상태가 이어진다.
- `sse-starlette`의 `EventSourceResponse`가 `event:`/`data:` 형식으로 UTF-8 한글을 올바르게 내보낸다. FastAPI의 OpenAPI에는 이 응답이 `application/json`으로 기록된다(스트리밍임이 드러나지 않음). 계약에 `text/event-stream`을 기록하려면 `responses=`로 명시해야 한다.
- 클라이언트가 연결을 끊으면 `EventSourceResponse` 제너레이터에 `asyncio.CancelledError`가 전달된다. Vite 프록시를 거쳐 끊어도 서버가 이를 감지했다.

## Goals / Non-Goals

**Goals:**

- 검색과 LLM을 바꿔 끼울 수 있는 경계 위에 LangGraph 그래프를 세우고, 키 없이도 동작하는 개발/테스트 환경을 제공한다.
- 스트리밍 API를 UI 없이 `curl`로 끝까지 검증할 수 있게 하고, 기존 계약/드리프트 규칙 안에 넣어 `contracts/openapi.json`을 확정한다.
- LangChain 생태계의 큰 표면을 우리 코드 전체로 퍼뜨리지 않는다. 의존은 그래프와 LLM 어댑터에 가둔다.

**Non-Goals:**

- 실제 벡터 검색, 임베딩, 문서 수집은 하지 않는다.
- 대화 이력의 영속화, 사용자 구분, 인증은 하지 않는다.
- `testui` 변경은 하지 않는다(`rag-chat-ui`).

## Decisions

### 1. 백엔드 모듈 구성: `rag/` 패키지에 경계를 두고, API는 얇게 둔다

```
apiserver/src/apiserver/
+-- core/
|   +-- config.py          # Settings (pydantic-settings), get_settings()
+-- rag/
|   +-- __init__.py
|   +-- schemas.py         # Document, SourceItem, ChatMessage, ChatEvent 등 순수 데이터 모델
|   +-- retriever.py       # Retriever 프로토콜 + InMemoryRetriever + 시드 문서
|   +-- llm.py             # LLM 프로토콜 + FakeLLM + OpenAILLM, build_llm(settings)
|   +-- graph.py           # RagState, build_graph(retriever, llm, checkpointer)
|   +-- service.py         # ChatService: 그래프 실행 -> ChatEvent 비동기 스트림
+-- api/v1/
|   +-- chat.py            # POST /chat/stream (SSE 직렬화만 담당)
apiserver/.env.example
apiserver/tests/
+-- test_config.py  test_retriever.py  test_llm.py  test_graph.py  test_chat_service.py  test_chat_api.py
```

- 의존 방향은 `api -> service -> graph -> (retriever, llm)`이다. `api/v1/chat.py`는 LangGraph를 직접 import하지 않고 `ChatService`가 내놓는 `ChatEvent`만 SSE로 직렬화한다.
- `ChatService`는 앱 수명 동안 하나를 만들어 `app.state`에 두고, FastAPI 의존성(`Depends`)으로 주입한다. 테스트는 `app.dependency_overrides`로 가짜 서비스나 가짜 LLM을 꽂는다.
- 대안: 라우터 안에서 그래프를 바로 호출. 가장 짧지만 LangGraph 타입이 HTTP 계층으로 새고, 이벤트 형식이 바뀔 때 라우터를 고쳐야 한다. 서비스 계층을 하나 두는 쪽이 경계가 분명하다.
- 이전에 정한 `modules/<기능>/` 구조는 도메인 기능(users 등)이 생길 때 도입한다. RAG는 하나의 기능이라 `rag/` 하나로 묶는다.

### 2. 그래프: `retrieve -> generate` 두 노드, 상태는 최소로

```
START -> retrieve -> generate -> END

RagState (TypedDict):
  messages: Annotated[list[BaseMessage], add_messages]   # 대화 이력 (체크포인터가 보관)
  question: str
  documents: list[Document]
  answer: str
```

- `retrieve`: `retriever.search(question)`을 호출해 `documents`를 채우고, `get_stream_writer()`로 `sources` 이벤트를 내보낸다.
- `generate`: 이력(`messages`)과 `documents`로 프롬프트를 만들고 `llm.astream(...)`의 각 조각을 `token` 이벤트로 내보낸다. 끝나면 `answer`와 새 `messages`(질문과 답변)를 상태에 반영한다.
- 토큰과 sources는 `stream_mode="custom"`으로 내보낸다. 노드 갱신(`updates`)은 쓰지 않는다. 그래프 내부 상태 모양이 외부 이벤트 계약에 새지 않게 하려는 의도다.
- 체크포인터는 `InMemorySaver`이고 `thread_id = conversation_id`다. 이력은 `messages`에 누적된다.
- 대안: LangChain LCEL 체인으로 구성. 두 단계뿐이면 더 짧지만, 사용자가 LangGraph를 지정했고 이후 조건 분기, 재질문, 도구 호출을 같은 그래프에 노드로 추가하기 쉽다.
- 대안: `stream_mode="messages"`로 LLM 토큰을 자동 수집. LangChain 챗 모델 전용이라 `FakeLLM` 같은 자체 구현이 이 경로에 편승하기 어렵다. 우리가 정한 `token` 이벤트를 `custom`으로 직접 내보내는 쪽이 제공자와 무관하게 일정하다.

### 3. 이벤트 모델과 SSE 직렬화

`ChatEvent`는 `start | sources | token | done | error` 다섯 종류의 순수 데이터 클래스(Pydantic)이다. `chat.py`가 이를 `{"event": <종류>, "data": <JSON 문자열>}`로 바꿔 `EventSourceResponse`에 넘긴다.

- `start`는 그래프 실행 전에 서비스가 먼저 내보낸다(대화 식별자가 필요하므로). `done`/`error`는 서비스가 그래프 종료/예외에 따라 정확히 하나만 내보낸다. 이 규칙은 서비스의 단위 테스트로 고정한다.
- `ensure_ascii=False`로 직렬화해 한글이 이스케이프되지 않게 한다.
- 대안: WebSocket. 양방향이 필요 없고, SSE가 프록시와 재연결 의미론이 단순하다.

### 4. 오류 처리: 이벤트로 변환하고 내부 정보는 감춘다

- 요청 검증 실패(빈 질문, 길이, `conversation_id` 형식)는 스트림 시작 전에 FastAPI/Pydantic이 422로 거부한다. `question`은 앞뒤 공백을 제거한 뒤 1~4000자, `conversation_id`는 `^[A-Za-z0-9_-]{1,64}$`로 검증한다.
- 스트림이 시작된 뒤 예외는 `ChatService`가 잡아 `error` 이벤트(`code`, `message`)로 바꾸고 종료한다. `code`는 `llm_error`, `retrieval_error`, `internal_error` 세 가지이고 `message`는 고정된 한국어 문구다. 원본 예외 문자열, 스택, 파일 경로는 이벤트에 넣지 않고 서버 로그에만 남긴다.
- 로그에도 API 키는 남기지 않는다. `Settings`의 `llm_api_key`는 `SecretStr`로 선언해 `repr`/로그에서 가려진다.
- 대안: 예외를 그대로 전파해 연결을 끊기. 클라이언트가 원인을 알 수 없고 "정상 종료"와 구분이 어렵다.

### 5. 클라이언트 연결 종료: 취소를 그래프까지 전파

`EventSourceResponse`의 제너레이터가 `CancelledError`를 받으면 `ChatService`의 비동기 제너레이터가 닫히고, 그 안에서 실행 중인 `graph.astream(...)` 반복이 중단된다. 비동기 제너레이터를 `async for`로 소비하고 `finally`에서 닫아 취소가 새어 나가지 않게 한다. 실측으로 프록시를 거친 연결 종료도 서버에 취소로 전달됨을 확인했다.

- 취소된 요청이 체크포인터에 반쯤 쓴 상태를 남길 수 있다. 이번에는 이를 허용한다(메모리 체크포인터이고 같은 대화의 다음 질문에서 이전 불완전한 턴이 이력에 남을 수 있음). 이 한계는 리스크에 적는다.

### 6. LLM 경계와 제공자

```python
class LLM(Protocol):
    def astream(self, messages: list[ChatMessage]) -> AsyncIterator[str]: ...
```

- `FakeLLM`: 외부 호출 없이, 입력 메시지와 검색 문서 수를 근거로 정해진 규칙의 한국어 문장을 만들고 공백 단위로 토큰을 나눠 내보낸다. 같은 입력이면 항상 같은 토큰 열이다. 이력/문서가 어떻게 쓰였는지 테스트가 볼 수 있도록, 입력 맥락의 요약(이력 길이, 문서 id 목록)을 답변 문장에 포함하고 `fake`임을 알리는 표식을 넣는다.
- `OpenAILLM`: `langchain_openai.ChatOpenAI(model, api_key, base_url, streaming=True)`로 `astream`한다. `base_url`을 받아 OpenAI 호환 서버(자체 호스팅 등)도 쓸 수 있다.
- `build_llm(settings)`가 `LLM_PROVIDER`에 따라 선택한다. 알 수 없는 값은 `Settings` 검증 단계에서 거부한다(결정 7).
- `ChatMessage`는 우리가 정의한 `role`/`content`의 단순 모델이다. LangChain 메시지 타입으로의 변환은 `OpenAILLM` 내부에서만 한다. 이렇게 하면 `FakeLLM`과 그래프 테스트가 LangChain 메시지 클래스에 묶이지 않는다. 다만 그래프의 `messages` 상태는 `add_messages` 리듀서를 쓰기 위해 LangChain 메시지를 쓰고, `generate` 노드가 경계에서 변환한다.
- 대안: 제공자를 `langchain` 챗 모델 인터페이스(`BaseChatModel`)로 통일. 이후 제공자(Anthropic 등) 추가가 쉽지만, `FakeLLM`도 `BaseChatModel`을 구현해야 해 지금은 과하다. 필요해지면 `LLM` 프로토콜 뒤에서 교체한다.

### 7. 설정: `pydantic-settings`로 검증하고 기동 시점에 실패

`core/config.py`의 `Settings`는 `LLM_PROVIDER`(`Literal["fake","openai"]`, 기본 `fake`), `LLM_MODEL`, `LLM_API_KEY`(`SecretStr | None`), `LLM_BASE_URL`(선택)을 가진다. `model_validator`로 `openai`인데 키가 비어 있으면 `LLM_API_KEY가 필요합니다`라는 오류를 낸다.

- 앱 팩토리 `create_app()`이 `get_settings()`를 호출해 서비스를 만들기 때문에 잘못된 설정은 서버 기동 시점(import/lifespan)에 실패한다. 테스트에서는 `create_app(settings=...)`로 설정을 주입할 수 있게 인자를 추가한다. 기본 인자는 환경에서 읽는다.
- `.env`는 `apiserver/.env`와 저장소 루트 `.env`를 순서대로 읽고, 실제 환경변수가 우선한다(`pydantic-settings` 기본 동작). `apiserver/.gitignore`에 `.env`를 추가하고 `.env.example`을 제공한다.
- 주의: 계약 export 스크립트(`scripts/export_openapi.py`)와 드리프트 테스트도 `create_app()`을 호출하므로, 사용자 환경에 `LLM_PROVIDER=openai`와 키가 설정되어 있어도 계약 내용은 같아야 한다. 라우트와 스키마는 설정에 의존하지 않으므로 보장되지만, 그래도 계약 생성 경로는 `create_app(settings=Settings(llm_provider="fake"))`로 제공자를 고정해 외부 환경에 영향받지 않게 한다.
- 대안: `os.environ`을 직접 읽기. 검증과 타입, 비밀값 가림을 직접 구현해야 한다.

### 8. 계약: 스트리밍 엔드포인트를 `responses=`로 명시

`chat.py`의 라우트는 `operation_id="chat_stream"`, `response_class=EventSourceResponse`, 그리고 `responses={200: {"description": "SSE 스트림", "content": {"text/event-stream": {"schema": {"type": "string"}}}}}`를 지정한다. 요청 모델(`ChatRequest`)은 `question`, `conversation_id`를 가지므로 `requestBody` 스키마가 자동으로 기록된다. 이벤트 종류별 `data` 구조는 OpenAPI로 표현하기 어려워 계약에는 문서화하지 않고, `rag/schemas.py`의 Pydantic 모델과 `rag-chat` spec이 소스다. 이후 필요하면 이벤트 스키마를 `components.schemas`에 올리는 방안을 검토한다.

- 이 change가 계약을 확정하면 `rag-chat-ui`가 이를 기준으로 프론트 계약 테스트를 쓴다.

### 9. 검색: `Retriever` 프로토콜과 인메모리 구현

`Retriever.search(query, k) -> list[Document]`. `InMemoryRetriever`는 코드에 포함된 시드 문서(RAG 소개 3~5건)를 공백 단위 토큰 겹침 점수로 정렬한다. 점수가 0이면 결과에서 제외해 "관련 문서 없음" 시나리오가 성립한다. 한국어 형태소 분석은 하지 않는다.

- 이 구현은 임시이며 `rag-chat` spec이 요구하는 것은 경계와 동작(관련 시 문서 반환, 무관 시 빈 목록)뿐이다. 실제 벡터 검색은 같은 프로토콜을 구현하는 후속 change에서 교체한다.

### 10. 문서와 설정 파일

루트 `README.md`에 "RAG 백엔드" 절을 추가한다: 구성 그림, `LLM_PROVIDER` 기본값 `fake`, `openai` 사용 시 `.env` 설정 방법, 외부 전송 데이터(질문과 검색 문서가 외부 LLM으로 전송됨) 주의, `curl -N`으로 스트림을 확인하는 방법. `apiserver/.env.example`에는 키 값을 비워 둔다. 챗봇 화면 안내는 `rag-chat-ui`가 이어서 쓴다.

## Risks / Trade-offs

- **[LangChain/LangGraph의 버전 변동이 빠름]** → `uv.lock`으로 정확한 버전을 고정한다. 그래프와 `OpenAILLM` 두 파일에만 LangChain 의존을 가둬 변경 비용을 줄인다.
- **[취소된 요청이 체크포인터에 불완전한 턴을 남김]** → 현재 허용한다(메모리, 단일 프로세스). 영속 체크포인터를 도입하는 change에서 취소 시 롤백 정책을 정한다.
- **[인메모리 이력이 무한히 쌓임]** → 서버를 재시작하면 사라지는 개발용이다. 장시간 운영이나 다수 사용자는 범위 밖이며, 영속화 change에서 만료와 상한을 정한다. README에 한계를 명시한다.
- **[인메모리 검색이 한국어 조사를 처리하지 못함]** → 구현 중 `RAG가 뭐야?`가 `rag가`로 토큰화되어 문서를 찾지 못하는 것을 확인했다(`RAG 검색 증강 생성이 뭐야`는 3건 검색). `rag-chat` spec은 검색 품질을 요구하지 않고 이 구현은 임시이므로, 이번 change에서는 고치지 않고 README에 알려진 한계로 명시한다. 형태소 분석 또는 임베딩 기반 `Retriever` 교체는 후속 change에서 다룬다. 챗봇 화면(`rag-chat-ui`)의 예시 질문도 이 한계를 고려해 조사 없는 표현을 쓴다.
- **[`fake` 기본값 때문에 실제 LLM이 연결된 줄 오해]** → 답변 문장에 `fake`임을 알리는 표식을 넣고, 서버 기동 로그에 사용 중인 제공자를 한 줄로 출력한다(키는 출력하지 않는다).
- **[질문과 검색 문서가 외부 LLM으로 전송됨]** → 기본값이 `fake`라 의도적으로 `openai`를 선택해야만 전송된다. 문서화하고, 민감 데이터는 이번 범위의 시드 문서에 넣지 않는다.
- **[OpenAPI가 SSE 이벤트 구조를 표현하지 못함]** → 계약에는 스트림 존재와 요청 스키마만 기록하고, 이벤트 스키마는 `rag-chat` spec과 Pydantic 모델이 소스다. 이후 프론트의 SSE 파서 테스트가 이벤트 형식을 한 번 더 고정한다.
- **[계약 생성이 사용자 환경변수에 영향받음]** → 계약 경로는 `Settings(llm_provider="fake")`를 명시해 외부 환경과 격리한다(결정 7).
- **[의존성 설치 크기 증가와 설치 시간]** → 한 번의 `uv sync`로 해결되며 오프라인 환경은 사전 캐시가 필요하다. README 사전 요구사항에 네트워크 필요를 적는다.
- **[UI 없이 검증하므로 브라우저 관점의 문제(프록시 버퍼링 등)를 이 change에서 못 잡음]** → 프록시의 SSE 통과는 설계 전에 실측으로 확인했고, `rag-chat-ui`의 spec(`dev-environment`)과 통합 확인 task가 이를 다시 검증한다.

## Migration Plan

기존 엔드포인트를 바꾸지 않는 추가 변경이다. 단, `create_app()`의 시그니처가 `create_app(settings=None)`으로 확장되고 기본 호출은 그대로 동작한다. 롤백은 새 파일과 의존성, 라우터 등록 제거, 계약 재생성으로 충분하다.
