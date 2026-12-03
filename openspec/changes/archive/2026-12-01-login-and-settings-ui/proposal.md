# Proposal

## Why

`auth-accounts`로 모든 채팅 API가 로그인을 요구하게 되었지만 `testui`에는 로그인 화면이 없어서, 지금 `/chat` 화면은 요청이 `401`로 거부되어 **의도적으로 동작하지 않는다.** 또 `llm-provider-settings`로 사용자별 LLM 설정과 관리자 계정 관리 API가 갖춰졌지만 브라우저에서 쓸 방법이 `curl`뿐이다. 이 change는 백엔드가 이미 제공하는 기능을 화면으로 연결해 서비스를 다시 쓸 수 있게 만든다.

## What Changes

- **로그인 화면과 세션 상태:** `/login` 화면, 앱 시작 시 `GET /auth/me`로 로그인 상태 복원, 로그아웃, 세션이 만료되어 `401`을 받으면 로그인 화면으로 이동.
- **라우트 가드:** 로그인하지 않으면 보호된 화면(`/chat`, `/settings`, `/admin`)에 들어갈 수 없고 `/login`으로 보낸다. 관리자 화면은 관리자만 열 수 있다.
- **비밀번호 변경 강제 화면:** `must_change_password`인 계정은 비밀번호를 바꿀 때까지 다른 화면으로 갈 수 없다. 같은 화면은 자발적 비밀번호 변경에도 쓴다.
- **LLM 설정 화면(`/settings`):** provider 선택 -> 키/주소 입력 -> 모델 선택 순서로 진행한다. `GET /llm/providers`가 알려 주는 요구(`api_key`, `base_url`)로 입력칸을 그리고, `POST /llm/models`로 모델 목록을 조회하며, `custom`은 목록이 비면 모델 이름을 직접 입력한다. 현재 설정은 마스킹된 키와 함께 보여 주고 삭제할 수 있다.
- **관리자 화면(`/admin`):** 계정 목록, 생성, 비활성화와 재활성화, 비밀번호 초기화.
- **채팅 화면의 오류 안내 보강:** 스트림 `error` 이벤트의 `llm_auth_error`는 "설정에서 키를 확인하라"는 안내와 설정 화면 링크로, 시간 초과와 연결 실패(`llm_error`의 서버 메시지)는 서버 메시지 그대로 보여 준다. 채팅 시작 전 `409 llm_settings_unusable`은 설정을 다시 저장하라는 안내로 보여 준다.
- **API 호출 계층:** `fetch`가 세션 쿠키를 보내고(`credentials: 'same-origin'`), 오류 응답의 본문(`detail.code`, `detail.message`)을 읽는 공통 처리를 추가한다. HTTP 호출은 `src/api/` 안에만 둔다.
- 백엔드는 바꾸지 않는다. 필요한 API는 모두 있고 `contracts/openapi.json`이 그 근거다.

## Capabilities

### New Capabilities
- `auth-ui`: 로그인, 로그아웃, 세션 복원과 만료 처리, 라우트 가드, 비밀번호 변경(강제 포함) 화면.
- `llm-settings-ui`: provider -> 키/주소 -> 모델 순서의 LLM 설정 화면, 모델 목록 조회와 직접 입력, 설정 조회와 삭제.
- `admin-ui`: 관리자의 계정 목록, 생성, 비활성화와 재활성화, 비밀번호 초기화 화면.

### Modified Capabilities
- `chat-ui`: 채팅 화면이 로그인 상태에서만 열리고, 로그인과 설정과 관련된 오류(`401`, `409`, `llm_auth_error`)를 사용자가 고칠 수 있는 안내로 보여 준다.

## Impact

- 코드: `testui/src/`만 바뀐다(`api/`, `router/`, `stores/` 또는 `composables/`, `views/`, `components/`, `App.vue`). `apiserver`와 `contracts/openapi.json`은 바꾸지 않는다.
- 의존성: 추가하지 않는다. 이미 있는 Vue 3, Pinia, Vue Router를 쓴다.
- 규칙(변경 없음): JavaScript만 쓰고 TypeScript 금지, 백엔드와는 `/api` 상대 경로로만 통신, `v-html` 금지, HTTP 호출은 `src/api/` 안에만 둔다.
- 테스트: `testui` 단위 테스트가 늘어난다. 계약 테스트(`contract.spec.js`)가 새 API 호출 함수의 경로와 메서드가 계약에 있는지 검사하도록 확장된다.
- 동작 변화: 로그인하지 않은 채 `/chat`을 열면 `/login`으로 이동한다. 이 change가 끝나야 `testui`의 `/chat`이 다시 동작한다.
- 범위 밖: 회원가입(공개 가입 없음), 비밀번호 찾기, 계정 삭제(API 없음), 대화 이력 영속화, 사용자별 사용량 한도, 다국어.
