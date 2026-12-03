# Tasks

## 1. apiserver: 의존성과 설정

- [x] 1.1 `apiserver`에서 `uv add langgraph langchain-core langchain-openai pydantic-settings sse-starlette`를 실행한다. 검증: `uv.lock`이 갱신되고 `uv run python -c "import langgraph, langchain_core, langchain_openai, pydantic_settings, sse_starlette"`가 오류 없이 끝나며 Python은 3.12를 유지한다(`uv run python --version`).
- [x] 1.2 `apiserver/tests/test_config.py`를 먼저 작성한다: (a) 환경변수가 없으면 `llm_provider == "fake"`, (b) `LLM_PROVIDER=unknown`이면 `ValidationError`이고 메시지에 `LLM_PROVIDER`가 있다, (c) `openai`인데 키가 비면 오류 메시지에 `LLM_API_KEY`가 있다, (d) 환경변수가 `.env`보다 우선한다(임시 `.env` 파일 사용), (e) `repr(settings)`와 `str(settings)`에 키 문자열이 나타나지 않는다. 검증: 구현 전에는 `uv run pytest tests/test_config.py`가 실패한다.
- [x] 1.3 `apiserver/src/apiserver/core/__init__.py`와 `core/config.py`를 구현한다: `Settings`(`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY: SecretStr | None`, `LLM_BASE_URL`; `apiserver/.env`와 루트 `.env`를 읽음; `openai`+빈 키 검증), `get_settings()`. 검증: `uv run pytest tests/test_config.py`가 통과한다.
- [x] 1.4 `apiserver/.env.example`을 만들고(`LLM_PROVIDER=fake`, `LLM_MODEL`, 빈 `LLM_API_KEY=`, 빈 `LLM_BASE_URL=`, 각 항목 설명 주석) `apiserver/.gitignore`에 `.env`를 추가한다. 검증: 파일이 존재하고 `LLM_API_KEY=` 값이 비어 있으며 `.gitignore`에 `.env` 줄이 있다. `test_config.py`에 `.env.example`의 `LLM_API_KEY` 값이 비어 있음을 확인하는 항목을 추가하고 통과한다.

## 2. apiserver: 검색과 LLM 경계

- [x] 2.1 `apiserver/tests/test_retriever.py`를 먼저 작성한다: (a) 시드 문서와 겹치는 단어가 있는 질문은 1건 이상 반환하고 각 문서가 `id`, `title`, `content`를 가진다, (b) 겹치는 단어가 전혀 없는 질문은 빈 목록을 반환한다, (c) `k`로 반환 건수가 제한된다, (d) 같은 질문은 항상 같은 순서로 반환한다. 검증: 구현 전에는 실패한다.
- [x] 2.2 `apiserver/src/apiserver/rag/__init__.py`, `rag/schemas.py`(`Document`, `SourceItem`, `ChatMessage`, `ChatEvent` 5종), `rag/retriever.py`(`Retriever` 프로토콜, `InMemoryRetriever`, 한국어 시드 문서 3~5건)를 구현한다. 검증: `uv run pytest tests/test_retriever.py`가 통과한다.
- [x] 2.3 `apiserver/tests/test_llm.py`를 먼저 작성한다: (a) `FakeLLM`이 같은 입력에 항상 같은 토큰 열을 내보낸다, (b) 토큰을 이어 붙이면 비어 있지 않은 문장이고 `fake` 표식을 포함한다, (c) 입력 메시지 수가 달라지면 출력이 달라진다(이력 반영 확인용), (d) `build_llm(Settings(llm_provider="fake"))`는 `FakeLLM`, `openai`는 `OpenAILLM` 인스턴스를 반환한다(네트워크 호출 없이 생성만), (e) 테스트 전체에서 소켓 연결이 일어나지 않는다. 검증: 구현 전에는 실패한다.
- [x] 2.4 `apiserver/src/apiserver/rag/llm.py`를 구현한다: `LLM` 프로토콜, `FakeLLM`(공백 단위 토큰, 결정적), `OpenAILLM`(`ChatOpenAI`, `base_url` 지원, `ChatMessage`와 LangChain 메시지 변환은 이 클래스 내부에서만), `build_llm(settings)`. 검증: `uv run pytest tests/test_llm.py`가 통과한다.

## 3. apiserver: LangGraph 그래프와 서비스

- [x] 3.1 `apiserver/tests/test_graph.py`를 먼저 작성한다(`FakeLLM`, `InMemoryRetriever` 사용, 네트워크 없음): (a) 그래프를 `astream(stream_mode="custom")`로 실행하면 `sources` 이벤트가 `token` 이벤트보다 먼저 나온다, (b) 같은 `thread_id`로 두 번째 질문을 하면 LLM 입력 메시지에 첫 질문과 첫 답변이 포함된다(LLM을 기록하는 래퍼로 검증), (c) 다른 `thread_id`의 이력은 섞이지 않는다, (d) 관련 문서가 없으면 `sources`의 문서 목록이 비어 있고 오류 없이 끝난다. 검증: 구현 전에는 실패한다.
- [x] 3.2 `apiserver/src/apiserver/rag/graph.py`를 구현한다: `RagState`, `retrieve`/`generate` 노드(`get_stream_writer()`로 `sources`, `token` 이벤트 방출), `build_graph(retriever, llm, checkpointer)`(`InMemorySaver`). 검증: `uv run pytest tests/test_graph.py`가 통과한다.
- [x] 3.3 `apiserver/tests/test_chat_service.py`를 먼저 작성한다: (a) 이벤트 순서가 `start, sources, token+, done`이다, (b) `conversation_id`가 없으면 `start`가 새 식별자를 내보내고 주어지면 그대로 쓴다, (c) LLM이 예외를 던지면 `error` 이벤트(`code == "llm_error"`)로 끝나고 `done`은 없다, (d) 검색이 예외를 던지면 `code == "retrieval_error"`이다, (e) `error`의 `message`에 원본 예외 문자열(예: 테스트용 비밀 문자열)과 파일 경로가 포함되지 않는다, (f) 소비자가 중간에 제너레이터를 닫으면(`aclose`) 이후 LLM 호출이 더 일어나지 않는다. 검증: 구현 전에는 실패한다.
- [x] 3.4 `apiserver/src/apiserver/rag/service.py`를 구현한다: `ChatService.stream(question, conversation_id) -> AsyncIterator[ChatEvent]`(`start` 후 그래프 실행, 예외를 `error` 이벤트로 변환하고 서버 로그에만 원문 기록, `finally`에서 제너레이터 정리). 검증: `uv run pytest tests/test_chat_service.py`가 통과한다.

## 4. apiserver: 채팅 API와 계약

- [x] 4.1 `apiserver/tests/test_chat_api.py`를 먼저 작성한다(`TestClient`, `create_app(settings=Settings(llm_provider="fake"))`): (a) 정상 질문은 200과 `text/event-stream`이고 이벤트 순서가 `start, sources, token+, done`이며 모든 `data`가 JSON 객체로 파싱된다, (b) `conversation_id` 없이 보내면 `start.data.conversation_id`가 있다, (c) 같은 `conversation_id`로 두 번 보내면 두 번째 응답이 첫 대화를 반영한다, (d) 빈/공백 질문, 4001자 질문, `conversation_id="../x"`는 422이고 `text/event-stream`이 아니다, (e) 의존성 오버라이드로 LLM 실패를 주입하면 스트림이 `error`로 끝나고 이후 요청은 정상 응답한다, (f) `operationId`가 `chat_stream`이다. 검증: 구현 전에는 실패한다.
- [x] 4.2 `apiserver/src/apiserver/api/v1/chat.py`(`ChatRequest` 검증 모델, `POST /chat/stream`, `operation_id="chat_stream"`, `response_class=EventSourceResponse`, `responses`에 `text/event-stream` 기록, `ChatEvent`를 SSE로 직렬화(`ensure_ascii=False`), `Depends`로 `ChatService` 주입)를 구현하고 `api/v1/router.py`에 등록한다. `main.py`의 `create_app(settings=None)`이 설정으로 `ChatService`를 만들어 `app.state`에 두고 기동 로그에 제공자 이름을 한 줄 남기게 한다(키는 출력하지 않음). 검증: `uv run pytest tests/test_chat_api.py`가 통과하고 기존 `test_health.py`가 계속 통과한다.
- [x] 4.3 계약 생성 경로를 환경과 격리한다: `scripts/export_openapi.py`와 `tests/test_contract.py`가 `create_app(settings=Settings(llm_provider="fake"))`를 사용하게 하고, 환경변수 `LLM_PROVIDER=openai`와 임의 키가 설정된 상태에서도 드리프트 테스트가 같은 결과를 내는지 테스트로 확인한다. 검증: `LLM_PROVIDER=openai LLM_API_KEY=dummy uv run pytest tests/test_contract.py`가 통과한다.
- [x] 4.4 `cd apiserver && uv run python scripts/export_openapi.py`로 `contracts/openapi.json`을 갱신하고 diff를 검토한다. 검증: 계약에 `POST /api/v1/chat/stream`이 있고 `requestBody`에 `question`과 `conversation_id`가 있으며 `200` 응답에 `text/event-stream`이 있고 `operationId`가 `chat_stream`이다. `uv run pytest` 전체가 통과하고 계약 파일에 `\r`이 없으며 API 키 문자열이 포함되지 않는다.
- [x] 4.5 `testui`가 이 change로 인해 깨지지 않는지 확인한다: `testui`에서 `npm run test:unit -- --run`과 `npm run lint`를 실행한다. 검증: 이 change 시작 전과 같은 결과(테스트 12개 통과, lint 오류 0)이고 `testui/` 아래 파일이 하나도 수정되지 않았다(변경 전후 `find testui/src -newer <proposal.md>`가 비어 있음).

## 5. 문서와 통합 확인

- [x] 5.1 루트 `README.md`에 "RAG 백엔드" 절을 추가한다: 구성(`POST /api/v1/chat/stream` -> LangGraph `retrieve -> generate`), 기본 제공자 `fake`로 키 없이 시작하는 방법, `openai` 사용 시 `apiserver/.env` 설정(`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`), 질문과 검색 문서가 외부 LLM으로 전송된다는 주의, 인메모리 이력과 검색의 한계, `curl -N`으로 확인하는 명령. 검증: README에 적은 `fake` 기본 실행과 `curl -N` 명령을 문서 그대로 따라 하면 성공한다.
- [x] 5.2 통합 확인: `uv run apiserver`로 서버를 띄우고 `curl -N -X POST http://localhost:8000/api/v1/chat/stream -H "Content-Type: application/json" -d '{"question":"RAG가 뭐야?"}'`로 이벤트 순서(`start, sources, token+, done`)와 한글 출력을 확인한다. 같은 `conversation_id`로 두 번째 요청을 보내 이력이 반영되는지, 잘못된 입력(빈 질문)이 422인지, 연결을 중간에 끊어도 이후 요청에 서버가 정상 응답하는지 확인한다. 검증: 각 확인 결과를 직접 보았고 `uv run pytest`가 모두 통과하며 `contracts/openapi.json`이 코드와 일치한다. 확인 후 서버를 종료한다.

## Workflow follow-up

- 구현 후 `openspec validate rag-chat-backend --strict`로 artifact 정합성을 확인한다.
- 리뷰가 끝나면 이 change를 archive해 `rag-chat`, `llm-config`를 `openspec/specs/`에 추가하고 `api-contract` 추가분을 병합한다. 이후 `rag-chat-ui`를 시작한다(이 change가 확정한 `contracts/openapi.json`이 입력이다).
- 후속 change 후보: 문서 수집과 임베딩, 벡터 DB 검색(`Retriever` 교체), 대화 이력 영속화, 인증.
