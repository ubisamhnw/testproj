# Tasks

## 1. 선행 조건 확인과 스캐폴드 정리

- [x] 1.1 선행 조건을 확인하고 롤백용 백업을 만든다: `contracts/openapi.json`에 `POST /api/v1/chat/stream`이 있고(`operationId`가 `chat_stream`) `openspec/specs/rag-chat/spec.md`가 존재하는지 확인하고, 이 저장소에는 git이 없으므로 `testui/src`를 `testui_src_backup/`(저장소 루트 아래 임시 폴더, 5.3에서 삭제)로 복사한다. 검증: 계약에 해당 경로가 있고 `rag-chat-backend`가 `openspec/changes/archive/`에 있으며, 백업 폴더의 파일 수가 `testui/src`와 같다. 선행 조건이 없으면 여기서 중단하고 알린다.
- [x] 1.2 스캐폴드 삭제 전에 현재 기준선을 기록한다: `npm run test:unit -- --run`(12개 통과), `npm run lint`, `npm run build`를 실행해 결과를 확인하고, `grep -rn "HelloWorld\|TheWelcome\|WelcomeItem\|AboutView\|useCounterStore\|logo.svg\|/about" testui/src testui/index.html`로 삭제 대상의 참조 위치를 목록으로 남긴다. 검증: 세 명령이 통과하고 참조가 `App.vue`, `HomeView.vue`, `router/index.js`, 삭제 대상 파일 자신, `HelloWorld.spec.js` 외에는 없다.
- [x] 1.3 스캐폴드 정리를 수행한다: 삭제 - `components/HelloWorld.vue`, `TheWelcome.vue`, `WelcomeItem.vue`, `components/icons/`(5개), `components/__tests__/HelloWorld.spec.js`, `views/AboutView.vue`, `stores/counter.js`, `assets/logo.svg`. 수정 - `App.vue`(로고/`HelloWorld` 헤더 제거, `홈`/`챗봇` `RouterLink`와 `RouterView`만), `views/HomeView.vue`(`ApiStatus`만), `router/index.js`(`/about` 제거, `/chat`은 지연 로딩으로 이 task에서는 등록하지 않고 6.5에서 추가), `assets/main.css`(2열 grid와 body flex 가운데 정렬 제거, 단일 컬럼), `index.html`(`<title>`과 `lang="ko"`). `base.css`, `ApiStatus`, `main.js`의 `pinia` 등록, 의존성은 유지한다. 검증: `npm run test:unit -- --run`이 통과하고(`HelloWorld.spec.js` 1개가 빠진 11개), `npm run lint`와 `npm run build`가 오류 없이 끝나며, `grep -rn "HelloWorld\|TheWelcome\|WelcomeItem\|AboutView\|useCounterStore\|logo.svg\|/about" testui/src testui/index.html`에 결과가 없다.
- [x] 1.4 정리 결과를 화면으로 확인한다: 두 서버를 띄우고 헤드리스 Chrome으로 `http://localhost:5173/`을 열어 `api-status-ok`가 보이고 로고/데모 문구(`You did it!`, `Documentation` 등)가 없는지, 레이아웃이 2열이 아닌지(`#app`의 `display`가 `grid`가 아님을 DOM/스타일로 확인) 본다. `fetch(`이 `.vue`에 0건인지 `grep -rn "fetch(" testui/src --include=*.vue`로 확인한다. 검증: 각 확인 결과를 직접 보았다. 확인 후 서버를 종료한다.

## 2. testui: SSE 스트림 api 계층

- [x] 2.1 `testui/src/api/__tests__/sse.spec.js`를 먼저 작성한다(가짜 `ReadableStream`으로 바이트 청크 주입): (a) `event`/`data` 블록이 순서대로 파싱된다, (b) 이벤트가 청크 경계 중간에서 잘려도 올바르게 이어진다, (c) 한글 멀티바이트 문자가 청크 경계에서 쪼개져도 깨지지 않는다, (d) `data`가 여러 줄이면 줄바꿈으로 합쳐진다, (e) 마지막 빈 줄 없이 스트림이 끝나도 완성된 이벤트는 내보낸다. 검증: 구현 전에는 실패한다.
- [x] 2.2 `testui/src/api/sse.js`를 구현한다: `parseSseStream(body)` 비동기 제너레이터(`TextDecoder` 스트리밍 모드, 버퍼 이어 붙이기, `{event, data}` 반환). 검증: `npm run test:unit -- --run`에서 `sse.spec.js`가 통과한다.
- [x] 2.3 `testui/src/api/__tests__/chat.spec.js`를 먼저 작성한다: (a) `streamChat`이 `POST /api/v1/chat/stream`을 JSON 본문 `{question, conversation_id}`로 호출한다(`conversation_id`가 없으면 키를 생략), (b) 이벤트를 `{event, data(JSON 파싱됨)}`로 순서대로 내보낸다, (c) 2xx가 아닌 응답이면 `Error`로 reject한다, (d) `signal`로 중단하면 `AbortError`로 끝난다, (e) `data`가 JSON이 아니면 오류로 취급한다. 검증: 구현 전에는 실패한다.
- [x] 2.4 `testui/src/api/client.js`에 `requestStream(path, options)`를 추가하고(`/api` 접두사, `Accept: text/event-stream`, 비정상 응답이면 `Error`) `testui/src/api/chat.js`의 `streamChat({question, conversationId, signal})`를 구현한다. 기존 `request`/`getHealth`와 테스트는 그대로 통과해야 한다. 검증: `npm run test:unit -- --run`에서 `chat.spec.js`와 기존 테스트가 모두 통과한다.
- [x] 2.5 `testui/src/api/__tests__/contract.spec.js`에 `streamChat`이 `requestStream`으로 만든 경로/메서드(`POST /api/v1/chat/stream`)가 계약 `paths`에 존재하는지 검증하는 항목을 추가한다. 검증: 계약 파일 상태에서 통과하고, 계약에서 해당 경로를 임시로 제거(복사본으로 확인하거나 제거 후 즉시 복원)하면 실패한다.

## 3. testui: 챗봇 상태와 컴포넌트

- [x] 3.1 `testui/src/composables/__tests__/useChat.spec.js`를 먼저 작성한다(`@/api/chat`의 `streamChat`을 `vi.mock`으로 대체): (a) `send`가 사용자 메시지와 스트리밍 중 어시스턴트 메시지를 추가한다, (b) `token` 이벤트가 어시스턴트 텍스트에 이어 붙는다, (c) `sources` 이벤트가 해당 메시지에 저장된다, (d) `start`의 `conversation_id`를 보관해 다음 `send`에 전달한다, (e) `done`이면 상태가 `done`이고 `isStreaming`이 false다, (f) 생성 중 `send`는 무시된다, (g) 공백 질문은 `streamChat`을 호출하지 않는다, (h) `error` 이벤트와 네트워크 오류는 메시지 상태를 `error`로 만들고 `retry`로 같은 질문을 다시 보낼 수 있다, (i) `stop()`은 `signal`을 abort하고 받은 텍스트를 유지한 채 상태를 `aborted`로 한다, (j) `reset()`은 목록과 `conversation_id`를 비운다. 검증: 구현 전에는 실패한다.
- [x] 3.2 `testui/src/composables/useChat.js`를 구현한다(`messages`, `conversationId`, `isStreaming`, `send`, `stop`, `retry`, `reset`; `AbortController`; 화면 이탈 정리를 위해 `stop`을 외부에서 호출할 수 있게 노출). 검증: `npm run test:unit -- --run`에서 `useChat.spec.js`가 통과한다.
- [x] 3.3 `testui/src/components/chat/__tests__/`에 컴포넌트 테스트를 먼저 작성한다: `ChatInput`(Enter는 `send` 이벤트, Shift+Enter는 줄바꿈이고 전송 안 함, 공백은 전송 안 함, 생성 중에는 전송 비활성화되고 "중단" 버튼이 보임), `ChatMessage`(역할별 표시, `streaming` 표시, `error`일 때 "다시 시도" 버튼 이벤트, 텍스트는 HTML로 해석되지 않음 - `<b>x</b>`가 문자 그대로 보임), `ChatSources`(문서 N건의 제목과 발췌문 표시, 빈 목록이면 아무것도 렌더링하지 않음). 검증: 구현 전에는 실패한다.
- [x] 3.4 `ChatInput.vue`, `ChatMessage.vue`, `ChatSources.vue`를 구현한다(`v-html` 사용 금지, `data-testid` 부여: `chat-input`, `chat-send`, `chat-stop`, `chat-message-user`, `chat-message-assistant`, `chat-streaming`, `chat-error`, `chat-retry`, `chat-sources`). 검증: `npm run test:unit -- --run`에서 3.3의 테스트가 통과한다.

## 4. testui: 챗봇 화면과 라우팅

- [x] 4.1 `testui/src/views/__tests__/ChatView.spec.js`를 먼저 작성한다(`@/api/chat` 모킹, `vue-router`는 테스트용 라우터): (a) 전송 후 스트림 이벤트가 말풍선에 반영되고 참고 문서가 나타난다, (b) "새 대화"가 목록을 비운다, (c) 언마운트 시 진행 중인 요청이 abort된다, (d) 내비게이션(`App.vue`)의 챗봇 링크가 `/chat`을 가리킨다. 검증: 구현 전에는 실패한다.
- [x] 4.2 `testui/src/views/ChatView.vue`를 만들어 `useChat`과 세 컴포넌트를 연결하고("새 대화" 버튼 포함, `onBeforeUnmount`에서 `stop()`), `src/router/index.js`에 `/chat` 경로(지연 로딩)를 추가하고 `App.vue`의 내비게이션 링크가 `/chat`을 가리키게 한다. 검증: `npm run test:unit -- --run`이 모두 통과하고 `grep -rn "fetch(\|EventSource" testui/src/views testui/src/components testui/src/composables`에 결과가 없다(데모 예외 없음).
- [x] 4.3 `npm run lint`와 `npm run build`를 실행한다. 검증: 두 명령이 오류 없이 끝나고 `testui/src` 아래에 `.ts` 파일과 `tsconfig*.json`이 없으며 `v-html`이 사용되지 않았다(`grep -rn "v-html" testui/src`에 결과 없음).

## 5. 문서와 통합 확인

- [x] 5.1 루트 `README.md`에 "챗봇 화면" 절을 추가한다: `/chat` 사용법(전송, Enter/Shift+Enter, 중단, 새 대화, 다시 시도), UI 구성(`api/` -> `composables/useChat` -> `components/chat/` -> `views/ChatView`), 대화가 화면 이동 시 사라지는 한계, 백엔드 환경변수는 "RAG 백엔드" 절을 참조. 스캐폴드 정리로 사라진 설명이 있다면 정리한다. 검증: README에 적은 실행 순서를 문서 그대로 따라 하면 `/chat`이 열린다.
- [x] 5.2 통합 확인(스트림): 두 서버를 실제로 띄우고 Vite 프록시를 통해 `curl -N -X POST http://localhost:5173/api/v1/chat/stream`으로 이벤트 순서(`start, sources, token+, done`)를 확인하고, 이벤트가 응답 완료를 기다리지 않고 순차적으로 도착하는지(도착 시각 간격) 확인한다. 검증: 각 확인 결과를 직접 보았다.
- [x] 5.3 통합 확인(화면): 헤드리스 Chrome 등으로 `http://localhost:5173/chat`을 열어 질문 전송 후 답변 말풍선(`chat-message-assistant`)과 참고 문서(`chat-sources`)가 나타나는지, 같은 대화에서 두 번째 질문이 이어지는지, apiserver를 끄고 전송하면 오류 안내(`chat-error`)와 "다시 시도"가 나타나는지 확인한다. 검증: DOM에서 각 요소를 직접 확인했고, 최종적으로 `uv run pytest`와 `npm run test:unit -- --run`이 모두 통과하며 `contracts/openapi.json`이 코드와 일치한다. 확인 후 서버를 종료하고 1.1에서 만든 백업을 삭제한다.

## Workflow follow-up

- 구현 후 `openspec validate rag-chat-ui --strict`로 artifact 정합성을 확인한다.
- 리뷰가 끝나면 이 change를 archive해 `chat-ui`를 `openspec/specs/`에 추가하고 `api-contract`, `dev-environment` 수정분을 병합한다.
- 후속 change 후보: 마크다운 렌더링, 대화 목록과 저장, 인증.
