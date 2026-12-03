# Design

## Context

동기와 범위는 `proposal.md`를, 요구사항은 `specs/chat-ui`와 수정되는 `specs/api-contract`, `specs/dev-environment`를 참고한다. 이 change는 `rag-chat-backend`가 archive된 뒤 시작한다.

현재 상태 (확인한 사실):

- `testui/src` 구성과 스캐폴드 데모 참조 관계:

  ```
  App.vue ---- HelloWorld.vue (+ HelloWorld.spec.js), assets/logo.svg, 내비게이션(Home/About)
  HomeView.vue ---- TheWelcome.vue ---- WelcomeItem.vue, components/icons/ 5개
  router/index.js ---- AboutView.vue
  stores/counter.js             (어디에서도 import되지 않음)
  assets/main.css               (#app을 2열 grid, body를 flex 가운데 정렬)
  assets/base.css               (색상 변수, ApiStatus가 사용)
  index.html                    (title "Vite App", lang="")
  ```

- `TheWelcome.vue`에는 Vue DevTools용 `fetch('/__open-in-editor?file=README.md')`가 있어, `.vue`에서 `fetch(`을 금지하는 검증에 예외가 필요했다. 이 파일을 삭제하면 예외가 사라진다.
- `src/api/client.js`의 `request(path)`는 `/api`를 붙여 `fetch`하고 JSON을 반환한다(스트림 처리 없음). `src/api/health.js`가 이를 쓴다.
- `src/api/__tests__/contract.spec.js`는 `getHealth()` 하나만 계약과 대조한다. 계약 파일은 `path.resolve(dirname(fileURLToPath(import.meta.url)), ...)`로 읽는다(`new URL(..., import.meta.url)`은 vitest에서 실패함).
- 현재 테스트는 12개이며 `HelloWorld.spec.js`(1개)는 삭제 대상이다.
- `main.js`는 `pinia`와 `router`를 등록한다. `vite.config.js`에는 `/api` 프록시가 이미 있다.
- 개발 호스트는 Windows이고 셸은 Git Bash 또는 PowerShell이다.

`rag-chat-backend`에서 확정된 입력 (이 change가 소비한다):

- `POST /api/v1/chat/stream`, 요청 `{question, conversation_id?}`, 응답 `text/event-stream`. 이벤트는 `start`, `sources`, `token`, `done`, `error`이고 `data`는 JSON 객체다(`rag-chat` spec).
- `contracts/openapi.json`에 이 엔드포인트가 기록되어 있다.

설계 전에 실측한 사실 (임시 환경에서 확인하고 정리함):

- Vite 프록시는 SSE를 버퍼링하지 않는다. 서버가 0.5초 간격으로 보낸 이벤트가 프록시를 거쳐도 같은 간격(약 0.5초)으로 도착했다.
- `ReadableStream`과 `TextDecoderStream`은 Node와 브라우저에서 사용 가능하다.

## Goals / Non-Goals

**Goals:**

- 스캐폴드 데모를 걷어내 챗 화면에 맞는 단순한 앱 골격을 만든다.
- 스트리밍 API를 소비하는 챗봇 화면을 만들고, 모든 HTTP 호출을 `src/api/` 안에 가둔다.
- 새 런타임 의존성을 추가하지 않는다.

**Non-Goals:**

- 백엔드, 계약 파일, 설정은 바꾸지 않는다.
- 디자인 시스템 개편이나 마크다운 렌더링은 하지 않는다.

## Decisions

### 1. 스캐폴드 정리 범위

| 구분 | 대상 |
|---|---|
| 삭제 | `components/HelloWorld.vue`, `TheWelcome.vue`, `WelcomeItem.vue`, `components/icons/`(5개), `components/__tests__/HelloWorld.spec.js`, `views/AboutView.vue`, `stores/counter.js`, `assets/logo.svg` |
| 수정 | `App.vue`, `views/HomeView.vue`, `router/index.js`, `assets/main.css`, `index.html` |
| 유지 | `assets/base.css`(`ApiStatus`가 색상 변수를 씀), `ApiStatus.vue`와 그 테스트, `vite-plugin-vue-devtools`, `public/favicon.ico`, `pinia` 의존성과 `main.js`의 등록 |

- `App.vue`: 로고와 `HelloWorld`가 들어 있던 헤더를 없애고, `홈`/`챗봇` `RouterLink`를 가진 간단한 내비게이션 한 줄과 `RouterView`만 남긴다.
- `HomeView.vue`: `ApiStatus`만 렌더링한다(기존 `dev-environment` spec의 "홈 화면의 백엔드 상태 표시"를 그대로 만족).
- `router/index.js`: `/about`과 `AboutView` 지연 로딩 주석을 제거하고 `/chat`을 추가한다. `ChatView`는 지연 로딩한다.
- `main.css`: `#app`의 2열 `grid`와 `body`의 `display: flex; place-items: center`를 제거하고, 단일 컬럼(`max-width` 중앙 정렬, 위쪽 정렬)으로 바꾼다. 링크 색상 스타일은 유지한다. `base.css`는 건드리지 않는다.
- `index.html`: `<title>`을 의미 있는 값으로, `lang="ko"`로 바꾼다.
- `pinia`는 스토어가 하나도 없어지지만 의존성과 `app.use(createPinia())`를 그대로 둔다. 제거는 정리 범위를 넘고, 이후 화면 간 상태가 필요해지면 다시 쓸 수 있다.
- 이 정리는 동작 요구사항을 바꾸지 않으므로 별도 spec을 만들지 않는다. 단, `/about` 삭제는 기존 spec이 `/about`을 요구하지 않음을 확인했다(`openspec/specs`에 `/about`, `HelloWorld`, `TheWelcome` 언급 없음).
- 대안: 데모를 그대로 두고 챗 화면만 추가. 변경은 작지만 2열 grid CSS가 챗 화면 레이아웃을 방해하고, 사용되지 않는 코드와 `fetch` 예외 규칙이 남는다.
- 대안: `testui`를 새로 생성. 설정(eslint, vitest, vite 설정)을 다시 맞춰야 하고 기존 작업을 잃는다. 선택적 삭제가 더 안전하다.

### 2. 프론트 api 계층: `fetch` + `ReadableStream`으로 SSE를 직접 파싱

```
testui/src/api/
+-- client.js         # request(JSON) 기존 + requestStream(path, options) 추가
+-- sse.js            # parseSseStream(response.body) -> async generator { event, data }
+-- chat.js           # streamChat({ question, conversationId, signal }) -> async generator of events
+-- __tests__/sse.spec.js  chat.spec.js  contract.spec.js(수정)
```

- 브라우저 `EventSource`는 GET만 지원해 본문을 보낼 수 없다. 그래서 `POST` + `fetch`로 받고 `response.body.getReader()`와 `TextDecoder`로 `event:`/`data:` 블록(빈 줄로 구분)을 파싱한다. 청크 경계가 이벤트 중간에 걸려도(멀티바이트 한글 포함) 버퍼에 이어 붙여 처리한다.
- `requestStream`은 `client.js`의 `BASE_URL`을 재사용한다. `Accept: text/event-stream`을 보내고, `response.ok`가 아니면 `Error`를 던지며, 성공 시 `Response`를 돌려준다. `fetch` 호출은 여전히 `src/api/` 안에만 존재한다.
- 중단은 `AbortController`의 `signal`로 한다. 컴포넌트는 `signal`만 만들어 넘기고 `fetch`를 모른다. 중단으로 인한 `AbortError`는 오류로 취급하지 않고 정상 중단으로 처리한다.
- 대안: `@microsoft/fetch-event-source` 의존성. 파싱을 대신해 주지만 프로젝트 원칙(새 의존성 최소화)과 파서가 작아 직접 구현이 가능하다는 점에서 채택하지 않았다.

### 3. 챗봇 UI 구성: 상태는 컴포저블, 표현은 컴포넌트

```
testui/src/
+-- views/ChatView.vue
+-- components/chat/
|   +-- ChatMessage.vue      # 말풍선 (사용자/어시스턴트, 오류, 생성 중)
|   +-- ChatSources.vue      # 참고 문서 목록
|   +-- ChatInput.vue        # 입력창, Enter/Shift+Enter, 전송/중단 버튼
+-- composables/useChat.js   # 대화 상태와 스트림 소비 로직
```

- `useChat()`는 `messages`(역할, 텍스트, 상태: `streaming|done|error|aborted`, `sources`), `conversationId`, `isStreaming`, `send(question)`, `stop()`, `retry(messageId)`, `reset()`을 노출한다. `streamChat()`의 이벤트를 `messages`에 반영한다. 화면 이탈 시 `onBeforeUnmount`에서 `stop()`을 호출한다.
- 상태를 pinia가 아닌 컴포저블 로컬 상태로 둔다. 대화가 한 화면에 묶여 있고 전역 공유 요구가 없기 때문이다. 화면 간 대화 유지가 필요해지면 pinia 스토어로 승격한다. 라우트 이동 시 대화가 사라지는 것은 spec이 요구하는 동작과 일치한다(spec은 화면 이탈 시 스트림 정리만 요구하고 대화 보존은 요구하지 않는다).
- 텍스트는 `v-text`/`{{ }}`로만 렌더링한다. 마크다운과 HTML 렌더링은 범위 밖이고, 모델 출력이 HTML로 해석되어 XSS가 되는 일을 구조적으로 막는다. `v-html`은 쓰지 않는다.
- 테스트: `chat.spec.js`는 `fetch`를 가짜 `ReadableStream`으로 대체해 이벤트 파싱을, `useChat.spec.js`는 `streamChat`을 `vi.mock`해 상태 전이를, 컴포넌트 테스트는 `useChat` 없이 props로 렌더링을 검증한다.

### 4. 계약 테스트: 스트리밍 호출 추가

`contract.spec.js`에 `streamChat`이 `requestStream`으로 만든 경로와 메서드(`POST /api/v1/chat/stream`)가 계약 `paths`에 존재하는지 검증하는 항목을 추가한다. `requestStream`을 `vi.mock`하고 호출 경로와 옵션의 `method`를 수집하는 기존 방식을 따른다. 계약 파일은 `rag-chat-backend`가 이미 확정해 두었으므로 이 change는 계약을 건드리지 않는다.

### 5. 문서

루트 `README.md`에 "챗봇 화면" 절을 추가한다: `/chat` 사용법(전송, 중단, 새 대화, 다시 시도), UI 구성, 대화가 화면 이동 시 사라지는 한계. 백엔드 환경변수 안내는 `rag-chat-backend`가 쓴 절을 참조한다. 구조도에서 데모 관련 설명이 있다면 정리한다.

## Risks / Trade-offs

- **[`/about` 삭제로 기존 링크가 깨짐]** → 스캐폴드 기본 페이지이고 어떤 코드/문서도 참조하지 않는다. 구현 시 `grep`으로 재확인한다.
- **[`main.css` 단순화로 `ApiStatus` 외관이 달라짐]** → `base.css`의 색상 변수는 그대로라 기능에는 영향이 없다. 화면 확인 task에서 눈으로 확인한다.
- **[직접 구현한 SSE 파서의 경계 오류(청크 경계, 멀티바이트)]** → 이벤트가 청크 중간에서 잘리는 경우와 한글 바이트가 쪼개지는 경우를 테스트에 포함한다.
- **[백엔드 이벤트 형식이 바뀌면 파서와 `useChat`이 어긋남]** → 이벤트 형식은 `rag-chat` spec이 소스이고, 파서/`useChat` 테스트가 그 형식을 고정한다. 형식이 바뀌는 change는 두 spec과 테스트를 함께 수정해야 한다.
- **[챗 화면 컴포넌트가 늘어 `fetch` 직접 호출이 새어 들어갈 위험]** → 구현 중 `grep`으로 `fetch(`/`EventSource`를 `views`, `components`, `composables`에서 검사하는 task를 둔다. 이제 데모 예외가 없으므로 결과가 0건이어야 한다.
- **[`rag-chat-backend`가 archive되기 전에 시작하면 계약 테스트 실패]** → 선행 조건으로 proposal에 명시했다. apply 시작 시 `contracts/openapi.json`에 `/api/v1/chat/stream`이 있는지 확인하는 것을 첫 task에 포함한다.

## Migration Plan

`/about` 경로가 사라지는 것 외에 기존 동작을 바꾸지 않는다. 롤백은 삭제한 데모 파일 복구(이 저장소에는 git이 없으므로 구현 전에 `testui/src`를 백업 복사해 둔다)와 새 파일 제거로 충분하다.
