# testui 테스트 가이드

`testui`의 단위 테스트(Vitest)를 준비하고 실행하는 방법을 설명합니다.
백엔드 서버를 띄우지 않아도, 브라우저가 없어도 모두 실행됩니다.

## 한눈에 보기

| 항목 | 내용 |
|---|---|
| 테스트 도구 | Vitest 4, jsdom, `@vue/test-utils` |
| 테스트 위치 | `testui/src/` 아래 각 폴더의 `__tests__/` (아래 4절 참조) |
| **실행 위치** | **`testui/` 디렉터리** (저장소 루트가 아님) |
| 실행 명령 | `npm run test:unit -- --run` |
| 설정 | `testui/vitest.config.js` (`vite.config.js`를 합쳐서 사용) |
| 필요한 서버 | 없음 (`fetch`는 테스트 안에서 가짜로 대체) |
| 필요한 API 키 | 없음 |
| 파일 이름 규칙 | `*.spec.js` |

## 1. 사전 준비

- Node.js `^22.18.0` 또는 `>=24.12.0` (`package.json`의 `engines`). 버전 확인: `node --version`
- 저장소 전체를 받은 상태여야 합니다. 계약 테스트(`src/api/__tests__/contract.spec.js`)가 저장소 루트의 `contracts/openapi.json`을 읽기 때문에, `testui/`만 따로 복사하면 실패합니다.

```
testproj/
+-- testui/            <-- 여기서 실행
|   +-- src/**/__tests__/
+-- contracts/
    +-- openapi.json   <-- contract.spec.js가 읽는 파일
```

## 2. 환경 만들기

처음 한 번, 그리고 `package.json`이나 `package-lock.json`이 바뀐 뒤에 실행합니다.

```bash
cd testui
npm install
```

## 3. 실행하기

모든 명령은 `testui/` 디렉터리에서 실행합니다.

```bash
cd testui

npm run test:unit -- --run                                  # 전체 테스트를 한 번 실행하고 종료
npm run test:unit -- --run src/api                          # 폴더 하나만
npm run test:unit -- --run src/api/__tests__/sse.spec.js    # 파일 하나만
npm run test:unit -- --run -t "retry"                       # 이름에 retry가 들어간 테스트만
npm run test:unit                                           # 감시(watch) 모드 (아래 주의 참조)
```

> **`-- --run`을 꼭 붙이세요.** `npm run test:unit`만 입력하면 Vitest가 감시 모드로 계속 실행되어 종료되지 않습니다.
> 감시 모드는 파일을 저장할 때마다 관련 테스트를 다시 돌려 주므로 개발 중에는 편하지만, 스크립트나 확인용으로는 `--run`을 쓰세요.
> 감시 모드는 `q` 키로 종료합니다.

정상이라면 다음과 같이 끝납니다. 개수는 테스트를 추가하면 달라집니다.

```
 Test Files  10 passed (10)
      Tests  60 passed (60)
```

테스트와 함께 린트와 빌드까지 확인하려면 다음을 실행합니다.

```bash
npm run lint
npm run build
```

## 4. 테스트 구성

테스트는 한 폴더에 모여 있지 않고, 검증하는 코드와 같은 위치의 `__tests__/`에 있습니다.

| 위치 | 파일 | 무엇을 검증하는가 |
|---|---|---|
| `src/api/__tests__/` | `sse.spec.js` | SSE 파서: 이벤트 순서, 청크 경계에서 잘림, 한글 멀티바이트, 여러 줄 `data`, CRLF |
| | `chat.spec.js` | `streamChat`: 요청 본문, 이벤트 파싱, 비정상 응답, 중단(`AbortError`), 잘못된 JSON |
| | `health.spec.js` | `getHealth`: 성공, 경로, 오류 응답, 네트워크 오류 |
| | `client.spec.js` | `ApiError`(상태, 코드, 문구), `204`, 401 핸들러와 `skipAuthRedirect`, 요청 본문(비밀번호)이 오류와 로그에 없음 |
| | `contract.spec.js` | api 계층(인증, 관리자, LLM 포함)이 호출하는 경로와 메서드가 `contracts/openapi.json`에 있는지, 키가 URL에 없고 비어 있으면 `api_key`를 보내지 않는지 |
| `src/stores/__tests__/` | `auth.spec.js` | 로그인 상태 복원(네트워크 오류는 비로그인이 아님), 로그인·로그아웃, 세션 만료, 브라우저 저장소 미사용 |
| `src/router/__tests__/` | `guard.spec.js` | 접근 가드(로그인, 관리자, 비밀번호 변경 강제), 오픈 리다이렉트 차단 |
| `src/lib/__tests__/` | `providers.spec.js` | provider 요구로 입력칸 결정(provider id로 분기하지 않음) |
| `src/__tests__/` | `App.spec.js` | 내비게이션(로그인 상태·역할별), 로그아웃 |
| `src/composables/__tests__/` | `useChat.spec.js` | 대화 상태: 토큰 이어 붙이기, `conversation_id` 유지, 오류와 재시도, 중단, 초기화, 오류 원인별 안내 |
| `src/components/__tests__/` | `ApiStatus.spec.js` | 백엔드 상태 표시 (조회 중, 정상, 오류) |
| `src/components/chat/__tests__/` | `ChatInput.spec.js` | Enter와 Shift+Enter, 공백 차단, IME 조합 중 전송 방지, 중단 버튼 |
| | `ChatMessage.spec.js` | 역할별 표시, 생성 중 표시, 오류와 다시 시도, 설정 링크, HTML 비해석 |
| | `ChatSources.spec.js` | 참고 문서 표시, 빈 목록이면 렌더링 안 함 |
| `src/views/__tests__/` | `ChatView.spec.js` | 화면 통합: 스트림 반영, 새 대화, 언마운트와 화면 이동 시 중단, 로그아웃 뒤 이전 대화가 남지 않음, 실제 라우터와 가드 |
| | `LoginView.spec.js` | 로그인 입력·실패 안내(아이디와 비밀번호를 구분하지 않음), 복귀 경로, 만료 안내 |
| | `PasswordView.spec.js` | 비밀번호 변경 검증, 강제 변경, 입력값이 화면·저장소에 남지 않음 |
| | `SettingsView.spec.js` | provider별 입력칸, 모델 불러오기와 직접 입력, 저장·삭제, 키 유지와 비노출 |
| | `AdminView.spec.js` | 계정 목록, 생성, 비활성화 확인, 비밀번호 초기화, 삭제 동작 없음 |

## 5. 알아 둘 동작

### 서버 없이 동작하는 방식

- 서버 통신은 테스트 안에서 `vi.stubGlobal('fetch', ...)`로 가짜 응답을 주거나, `vi.mock('@/api/chat')`, `vi.mock('@/api/auth')`, `vi.mock('@/api/llm')`, `vi.mock('@/api/admin')`처럼 api 모듈을 통째로 대체합니다.
- 로그인 상태가 필요한 화면 테스트는 `createPinia()`를 테스트마다 새로 만들고 `getMe`(또는 `login`) 가짜 응답으로 사용자를 정합니다. 실제 라우터와 가드가 필요하면 `createAppRouter(createMemoryHistory())`를 씁니다.
- 라우트 화면은 지연 로딩이라 이동이 끝날 때까지 비동기로 진행됩니다. 고정 시간을 기다리지 말고 `router.afterEach`나 `vi.waitFor`로 이동 완료를 조건으로 기다리세요(고정 대기는 간헐적으로 실패합니다).
- SSE 응답은 실제 `ReadableStream`에 바이트를 넣어 흉내 냅니다. 그래서 청크 경계에서 잘리는 상황도 재현할 수 있습니다.
- 실행 환경은 `jsdom`입니다. 브라우저를 띄우지 않고 DOM을 흉내 냅니다.

### 계약 테스트는 저장소 루트의 파일을 읽습니다

`contract.spec.js`는 `contracts/openapi.json`에 api 계층이 호출하는 경로와 메서드(`health`, `chat`, `auth`, `admin`, `llm`)가 정의되어 있는지 확인합니다.
api 계층에 계약에 없는 경로를 호출하는 함수를 추가하면 이 테스트가 실패합니다.
백엔드 API를 바꿨다면 먼저 계약을 갱신해야 합니다.

```bash
cd apiserver
uv run python scripts/export_openapi.py   # contracts/openapi.json 갱신
```

### 새 테스트를 추가할 때

- 검증할 코드와 같은 위치의 `__tests__/` 폴더에 `이름.spec.js`로 만듭니다. 별도 등록은 필요 없습니다.
- 소스에서 `@`는 `src/`를 가리킵니다. 예: `import { streamChat } from '@/api/chat'`
- 컴포넌트와 뷰에서 `fetch`나 `EventSource`를 직접 호출하지 않습니다. HTTP 호출은 `src/api/` 안에만 둡니다.
- `e2e/` 폴더는 테스트 대상에서 제외되도록 설정되어 있습니다.

## 6. 문제 해결

| 증상 | 원인과 해결 |
|---|---|
| 명령이 끝나지 않고 계속 대기함 | 감시 모드입니다. `q`로 종료하고, 다음부터는 `-- --run`을 붙이세요. |
| `vitest: command not found` 또는 모듈을 찾지 못함 | `testui/`에서 `npm install`을 먼저 실행하세요. |
| `No test files found` | 실행 위치가 `testui/`가 아니거나 경로 필터가 틀렸습니다. |
| `contract.spec.js`가 `ENOENT`로 실패 | 저장소 루트에 `contracts/openapi.json`이 없습니다. 위 export 명령으로 만드세요. |
| `contract.spec.js`의 계약 항목이 실패 | api 계층이 계약에 없는 경로를 호출합니다. 백엔드를 먼저 바꾸고 계약을 갱신하세요. |
| Node 버전 경고 | `node --version`이 1절의 범위인지 확인하세요. |
| `lint`가 파일을 수정함 | `lint` 스크립트는 `--fix`를 쓰므로 자동으로 고쳐서 저장합니다. 실행 후 변경된 파일을 확인하세요. |
