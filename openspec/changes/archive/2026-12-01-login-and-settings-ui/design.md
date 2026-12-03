# Design

## Context

동기와 범위는 `proposal.md`를, 요구사항은 `specs/auth-ui`, `specs/llm-settings-ui`, `specs/admin-ui`, 수정되는 `specs/chat-ui`를 참고한다. 백엔드는 바꾸지 않는다.

현재 상태 (코드에서 확인한 사실):

- `testui`는 Vue 3 + Vite + JavaScript. 화면은 `/`(HomeView), `/chat`(ChatView) 둘뿐이다. `App.vue`의 내비게이션은 링크 두 개를 고정으로 보여 준다.
- `src/api/client.js`의 `request`/`requestStream`은 `fetch('/api' + path)`를 쓰고, `!response.ok`면 `Error('Request failed: 401 ...')`를 던진다. **응답 본문(`detail.code`, `detail.message`)을 읽지 않는다.** 쿠키 옵션은 지정하지 않는다(같은 출처 요청의 기본값이 `same-origin`이라 쿠키는 이미 간다).
- `pinia`는 설치되고 `main.js`에서 등록되지만 **스토어는 아직 하나도 없다.** 상태는 `useChat` 컴포저블(모듈 상태가 아닌 호출마다 새로 만드는 `ref`)에 있다.
- `useChat`은 `error` 이벤트를 `code`와 상관없이 고정 문구(`ERROR_MESSAGE_SERVER`)로 바꾸고, `streamChat`이 던지는 모든 예외(`AbortError` 제외)를 "서버에 연결할 수 없습니다"로 처리한다. 지금은 `401`도 연결 실패로 보인다.
- 테스트는 Vitest + jsdom + `@vue/test-utils`. `contract.spec.js`는 API 함수가 부르는 경로와 메서드가 `contracts/openapi.json`에 있는지 확인한다. 화면 테스트는 `vi.mock('@/api/...')`로 API 계층을 대체한다.
- 백엔드 계약(이미 있음): `POST /auth/login`(401 `invalid_credentials`, 429 `account_locked`), `POST /auth/logout`(204), `GET /auth/me`(`{username, role, must_change_password}`), `POST /auth/password`(204, 401, 422 `password_policy`), `GET|POST /admin/users`, `POST /admin/users/{id}/active`, `POST /admin/users/{id}/password`, `GET /llm/providers`, `GET|PUT|DELETE /llm/settings`, `POST /llm/models`. 상태 변경 요청은 서버가 `Origin`을 검사하는데, 브라우저가 같은 출처(Vite 프록시)로 보내므로 개발 환경에서 허용 출처(`http://localhost:5173`)와 맞는다.
- 프로젝트 규칙: JavaScript만(TypeScript 금지), `/api` 상대 경로로만 통신, `v-html` 금지, HTTP 호출은 `src/api/` 안에만.

## Goals / Non-Goals

**Goals:**

- 로그인, 로그아웃, 세션 복원, 세션 만료 처리, 비밀번호 변경 강제를 화면에서 끝낸다.
- 로그인 상태와 역할에 따라 라우트와 내비게이션을 통제한다.
- LLM 설정 화면을 서버가 주는 provider 요구로 그려, 새 provider를 서버에만 추가해도 화면이 따라오게 한다.
- 관리자가 계정 관리 기능을 화면에서 쓴다.
- 채팅의 인증과 설정 관련 오류를 사용자가 고칠 수 있는 안내로 바꾼다.

**Non-Goals:**

- 백엔드, 계약 파일, 새 의존성.
- 회원가입, 비밀번호 찾기, 계정 삭제, 사용량 한도, 대화 이력 영속화, 다국어.
- 서버 측 권한 검사를 대신하는 화면 통제. 화면의 가드는 편의이고 **보안 경계는 서버**다.
- E2E(브라우저) 테스트. 단위 테스트와 수동 확인으로 검증한다.

## Decisions

### 1. API 계층: 오류를 구조화하고 `401`을 한 곳에서 다룬다

`client.js`의 `request`/`requestStream`이 던지는 오류를 `ApiError`(`status`, `code`, `message`)로 바꾼다. 응답 본문이 JSON이고 `detail`이 `{code, message}`이면 그 값을 담고, FastAPI 기본 `422`(`detail`이 배열)나 본문이 없으면 `code`는 `null`로 둔다. 기존 `Request failed: 500 ...` 문구는 `ApiError.message`의 기본값으로 유지해 기존 테스트를 깨지 않는다. `204`와 본문 없는 응답은 `null`을 돌려준다.

- **`401` 처리:** `client.js`에 `setUnauthorizedHandler(fn)`을 두고, `401` 응답이면 호출한다(단 `skipAuthRedirect: true` 옵션을 준 요청은 제외: 로그인 요청과 앱 시작 시의 `GET /auth/me`). 인증 스토어가 이 핸들러를 등록해 "로그인 상태 지우기 + 세션 만료 안내 + `/login` 이동"을 한다. 핸들러 등록으로 `api` 계층이 스토어와 라우터를 import하지 않게 한다(의존성 방향 유지).
- 대안: 각 호출부에서 `401`을 검사. 누락이 생기기 쉬워 비채택.
- `requestStream`도 같은 방식으로 오류를 구조화한다. 스트림이 열린 뒤 중간에 `401`이 올 수는 없으므로(시작 전에만 검사) 핸들러는 시작 응답에서만 동작한다.
- 요청 본문의 비밀번호와 키는 어디에도 기록하지 않는다. `ApiError`는 요청 본문을 담지 않고, 콘솔 로그는 남기지 않는다.

### 2. 인증 상태: Pinia 스토어 하나(`stores/auth.js`)

```
state:  user = { username, role, must_change_password } | null
        status = 'unknown' | 'authenticated' | 'anonymous'
        expiredNotice = false
actions: restore()  -> GET /auth/me. 200이면 authenticated, 401이면 anonymous. 그 밖의 오류는 anonymous가 아니라 'error'로 두고 재시도 가능
         login(u, p) -> POST /auth/login (응답이 /auth/me 와 같은 MeResponse)
         logout() -> POST /auth/logout (실패해도 로컬 상태는 정리)
         markPasswordChanged()
         handleUnauthorized() -> user=null, status='anonymous', expiredNotice=true
getters: isAdmin, mustChangePassword
```

- `restore()`는 앱 시작에 **한 번** 호출하고, 라우터 가드는 이것이 끝날 때까지 기다린다(결정 3). 서버가 일시적으로 연결되지 않아 `/auth/me`가 네트워크 오류로 실패하면 `anonymous`로 단정하지 않고 오류 상태를 두어, 로그인 화면에 "서버에 연결할 수 없다"를 보이고 다시 시도하게 한다(연결이 복구되기 전에 로그인 화면으로 밀어 넣으면 만료로 오해한다).
- `POST /auth/login`의 응답은 `GET /auth/me`와 같은 `MeResponse`(`username`, `role`, `must_change_password`)이라 로그인 응답을 그대로 사용자 상태로 쓴다(추가 요청 없음). 비밀번호 변경 성공 뒤에는 `must_change_password`를 거짓으로 바꾸는 대신 `GET /auth/me`를 다시 읽어 서버의 상태를 따른다.
- **저장:** 사용자 정보는 메모리(Pinia 상태)에만 둔다. `localStorage`/`sessionStorage`에는 아무것도 쓰지 않는다. 세션 식별자는 서버가 `HttpOnly` 쿠키로 관리하므로 JavaScript가 접근하지 못하고, 새로고침 후 복원은 `/auth/me`가 한다.
- 로그아웃과 만료 시 **다른 사용자의 데이터가 남지 않게** 채팅 상태를 비운다(결정 6).
- 대안: 컴포저블로 모듈 수준 `ref`. Pinia가 이미 설치되고 등록되어 있고, 테스트에서 `createPinia()`로 격리하기 쉬워 스토어를 쓴다.

### 3. 라우터 가드와 라우트 메타

```
/            home        (공개)
/login       login       meta: { guestOnly: true }
/password    password    meta: { requiresAuth: true, allowWhenMustChange: true }
/chat        chat        meta: { requiresAuth: true }
/settings    settings    meta: { requiresAuth: true }
/admin       admin       meta: { requiresAuth: true, requiresAdmin: true }
```

`router.beforeEach`(스토어 사용)의 순서:

1. `status === 'unknown'`이면 `await auth.restore()`로 확정될 때까지 기다린다(확정 전에 어느 쪽으로도 보내지 않는다).
2. `requiresAuth`이고 `anonymous`면 `{ name: 'login', query: { redirect: to.fullPath } }`.
3. `mustChangePassword`이고 `!allowWhenMustChange`면 `/password`.
4. `requiresAdmin`이고 관리자가 아니면 `/chat`.
5. `guestOnly`이고 로그인했으면 `/chat`.

- `redirect` 쿼리는 **같은 출처의 내부 경로만** 허용한다(`/`로 시작하고 `//`나 `://`가 없는 문자열). 외부 주소로의 오픈 리다이렉트를 막기 위해서다. 검증을 통과하지 못하면 `/chat`.
- 세션이 만료되어 `401`을 받으면(결정 1) 가드가 다시 돌도록 `router.push`로 `/login`에 보낸다.
- 라우트 컴포넌트는 지연 로딩(`() => import(...)`)을 쓴다(기존 `/chat`과 같은 방식).

### 4. 내비게이션(`App.vue`)과 사용자 영역

내비게이션 항목은 스토어 상태로 계산한다: 항상 `홈`; 로그인 시 `챗봇`, `LLM 설정`; 관리자면 `계정 관리`; 우측에 `아이디`, `비밀번호 변경`, `로그아웃`; 로그아웃 상태면 `로그인`. `must_change_password` 상태에서는 `비밀번호 변경`과 `로그아웃`만 쓸 수 있게 다른 링크는 숨긴다(가드가 어차피 막지만 눌러서 튕기는 경험을 줄인다). 아이디 등 서버 문자열은 `{{ }}`로만 출력한다(`v-html` 금지).

### 5. LLM 설정 화면: 서버가 주는 요구로 그린다

`views/SettingsView.vue`가 `GET /llm/providers`와 `GET /llm/settings`를 함께 읽는다. 입력칸은 선택한 provider의 `api_key`(`required|optional|none`)와 `base_url`(`required|fixed|none`)로 결정하며 **provider id를 코드에 하드코딩하지 않는다**(예외 없음: `custom` 같은 이름이 화면 코드에 나오지 않는다). 입력 요구는 작은 순수 함수(`describeProvider(provider)` -> `{ showKey, keyRequired, showBaseUrl, baseUrlHint }`)로 빼서 테스트한다.

- **단계:** 한 화면에 세 구역을 순서대로 둔다: ① provider 선택 ② 키와 주소 ③ 모델. "모델 불러오기" 버튼이 ②와 ③ 사이에 있다. 별도 마법사 라우트는 두지 않는다(단계 사이에 입력을 보존하려면 상태 공유가 필요해 복잡해진다).
- **모델 목록:** `POST /llm/models`에 `{provider, api_key?, base_url?}`를 보낸다. 키 입력칸이 비어 있으면 `api_key`를 **생략한다**(서버가 같은 provider와 주소로 저장된 키를 쓴다). 응답 `{models, source, remote_error, auth_failed}`로 안내를 정한다. 목록 선택은 `<input list>`+`<datalist>`(입력으로 걸러 고르고, 목록에 없는 이름도 직접 입력 가능) 하나로 처리한다. 목록이 비어도 같은 입력칸을 쓰므로 "직접 입력" 상태를 따로 만들 필요가 없다. OpenRouter는 수백 개일 수 있어 `datalist`의 필터링이 그대로 도움이 된다.
- **저장:** 클라이언트 검증은 `model` 필수, 키 `required`이고 (저장된 키를 같은 provider와 주소로 유지하는 경우가 아니면) 키 필수, 주소 `required`면 주소 필수. 서버가 최종 판정이므로 클라이언트 검증은 불필요한 요청을 줄이는 용도다. 서버의 `422`는 `detail.message`를 보여 준다(서버 메시지는 입력한 키와 주소를 되풀이하지 않는다).
- **"저장된 키 유지" 판정:** 현재 설정이 같은 provider이고(주소가 필요한 provider면 주소도 같고) `api_key_set`이면 키를 비워도 저장할 수 있다. 판정이 서버와 어긋나면 서버가 `422`로 막아 주므로 안전하다(결정 위험 참조).
- **키 위생:** 키는 입력칸에 바인딩된 지역 `ref` 하나에만 둔다. 저장, 모델 조회가 끝나면(성공이든 실패든) 즉시 `''`로 지운다. `<input type="password" autocomplete="new-password">`. URL, 저장소, 콘솔, 오류 문구에 넣지 않는다.
- **삭제:** `window.confirm` 대신 화면 안의 확인 단계(확인/취소 버튼)를 쓴다(jsdom과 접근성에 유리하고 테스트가 쉽다). 같은 방식을 관리자 화면의 비활성화에도 쓴다.

### 6. 채팅 화면의 오류 안내와 인증 연동

- `streamChat`이 `ApiError`를 그대로 던지므로 `useChat`이 `status`/`code`로 분기한다: `401`은 스토어의 `handleUnauthorized()`가 이미 처리했으므로 말풍선에는 아무것도 남기지 않거나 간단한 안내만 둔다(곧 로그인 화면으로 이동). `409`+`llm_settings_unusable`은 설정 확인 안내(링크 포함). 스트림 `error` 이벤트는 `code`로 나눈다: `llm_auth_error`는 키 확인 안내(링크 포함), `llm_error`는 서버가 준 `message`를 그대로, 나머지는 일반 안내.
- 말풍선은 `errorMessage`(문구)와 `errorAction`(`'settings'` 같은 구조화된 값)을 받는다. **문구를 HTML로 만들지 않고** 컴포넌트가 `errorAction === 'settings'`일 때만 `RouterLink`를 그린다(`v-html` 금지).
- 서버의 `message`는 서버가 고정 문구로 만든 값이지만(원본 예외 문자열과 키는 담지 않음) 그래도 텍스트 보간으로만 출력한다.
- 로그아웃과 만료 시 `useChat`의 진행 중 스트림을 중단하고 대화를 비운다. `useChat`은 컴포넌트마다 새 상태를 만드는 구조라 `ChatView`가 언마운트되면 상태가 사라진다. 로그아웃은 항상 `/login`으로 이동하며 `ChatView`가 언마운트되므로 별도의 전역 초기화는 필요 없다(기존 `onBeforeUnmount(stop)`가 스트림을 정리한다). 이 가정이 맞는지 테스트로 확인한다.

### 7. 관리자 화면

`views/AdminView.vue`가 `GET /admin/users` 결과를 표로 그리고, 위쪽에 계정 생성 폼, 각 행에 `비활성화`/`재활성화`, `비밀번호 초기화`를 둔다. 행 단위 동작은 한 번에 하나만 입력 상태가 되도록(인라인 폼 하나) 한다. 본인 행(`user.username === auth.user.username`, 대소문자 무시)은 비활성화를 숨긴다. 서버의 `409`는 `detail.message`로 보여 준다. 계정 생성과 초기화가 끝나면 입력칸(임시 비밀번호 포함)을 지우고 목록을 다시 읽는다(서버가 진실의 원천이므로 로컬 갱신보다 재조회가 단순하다). 삭제 동작은 만들지 않는다. 계정 목록 응답은 `id`를 담지만 화면에서 아이디(`username`)가 식별자다.

### 8. 파일 구성

```
testui/src/
+-- api/
|   +-- client.js        (수정) ApiError, 401 핸들러
|   +-- auth.js          login, logout, getMe, changePassword
|   +-- llm.js           listProviders, getSettings, saveSettings, deleteSettings, listModels
|   +-- admin.js         listUsers, createUser, setUserActive, resetUserPassword
+-- stores/auth.js
+-- router/index.js      (수정) 라우트와 가드, 안전한 redirect 검사
+-- lib/providers.js     describeProvider 같은 순수 함수
+-- views/               LoginView, PasswordView, SettingsView, AdminView (+ __tests__)
+-- composables/useChat.js (수정) 오류 분기
+-- components/chat/ChatMessage.vue (수정) 오류 동작 링크
+-- App.vue              (수정) 내비게이션
```

`contract.spec.js`는 새 API 함수들이 부르는 경로와 메서드가 계약에 있는지 검사하도록 확장한다. 경로 매개변수(`{user_id}`)는 구체 값을 템플릿 패턴으로 바꿔 비교한다.

## Risks / Trade-offs

- **[화면 가드는 보안이 아님]** → 서버가 모든 API에서 인증과 권한(`401`/`403`)을 검사한다. 가드가 우회되어도 데이터는 노출되지 않는다. 문서에 이 점을 적는다.
- **[`restore()` 도중의 일시적인 네트워크 오류]** → 로그인 상태를 단정하지 않고 오류 상태를 두어 사용자가 다시 시도하게 한다. 이렇게 하지 않으면 서버 재시작 중 새로고침한 사용자가 만료된 줄 안다.
- **[클라이언트의 "키 유지" 판정이 서버와 어긋남]** → 서버가 `422`로 막아 안전하다. 어긋나는 경우의 사용자 경험은 "키를 다시 입력하라"는 안내이며 데이터 손실은 없다. 기존 설정은 서버가 그대로 보존한다.
- **[오픈 리다이렉트]** → `redirect` 쿼리를 내부 경로로만 허용하고 테스트로 `//evil`, `http://evil`, `javascript:`를 거부함을 고정한다.
- **[키가 메모리에 잠시 남음]** → 입력칸 값은 요청 직후 지운다. JavaScript 힙에서 완전히 지울 수는 없지만 렌더링과 저장소와 로그에서는 사라진다. 브라우저 개발자 도구가 열려 있으면 입력 중에는 보인다(입력 중인 값이므로 당연함).
- **[`Origin` 검사]** → 개발은 Vite 프록시로 같은 출처라 문제없다. 다른 출처에서 서비스하면 서버의 `ALLOWED_ORIGINS`에 추가해야 한다(README에 이미 있는 내용).
- **[세션 만료 안내를 보여 줄 위치]** → 로그인 화면이 `expiredNotice`를 한 번 보여 주고 지운다. 새로고침하면 사라지는 일회성 안내다.
- **[`datalist`의 브라우저별 표시 차이]** → 기능(걸러 고르기, 직접 입력)은 모두 지원한다. 모양은 브라우저에 맡긴다. 더 풍부한 선택 UI가 필요하면 후속 change에서 다룬다.
- **[인라인 확인 UI]** → `confirm()`보다 코드가 늘지만 테스트와 접근성에 낫다.

## Migration Plan

- 백엔드와 계약 변경이 없으므로 `testui`만 배포하면 된다. 기존에는 `/chat`이 `401`로 동작하지 않았으므로 되돌릴 때 잃을 기능은 없다.
- 개발 환경: `apiserver`에 `SETTINGS_ENCRYPTION_KEY`와 첫 관리자(`ADMIN_USERNAME`, `ADMIN_PASSWORD`)를 설정해 띄우고 `testui`를 `npm run dev`로 띄운다. 첫 관리자는 로그인 직후 비밀번호 변경 화면으로 보내진다.
- 롤백: 이전 `testui` 빌드로 되돌린다. 서버 데이터는 건드리지 않았다.

## Open Questions

- 없음. 화면의 세부 문구와 배치는 구현 때 정하고, 스펙은 동작만 요구한다.
