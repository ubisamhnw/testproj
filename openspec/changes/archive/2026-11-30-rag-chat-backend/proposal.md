# Proposal

## Why

이 프로젝트는 RAG(검색 증강 생성) 서비스로 발전한다. 지금 `apiserver`에는 health 엔드포인트뿐이고 LLM 연결과 질의응답 흐름이 없다. 문서 수집, 벡터 검색, 인증 같은 기능을 얹으려면 먼저 "질문이 들어오면 검색하고, LLM이 답을 만들고, 스트리밍으로 돌려주는" 백엔드 수직 경로가 있어야 한다. 이 change는 그 경로를 UI 없이 `curl`로 끝까지 검증할 수 있게 만들고, 계약 파일(`contracts/openapi.json`)까지 확정한다. 챗봇 화면은 확정된 계약을 기준으로 후속 change(`rag-chat-ui`)에서 만든다. 검색 백엔드와 LLM 제공자는 나중에 바꿔 끼울 수 있게 경계를 둔다.

## What Changes

- `apiserver`에 LangGraph 기반 RAG 그래프를 추가한다. 노드는 `retrieve`(검색) -> `generate`(생성) 두 개로 시작한다.
- 검색은 `Retriever` 경계(인터페이스)로 분리하고, 이번에는 외부 의존성이 없는 인메모리 구현(시드 문서 몇 건 + 단순 키워드 매칭)만 제공한다. 벡터 DB와 임베딩은 이후 change에서 같은 경계 뒤에 붙인다.
- LLM 호출은 `LLM` 경계로 분리한다. 설정에 따라 OpenAI 호환 API를 호출하는 구현과, 키 없이도 동작하는 결정적 가짜 구현(`fake`)을 고를 수 있다. 기본값은 `fake`라서 API 키 없이 개발과 테스트가 가능하다.
- `POST /api/v1/chat/stream`을 추가한다. 요청은 질문과 대화 식별자이고, 응답은 SSE(Server-Sent Events)로 토큰, 참고 문서, 종료/오류 이벤트를 순서대로 흘려보낸다.
- 같은 `conversation_id`의 대화 이력을 그래프 체크포인터로 유지한다(프로세스 메모리, 재시작하면 사라짐).
- 설정을 환경변수로 받는다(LLM 제공자, 모델, API 키, base URL). 비밀값은 저장소에 두지 않고 `.env.example`만 제공한다.
- 새 엔드포인트를 `contracts/openapi.json`에 반영하고, 스트리밍 엔드포인트의 계약 기록 규칙(`text/event-stream` 명시)을 `api-contract`에 추가한다.
- 루트 `README.md`에 백엔드 구성, 환경변수 설정, `curl`로 확인하는 방법을 문서화한다.

### 범위 밖 (Out of Scope)

- **챗봇 화면과 `testui` 변경 전부** (후속 change `rag-chat-ui`에서 다룬다. 이 change에서 `testui`는 한 줄도 바뀌지 않는다)
- 문서 업로드/수집/청킹, 임베딩 생성, 벡터 DB 연동 (검색 경계만 만들고 인메모리 구현으로 대체)
- 인증/인가, 사용자별 대화 분리, 대화 이력의 영속 저장(DB)
- 도구 호출, 멀티 에이전트, 재질문/쿼리 재작성 같은 고급 그래프 흐름
- LLM 호출의 비용/속도 최적화, 캐싱, 레이트 리밋
- Docker, CI 구성

## Capabilities

### New Capabilities

- `rag-chat`: 질문을 받아 검색과 LLM 생성을 거쳐 답변과 참고 문서를 스트리밍으로 돌려주는 채팅 API와, 같은 대화 안에서 이력을 유지하는 동작.
- `llm-config`: LLM 제공자와 모델, 자격 증명을 환경변수로 설정하는 방식과, 키 없이 동작하는 기본 동작.

### Modified Capabilities

- `api-contract`: 스트리밍(`text/event-stream`) 엔드포인트가 계약에 요청 스키마와 응답 미디어 타입을 기록하고 `operationId`를 명시해야 한다는 요구사항을 추가한다(기존 요구사항은 바뀌지 않으므로 ADDED만 사용한다).

## Impact

- **apiserver**: `pyproject.toml` 의존성 추가(`langgraph`, `langchain-core`, `langchain-openai`, `pydantic-settings`, `sse-starlette`), `src/apiserver/` 아래 `rag/`(그래프, 검색, LLM), `core/config.py`(설정), `api/v1/chat.py`(스트리밍 엔드포인트) 신규, `api/v1/router.py`와 `main.py` 수정, `tests/` 신규, `.env.example` 신규, `.gitignore`에 `.env` 추가.
- **루트**: `contracts/openapi.json` 갱신, `README.md` 갱신.
- **testui**: 변경 없음.
- **API 변경**: 새 엔드포인트 `POST /api/v1/chat/stream` 추가. 기존 엔드포인트는 변하지 않는다(비파괴).
- **외부 시스템**: 기본 설정(`fake`)에서는 외부 호출이 없다. `openai` 제공자를 선택하면 해당 API로 아웃바운드 호출이 발생하고, 질문 텍스트와 검색된 문서가 외부 LLM 서비스로 전송된다.
- **의존성 크기**: LangChain 계열이 추가되어 설치 크기가 커진다. Python 3.12에서 `langgraph 1.2.24`, `langchain-core 1.8.5`가 해석되는 것을 확인했다.
- **후속**: `rag-chat-ui`는 이 change의 archive 이후 시작한다. 이 change가 확정한 `contracts/openapi.json`과 SSE 이벤트 규약(`rag-chat` spec)이 그 입력이다.
