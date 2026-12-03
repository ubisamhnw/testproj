# Tasks

모든 명령은 `testui/`에서 실행한다. 테스트는 `npm run test:unit -- --run`(`--run`을 빼면 감시 모드로 끝나지 않는다). 각 그룹은 테스트를 먼저 쓰고 실패를 확인한 뒤 구현한다. 이 저장소에는 git이 없으므로 큰 작업 전에 `testui/src`를 `testui_backup/`으로 복사하고 마지막에 지운다.

## 1. 준비와 기준선

- [x] 1.1 기준선을 기록한다: `testui`에서 `npm run test:unit -- --run`이 통과하는지(현재 60개)와 `apiserver`의 계약(`contracts/openapi.json`)에 `auth`, `admin`, `llm` 경로가 있는지 확인하고, `testui/src`를 `testui_backup/`(저장소 루트 아래 임시 폴더, 7.4에서 삭제)으로 복사한다. 검증: 테스트가 모두 통과하고 백업의 파일 수가 원본과 같다.

## 2. API 계층

- [x] 2.1 `src/api/__tests__/client.spec.js`를 먼저 작성한다(`fetch`를 가짜로 대체): (a) 오류 응답의 `detail`이 `{code, message}`면 `ApiError`에 `status`, `code`, `message`가 담긴다, (b) `detail`이 배열(FastAPI 기본 422)이거나 본문이 없거나 JSON이 아니면 `code`는 `null`이고 기본 문구 `Request failed: <status>`가 `message`다, (c) `204`는 `null`을 돌려준다, (d) 네트워크 오류는 `ApiError`가 아닌 원래 예외를 그대로 던진다(상태 코드가 없다), (e) `401`이면 등록된 핸들러가 한 번 호출되고 예외도 던져진다, (f) `skipAuthRedirect: true` 요청의 `401`은 핸들러를 부르지 않는다, (g) `requestStream`도 같은 `ApiError`를 던진다, (h) `ApiError`와 어떤 로그에도 요청 본문(비밀번호)이 없다. 검증: 구현 전에는 실패한다.
- [x] 2.2 `src/api/client.js`에 `ApiError`, `setUnauthorizedHandler`, 본문 파싱, `204` 처리, `skipAuthRedirect`를 구현한다(기존 호출부의 동작은 유지). 검증: `npm run test:unit -- --run src/api` 가 통과하고 기존 `health`, `chat` 테스트도 그대로 통과한다.
- [x] 2.3 `src/api/auth.js`(`login`, `logout`, `getMe`, `changePassword`), `src/api/admin.js`(`listUsers`, `createUser`, `setUserActive`, `resetUserPassword`), `src/api/llm.js`(`listProviders`, `getSettings`, `saveSettings`, `deleteSettings`, `listModels`)를 만든다. 먼저 `contract.spec.js`를 확장해 각 함수가 부르는 경로와 메서드가 `contracts/openapi.json`에 있는지(경로 매개변수는 `{user_id}` 형태로 바꿔 비교), `login`과 `getMe`가 `skipAuthRedirect`를 쓰는지, 비밀번호와 키는 요청 본문으로만 가고 URL에는 없는지, `saveSettings`와 `listModels`는 `apiKey`가 비었거나 없으면 본문에 `api_key`를 넣지 않는지 확인한다. 검증: `contract.spec.js`와 새 API 단위 테스트가 통과하고 HTTP 호출이 `src/api/` 밖에 없다(`grep -rn "fetch(" src`가 `src/api/client.js`만 보여 준다).

## 3. 인증 상태, 라우터, 로그인과 비밀번호 화면

- [x] 3.1 `src/stores/__tests__/auth.spec.js`를 먼저 작성한다(API 모듈을 가짜로 대체, `createPinia`로 격리): (a) `restore()`가 200이면 `authenticated`와 사용자 정보, 401이면 `anonymous`, 네트워크 오류면 `anonymous`가 아닌 오류 상태이고 다시 시도하면 복구된다, (b) `login()`이 응답을 그대로 사용자 상태로 쓰고 추가 `getMe` 호출이 없다, (c) 로그인 실패 `401`은 만료 안내를 켜지 않는다, (d) `logout()`은 서버 호출이 실패해도 로컬 상태를 정리한다, (e) `handleUnauthorized()`가 상태를 지우고 만료 안내를 켠다, (f) 등록된 401 핸들러가 `handleUnauthorized()`다, (g) `isAdmin`과 `mustChangePassword` getter, (h) `localStorage`와 `sessionStorage`에 아무것도 쓰지 않는다, (i) 비밀번호 변경 성공 뒤 `getMe`로 `must_change_password`를 다시 읽는다. 검증: 구현 전에는 실패한다.
- [x] 3.2 `src/stores/auth.js`를 구현하고 `main.js`에서 401 핸들러를 연결한다. 검증: `npm run test:unit -- --run src/stores`가 통과한다.
- [x] 3.3 `src/router/__tests__/guard.spec.js`를 먼저 작성한다(메모리 히스토리, 가짜 스토어 상태): (a) 상태 확정 전에는 `restore()`가 끝날 때까지 이동하지 않고 끝난 뒤 판정한다, (b) 로그인 없이 `/chat`, `/settings`, `/admin`, `/password`는 `/login?redirect=...`로 가고 `/`는 열린다, (c) 일반 사용자의 `/admin`은 `/chat`으로, 관리자는 열린다, (d) 로그인한 사용자의 `/login`은 `/chat`으로, (e) `must_change_password`면 `/chat`, `/settings`, `/admin` 모두 `/password`로 가고 `/password`와 홈은 열린다, (f) `redirect` 검증이 `/settings`, `/chat?x=1`은 허용하고 `//evil.example`, `http://evil.example`, `javascript:alert(1)`, 빈 값, 배열은 `/chat`으로 처리한다. 검증: 구현 전에는 실패한다.
- [x] 3.4 `src/router/index.js`에 라우트(`/login`, `/password`, `/settings`, `/admin` 추가, 메타 `requiresAuth`, `requiresAdmin`, `guestOnly`, `allowWhenMustChange`)와 `beforeEach` 가드, 안전한 `redirect` 검사 함수를 구현한다. 화면 컴포넌트는 4.x, 5.x, 6.x에서 만들 때까지 지연 로딩 자리표시로 둔다. 검증: `npm run test:unit -- --run src/router`가 통과한다.
- [x] 3.5 `src/views/__tests__/LoginView.spec.js`를 먼저 작성한다: (a) 아이디와 비밀번호 입력칸과 로그인 버튼이 있고 비밀번호 칸은 `type="password"`다, (b) 비면 요청 없이 입력 안내가 보인다, (c) 성공하면 `redirect` 쿼리(없으면 `/chat`)로 이동하고 `must_change_password`면 `/password`로 간다, (d) `401`은 아이디와 비밀번호 중 무엇이 틀렸는지 알 수 없는 하나의 안내이고 없는 아이디와 틀린 비밀번호의 화면 문구가 같다, (e) `429`는 잠시 후 다시 시도하라는 안내, (f) 네트워크 오류는 연결할 수 없다는 안내이고 화면이 계속 쓸 수 있다, (g) 실패 뒤 비밀번호 칸이 비워진다, (h) 만료 안내(`expiredNotice`)가 켜져 있으면 한 번 보이고 지워진다, (i) 비밀번호는 URL과 저장소에 없다. 검증: 구현 전에는 실패한다.
- [x] 3.6 `src/views/LoginView.vue`를 구현한다(서버 문자열은 `{{ }}`로만 출력). 검증: `npm run test:unit -- --run src/views/__tests__/LoginView.spec.js`가 통과한다.
- [x] 3.7 `src/views/__tests__/PasswordView.spec.js`를 먼저 작성한다: (a) 현재, 새, 확인 입력칸이 모두 `type="password"`, (b) 확인이 다르면 요청 없이 안내, (c) 새 비밀번호가 8자 미만이면 요청 없이 안내, (d) `401`은 현재 비밀번호가 틀렸다는 안내, `422`는 서버가 준 사유, (e) 성공하면 입력칸을 지우고 `must_change_password`였다면 `/chat`으로 이동하고 자발적 변경이면 성공 안내, (f) 실패와 성공 모두 입력한 비밀번호가 화면과 저장소에 남지 않는다. 검증: 구현 전에는 실패한다.
- [x] 3.8 `src/views/PasswordView.vue`를 구현한다. 검증: `npm run test:unit -- --run src/views/__tests__/PasswordView.spec.js`가 통과한다.
- [x] 3.9 `src/__tests__/App.spec.js`를 먼저 작성한다: (a) 로그아웃 상태의 내비게이션은 홈과 로그인만, (b) 일반 사용자는 챗봇, LLM 설정, 아이디, 비밀번호 변경, 로그아웃이 있고 계정 관리는 없다, (c) 관리자는 계정 관리가 더 있다, (d) `must_change_password`면 비밀번호 변경과 로그아웃만 쓸 수 있다, (e) 로그아웃을 누르면 서버를 부르고 `/login`으로 이동하며 서버 호출이 실패해도 같다, (f) 아이디에 `<b>x</b>`가 있어도 마크업으로 해석되지 않는다. 검증: 구현 전에는 실패한다.
- [x] 3.10 `src/App.vue`의 내비게이션을 상태에 따라 보이도록 구현하고, 앱 시작 시 `restore()`를 호출한다(확정 중에는 가드가 이동을 기다린다). 검증: `npm run test:unit -- --run src/__tests__/App.spec.js`와 전체 테스트가 통과한다.

## 4. 채팅 화면의 인증과 오류 안내

- [x] 4.1 `src/composables/__tests__/useChat.spec.js`와 `src/components/chat/__tests__/ChatMessage.spec.js`에 먼저 추가한다(스트림은 가짜): (a) `error` 이벤트의 `llm_auth_error`는 설정에서 키를 확인하라는 안내와 `errorAction === 'settings'`, (b) `llm_error`는 서버가 준 `message` 문구를 그대로, (c) 그 밖의 코드는 일반 안내, (d) 시작 전 `409`(`ApiError.code === 'llm_settings_unusable'`)는 설정을 다시 확인해 저장하라는 안내와 `errorAction === 'settings'`, (e) `401`은 "서버에 연결할 수 없다"로 보이지 않고 오류 문구에 연결 실패가 없다, (f) 네트워크 오류는 기존 연결 실패 안내 그대로, (g) `errorAction === 'settings'`일 때만 `/settings` 링크가 그려지고 서버 문구는 텍스트로만 출력된다(마크업이 해석되지 않음), (h) 다시 시도 동작은 모든 오류에서 유지된다. 검증: 구현 전에는 실패한다.
- [x] 4.2 `src/composables/useChat.js`와 `src/components/chat/ChatMessage.vue`를 구현한다(`errorAction` 추가, `RouterLink` 사용, `v-html` 없음). 검증: `npm run test:unit -- --run src/composables src/components/chat`이 통과한다.
- [x] 4.3 `src/views/__tests__/ChatView.spec.js`에 먼저 추가한다: (a) 로그인 상태에서 `/chat`이 열리고 입력창이 보인다, (b) 로그아웃 상태의 `/chat`은 `/login`으로 간다(`App`과 실제 라우터와 가드 사용), (c) 로그아웃 후 다시 로그인한 사용자의 화면에 이전 사용자의 대화가 남지 않는다, (d) 진행 중이던 스트림은 로그아웃으로 정리된다(`AbortError` 경로). 필요하면 `ChatView`를 고친다. 검증: `npm run test:unit -- --run src/views/__tests__/ChatView.spec.js`가 통과한다.

## 5. LLM 설정 화면

- [x] 5.1 `src/lib/__tests__/providers.spec.js`를 먼저 작성한다: `describeProvider`가 (a) 키 `none`이면 키 칸을 숨기고, (b) `optional`이면 칸을 보이되 필수가 아니고, (c) `required`면 필수로, (d) 주소 `required`면 주소 칸과 안내를 보이고, (e) `fixed`와 `none`이면 주소 칸을 숨기고, (f) 서버가 모르는 새 id와 새 조합도 같은 규칙으로 계산하며 id로 분기하지 않는다. 검증: 구현 전에는 실패한다.
- [x] 5.2 `src/lib/providers.js`를 구현한다. 검증: `npm run test:unit -- --run src/lib`가 통과하고 `grep -rn "'openai'\|'custom'\|'openrouter'\|'fake'" src --include=*.vue --include=*.js`가 테스트 파일 밖에서 나오지 않는다.
- [x] 5.3 `src/views/__tests__/SettingsView.spec.js`를 먼저 작성한다(`@/api/llm` 가짜): (a) 열릴 때 provider 목록과 현재 설정을 읽는다, (b) 저장된 설정은 provider, 모델, 마스킹된 키(`********1234`)로 보이고 키 원문은 없다, (c) 설정이 없으면 서버 기본 LLM 안내, (d) 설정 조회 실패는 안내와 다시 시도 동작이고 화면이 중단되지 않는다, (e) provider를 바꾸면 입력칸이 서버가 준 요구대로 바뀌고 `custom` 같은 주소 필수 provider는 주소 안내(`base_url_hint`)가 보인다, (f) 서버 목록에 새 provider가 있으면 선택지에 나타나고 요구대로 그려진다, (g) 키 칸은 `type="password"`와 `autocomplete="new-password"`, (h) 모델 불러오기는 키 칸이 비면 `api_key` 없이 호출하고 원격이면 목록을 보이며 `static`이면 대체 목록 안내, `remote_error`면 직접 입력 안내, `auth_failed`면 키 확인 안내, (i) 목록 밖 모델 이름을 직접 입력해 저장할 수 있다, (j) 필수 키나 주소나 모델이 없으면 저장 요청이 가지 않고 안내, (k) 같은 provider와 주소이고 키가 저장되어 있으면 키를 비워도 저장이 되고 `api_key`가 요청에 없다, (l) provider를 바꾸고 키를 비우면 서버 `422`의 안내로 키 재입력을 요구하고 기존 설정 표시는 그대로다, (m) 저장 성공 뒤 키 칸이 비워지고 마스킹 값이 갱신되며 성공과 실패 모두 키가 화면, URL, 저장소, 오류 안내에 남지 않는다, (n) 삭제는 확인 단계를 거치고 확인 전에는 요청이 없으며 삭제하면 서버 기본 안내, (o) 모델 이름이나 `base_url`의 마크업은 해석되지 않는다. 검증: 구현 전에는 실패한다.
- [x] 5.4 `src/views/SettingsView.vue`를 구현한다(provider 선택 -> 키와 주소 -> 모델 구역을 순서대로, 모델은 `<input list>`와 `<datalist>`, 키는 요청 직후 지움, 삭제는 인라인 확인). 라우터의 자리표시를 이 화면으로 바꾼다. 검증: `npm run test:unit -- --run src/views/__tests__/SettingsView.spec.js`가 통과한다.

## 6. 관리자 화면

- [x] 6.1 `src/views/__tests__/AdminView.spec.js`를 먼저 작성한다(`@/api/admin` 가짜): (a) 열릴 때 목록을 읽어 아이디, 역할, 활성 여부, 비밀번호 변경 필요 여부를 표로 보이고 비활성 계정과 본인 행이 구분된다, (b) 목록 실패는 안내와 다시 시도 동작이고 `403`은 권한 없음 안내, (c) 계정 생성은 아이디가 비거나 임시 비밀번호가 8자 미만이면 요청 없이 안내, 임시 비밀번호 칸은 `type="password"`, 성공하면 입력칸이 비워지고 목록이 다시 읽히며, `409`는 이미 있는 아이디 안내, `422`는 서버 사유, (d) 비활성화는 확인 단계를 거치고 확인 전에는 요청이 없으며 `409`면 사유가 보이고 상태가 바뀌지 않는다, (e) 본인 행에는 비활성화 동작이 없다, (f) 재활성화가 동작한다, (g) 비밀번호 초기화는 8자 미만이면 요청 없이 안내, 성공하면 입력칸이 비워지고 초기화되었다는 안내가 보이며 임시 비밀번호는 화면에 남지 않는다, `422`는 서버 사유이고 입력이 지워진다, (h) 삭제 동작이 어디에도 없다, (i) 아이디의 마크업은 해석되지 않는다. 검증: 구현 전에는 실패한다.
- [x] 6.2 `src/views/AdminView.vue`를 구현한다(행 단위 인라인 확인과 인라인 초기화 폼 하나, 변경 뒤 목록 재조회). 라우터의 자리표시를 이 화면으로 바꾼다. 검증: `npm run test:unit -- --run src/views/__tests__/AdminView.spec.js`가 통과한다.

## 7. 통합 확인과 문서

- [x] 7.1 `testui/README.md`와 루트 `README.md`의 "챗봇 화면" 절과 "계정과 로그인" 절을 갱신한다: 로그인 화면과 `/chat`이 다시 동작한다는 사실(기존의 "동작하지 않습니다" 안내 제거), 첫 관리자로 로그인해 비밀번호를 바꾸는 순서, LLM 설정 화면 사용법(provider -> 키/주소 -> 모델, `custom`과 `localhost` 함정), 관리자 화면, 화면의 접근 통제는 편의이고 보안은 서버가 맡는다는 설명, 새 라우트 목록, "현재 한계"에서 "화면은 아직 없다"는 항목 제거. `testui/TESTING.md`에 새 테스트 폴더와 가짜 API 사용법을 추가한다. 검증: 문서에 적은 `npm run test:unit -- --run` 명령이 통과하고 문서가 가리키는 파일과 경로가 실제로 있다.
- [x] 7.2 전체 검증을 한다: `npm run test:unit -- --run`, `npm run lint`, `npm run build`가 모두 통과하고 `src`에 `v-html`, TypeScript 파일, `localStorage`/`sessionStorage` 쓰기, `console.log`가 없다(`grep -rn` 으로 확인). 검증: 각 명령의 통과를 직접 확인했다.
- [x] 7.3 실제 서버와 함께 동작을 확인한다. 임시 DB와 임시 마스터 키로 `apiserver`를 띄우고(`ADMIN_USERNAME`, `ADMIN_PASSWORD` 설정, `LLM_PROVIDER=fake`) `testui`를 `npm run dev`로 띄워 프록시(`http://localhost:5173/api/...`)를 통해 `curl`과 브라우저 없는 HTTP로 확인한다: (a) 로그인 없이 `/api/v1/auth/me`가 `401` (b) 첫 관리자 로그인 응답이 `must_change_password`가 참 (c) 비밀번호 변경 뒤 `me`가 거짓 (d) 관리자가 계정을 만들고 그 계정이 같은 순서로 비밀번호를 바꾸고 로그인 (e) 일반 계정의 `/admin/users`가 `403` (f) `PUT /llm/settings`(`fake`)와 채팅 (g) 비활성화한 계정의 기존 세션이 `401`. 화면 자체의 동작은 단위 테스트가 검증하므로, 개발 서버가 `/login`, `/chat` 등 모든 라우트에서 앱의 `index.html`을 돌려주는지(`curl -s http://localhost:5173/login`)를 함께 확인한다. 검증: 각 결과를 직접 확인했다.
- [x] 7.4 최종 정리: 서버와 개발 서버를 종료하고 임시 DB, 임시 스크립트, `testui_backup/`, `apiserver/data/`를 삭제한다. 검증: 임시 파일이 남아 있지 않고 `npm run test:unit -- --run`이 다시 통과한다.

## Workflow follow-up

- 구현 후 `openspec validate login-and-settings-ui --strict`로 artifact 정합성을 확인한다.
- 리뷰가 끝나면 이 change를 archive해 `auth-ui`, `llm-settings-ui`, `admin-ui`를 `openspec/specs/`에 추가하고 `chat-ui` 수정분을 병합한다.
- 이 change가 끝나면 `HANDOFF.md`를 지운다(모든 계획된 작업이 끝난다).
- 후속 후보: 브라우저 E2E 테스트, 더 풍부한 모델 선택 UI(검색, 그룹), 대화 이력 영속화, 사용자별 사용량 한도.
