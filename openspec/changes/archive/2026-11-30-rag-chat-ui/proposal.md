# Proposal

## Why

`rag-chat-backend`로 스트리밍 채팅 API(`POST /api/v1/chat/stream`)와 확정된 계약이 생긴다. 이제 사용자가 이 API를 쓸 수 있는 챗봇 화면이 필요하다. 동시에 `testui`에는 `npm create vue`가 만든 스캐폴드 데모(로고, `HelloWorld`, `TheWelcome`, `/about`, 미사용 `counter` 스토어, 2열 grid CSS)가 남아 있다. 이 레이아웃은 챗 화면과 맞지 않으므로, 챗봇을 얹기 전에 정리해 깨끗한 앱 골격 위에 구현한다.

## What Changes

- **스캐폴드 데모를 정리한다.** 사용되지 않는 데모 컴포넌트, 아이콘, 로고, `AboutView`, `counter` 스토어, `HelloWorld` 테스트를 삭제하고, `App.vue`, `HomeView.vue`, `router/index.js`, `main.css`, `index.html`을 단순한 앱 골격으로 바꾼다.
- `testui`에 챗봇 화면(`/chat`)을 추가한다. 질문을 보내면 토큰이 도착하는 대로 말풍선에 이어 붙이고, 참고 문서를 보여 주며, 오류, 재시도, 중단을 처리한다.
- `testui`의 api 계층에 SSE 스트림 소비 함수(`requestStream`, `parseSseStream`, `streamChat`)를 추가한다. 브라우저 `EventSource`는 POST 본문을 보낼 수 없어 `fetch` + `ReadableStream`으로 직접 파싱한다.
- 대화 상태와 스트림 소비 로직은 `useChat` 컴포저블로 분리하고, 표현은 `ChatInput`, `ChatMessage`, `ChatSources` 컴포넌트로 나눈다.
- 프론트 계약 테스트에 스트리밍 호출(`POST /api/v1/chat/stream`)을 추가한다.
- 루트 `README.md`에 챗봇 화면 사용법과 UI 구성을 문서화한다.

### 범위 밖 (Out of Scope)

- `apiserver` 변경 일체 (API, 계약 파일, 설정은 `rag-chat-backend`에서 확정된 상태를 그대로 쓴다)
- 마크다운/HTML 렌더링, 코드 하이라이트 (`v-html`은 쓰지 않는다)
- 대화 목록, 대화 저장/복원, 화면 간 대화 유지 (대화는 `/chat` 화면 안에서만 유지된다)
- 인증, 사용자 설정 화면
- `pinia` 의존성 제거(스토어가 없어지지만 의존성과 앱 등록은 그대로 둔다), `vite-plugin-vue-devtools` 제거, 스타일 시스템 개편
- Docker, CI 구성

## Capabilities

### New Capabilities

- `chat-ui`: 챗봇 화면에서 질문을 보내고 스트리밍 답변과 참고 문서를 보여 주며 오류, 재시도, 중단을 처리하는 동작.

### Modified Capabilities

- `api-contract`: 요구사항 "프론트엔드 API 호출의 계약 준수"가 일반 JSON 요청뿐 아니라 스트리밍(SSE) 요청에도 적용된다고 명시하고 스트리밍 호출 시나리오를 추가한다.
- `dev-environment`: 요구사항 "프론트엔드 서버 통신 계층"이 스트림으로 읽는 요청에도 적용된다고 명시하고 챗봇 화면 시나리오를 추가한다. 새 요구사항 "스트리밍 응답의 프록시 통과"를 추가한다.

## Impact

- **testui**: 삭제 - `components/HelloWorld.vue`, `TheWelcome.vue`, `WelcomeItem.vue`, `components/icons/`(5개), `components/__tests__/HelloWorld.spec.js`, `views/AboutView.vue`, `stores/counter.js`, `assets/logo.svg`. 수정 - `App.vue`, `views/HomeView.vue`, `router/index.js`, `assets/main.css`, `index.html`. 신규 - `api/sse.js`, `api/chat.js`, `composables/useChat.js`, `components/chat/`(3개), `views/ChatView.vue`와 각 테스트. `api/client.js`에 `requestStream` 추가.
- **테스트 수 변화**: 삭제되는 `HelloWorld.spec.js`(1개) 때문에 기존 테스트 수가 줄어든다. 의도된 변화다.
- **루트**: `README.md` 갱신.
- **의존성**: 추가/변경 없음.
- **동작 변화 (비파괴 아님)**: `/about` 경로가 사라진다. 이 경로는 스캐폴드 기본 페이지였고 다른 코드가 참조하지 않는다.
- **선행 조건**: `rag-chat-backend`가 archive되어 `contracts/openapi.json`에 `POST /api/v1/chat/stream`이 있어야 한다. 그렇지 않으면 프론트 계약 테스트가 실패한다.
