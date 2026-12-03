# Tasks

## 1. 준비: 의존성, 설정, 기준선

- [x] 1.1 현재 기준선을 기록한다: `apiserver`에서 `uv run pytest`가 통과하는지(현재 67개), `contracts/openapi.json`이 코드와 일치하는지 확인하고, 이 저장소에는 git이 없으므로 `apiserver/src`와 `apiserver/tests`를 `apiserver_backup/`(저장소 루트 아래 임시 폴더, 7.4에서 삭제)로 복사한다. 검증: 테스트가 모두 통과하고, 백업 폴더의 파일 수가 원본과 같다.
- [x] 1.2 `apiserver`에 `argon2-cffi`를 추가한다(`uv add argon2-cffi`). 검증: `pyproject.toml`과 `uv.lock`에 반영되고 `uv run python -c "import argon2"`가 성공한다.
- [x] 1.3 `core/config.py`의 `Settings`에 항목을 추가한다: `admin_username`, `admin_password`(`SecretStr`), `database_path`(기본 `apiserver/data/app.db`, `:memory:` 허용), `session_idle_minutes`(480), `session_cookie_name`(`session`), `session_cookie_secure`(false), `login_max_attempts`(5), `login_lock_minutes`(15), `allowed_origins`(`http://localhost:5173`), 테스트용 해시 비용 설정. `test_config.py`에 기본값, 환경변수 읽기, 숫자 범위 검증, `str(settings)`와 `repr`에 `ADMIN_PASSWORD`가 나타나지 않음을 먼저 테스트로 쓴 뒤 구현한다. 검증: `uv run pytest tests/test_config.py`가 통과한다.
- [x] 1.4 `apiserver/.env.example`에 새 환경변수를 추가하고(`ADMIN_PASSWORD`는 비워 둠), `apiserver/.gitignore`에 `data/`를 추가한다. 검증: `.env.example`에 `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `DATABASE_PATH` 항목이 있고 `ADMIN_PASSWORD` 값이 비어 있으며, `.gitignore`에 `data/`가 있다.

## 2. 저장소와 비밀번호

- [x] 2.1 `tests/test_auth_passwords.py`를 먼저 작성한다: (a) 7자는 거부, 8자는 허용(숫자만, 공백 포함 등 문자 종류와 무관), (b) 해시는 원문을 포함하지 않는다, (c) 같은 비밀번호도 해시가 매번 다르다(솔트), (d) 올바른 비밀번호만 검증을 통과한다, (e) 파라미터가 낮은 옛 해시는 `needs_rehash`가 참이다. 검증: 구현 전에는 실패한다.
- [x] 2.2 `auth/passwords.py`를 구현한다(argon2id, 정책 검사, 검증, 재해시 판단, 존재하지 않는 계정용 가짜 해시 검증). 검증: `uv run pytest tests/test_auth_passwords.py`가 통과한다.
- [x] 2.3 `tests/test_auth_db.py`를 먼저 작성한다: (a) 빈 DB에서 스키마가 만들어지고 `user_version`이 1이 된다, (b) 같은 DB를 다시 열어도 스키마가 중복 생성되지 않는다, (c) `username`은 대소문자를 구분하지 않고 중복 불가, (d) `role`은 `admin`, `user`만 허용, (e) 사용자를 지우면 세션도 함께 지워진다(외래 키), (f) `tmp_path`의 파일 DB는 연결을 닫았다 다시 열어도 데이터가 남는다. 검증: 구현 전에는 실패한다.
- [x] 2.4 `auth/db.py`, `auth/models.py`, `auth/repository.py`를 구현한다(WAL, 외래 키, 스키마 생성, users/sessions 읽기와 쓰기, 세션은 토큰 해시로만 저장). SQL은 `repository.py`에만 둔다. 검증: `uv run pytest tests/test_auth_db.py`가 통과하고, `grep -rn "sqlite3" apiserver/src`에 `db.py`와 `repository.py` 외의 결과가 없다.

## 3. 인증 서비스와 로그인 API

- [x] 3.1 `tests/test_auth_service.py`를 먼저 작성한다(메모리 DB, 시간은 주입 가능한 시계로 고정): (a) 올바른 자격 증명이면 세션이 만들어지고 토큰 원문은 DB에 없다, (b) 틀린 비밀번호와 없는 아이디는 같은 오류다, (c) 5회 연속 실패 후 올바른 비밀번호도 잠금 오류다, (d) 4번 실패 후 성공하면 카운터가 0이 된다, (e) 잠금 시간이 지나면 로그인된다, (f) 유휴 시간이 지나면 세션이 만료되고 활동하면 연장된다, (g) 로그아웃하면 세션이 사라진다, (h) 비활성 계정은 로그인할 수 없다, (i) 비밀번호 변경은 현재 비밀번호를 검증하고 다른 세션을 모두 무효화한다. 검증: 구현 전에는 실패한다.
- [x] 3.2 `auth/service.py`를 구현한다(로그인, 잠금, 세션 발급/검증/만료/폐기, 비밀번호 변경). 검증: `uv run pytest tests/test_auth_service.py`가 통과한다.
- [x] 3.3 `tests/test_auth_api.py`를 먼저 작성한다(`TestClient`, 메모리 DB, 테스트용 사용자는 저장소로 직접 만든다): (a) 로그인 성공 시 200과 `HttpOnly` 쿠키, 본문에 토큰과 비밀번호 없음, (b) 실패는 401이고 쿠키 없음, 두 실패의 본문이 같음, (c) `auth/me`는 `username`, `role`, 변경 필요 여부를 돌려주고 해시는 없음, (d) 로그아웃 후 같은 쿠키는 401, (e) 비밀번호 변경은 204, 이전 비밀번호로는 로그인 불가, 7자 새 비밀번호는 422, 틀린 현재 비밀번호는 401, (f) 잠금 시 429와 `Retry-After`, (g) `must_change_password` 계정은 `auth/me`, `auth/password`, `auth/logout` 외에는 403과 `password_change_required`, (h) 위조 쿠키는 401, (i) 실패 로그에 시도한 비밀번호가 없음(`caplog`). 검증: 구현 전에는 실패한다.
- [x] 3.4 `auth/deps.py`(현재 사용자, 비밀번호 변경 확인, 관리자 확인, CSRF Origin 검사)와 `api/v1/auth.py`를 구현하고 `router.py`에 연결한다. 모든 operation에 `operation_id`를 명시하고 오류 본문을 `{"detail": {"code", "message"}}`로 통일한다. 검증: `uv run pytest tests/test_auth_api.py`가 통과한다.
- [x] 3.5 `tests/test_auth_csrf.py`를 먼저 작성한 뒤 구현을 확인한다: (a) 허용 목록에 없는 `Origin`의 `POST`는 403, (b) 허용된 `Origin`은 통과, (c) `Origin`이 없는 요청(테스트 클라이언트)은 통과, (d) `GET`은 검사하지 않음, (e) 로그인 요청도 같은 검사를 받음. 검증: `uv run pytest tests/test_auth_csrf.py`가 통과한다.

## 4. 첫 관리자 등록과 계정 관리 API

- [x] 4.1 `tests/test_auth_bootstrap.py`를 먼저 작성한다: (a) 관리자가 없고 환경변수가 있으면 관리자가 만들어지고 `must_change_password`가 참이다, (b) 그 환경변수로 로그인된다, (c) 관리자가 이미 있으면 환경변수를 무시한다(비밀번호를 바꾼 뒤 재기동해도 바꾼 값으로 로그인, 다른 `ADMIN_USERNAME`이어도 새 계정 없음), (d) 비밀번호가 7자면 기동 실패하고 오류에 변수 이름과 최소 길이만 있고 값은 없다, (e) 관리자도 환경변수도 없으면 기동 실패, (f) 관리자가 있으면 환경변수 없이도 기동, (g) 기동 로그에 비밀번호가 없다. 검증: 구현 전에는 실패한다.
- [x] 4.2 `auth/bootstrap.py`를 구현하고 `main.py`의 `create_app`에서 DB 초기화 직후 호출한다. `create_app`에 계약 생성용 옵션(관리자 등록 생략)을 둔다. 검증: `uv run pytest tests/test_auth_bootstrap.py`가 통과한다.
- [x] 4.3 `tests/test_admin_api.py`를 먼저 작성한다: (a) `user` 역할은 모든 `/admin/*`에서 403, 로그인하지 않으면 401, (b) 목록에 `username`, `role`, 활성 여부, 변경 필요 여부가 있고 해시는 없음, (c) 생성은 201이고 `must_change_password`가 참이며 응답에 비밀번호가 없음, (d) `Alice`와 `alice`는 중복이라 409, (e) 짧은 비밀번호와 잘못된 `role`은 422, (f) 비활성화하면 그 사용자의 기존 세션이 즉시 401이고 로그인도 불가, 재활성화하면 로그인 가능, (g) 자기 자신 비활성화와 마지막 활성 관리자 비활성화는 409, (h) 비밀번호 초기화는 임시 비밀번호로 로그인 가능하고 변경이 필요한 상태가 되며 기존 세션이 무효이고 잠금이 풀림, (i) 계정을 삭제하는 경로가 없음. 검증: 구현 전에는 실패한다.
- [x] 4.4 `api/v1/admin.py`를 구현하고 `router.py`에 연결한다(`list_users`, `create_user`, `set_user_active`, `reset_user_password`, 모두 `operation_id` 명시). 검증: `uv run pytest tests/test_admin_api.py`가 통과한다.

## 5. 채팅 보호와 대화 소유권

- [x] 5.1 `tests/conftest.py`에 로그인 헬퍼 픽스처를 추가한다(메모리 DB 앱, 사용자 직접 생성, 로그인된 `TestClient`를 돌려줌, 해시 비용은 낮춤). 검증: 픽스처를 쓰는 짧은 테스트가 통과하고, 외부 네트워크 차단 픽스처(`block_network`)는 그대로 동작한다.
- [x] 5.2 기존 `test_chat_api.py`, `test_chat_service.py`를 로그인한 클라이언트와 `user_id`를 쓰도록 고친다. 기존 검증 내용(이벤트 순서, 422, 오류 이벤트, 연결 종료)은 바꾸지 않는다. 그리고 다음 새 테스트를 먼저 추가한다: (a) 쿠키 없이 `POST /chat/stream`은 401이고 `text/event-stream`이 아님, (b) 변경 필요 계정은 403, (c) 다른 사용자의 `conversation_id`는 404이고 LLM 입력에 상대 이력이 없음, (d) 다른 사용자의 id와 존재하지 않는 id에 대한 응답이 상태와 본문이 같음, (e) 내 대화는 이어짐, (f) 서로 다른 사용자가 같은 id를 지정해도 이력이 섞이지 않음. 검증: 새 테스트는 구현 전에 실패한다.
- [x] 5.3 `rag/service.py`에 소유 맵과 `user_id`를 추가한다(`thread_id`는 `user_id:conversation_id`, 소유 검사는 스트림 시작 전에 수행, 없는 대화와 남의 대화는 같은 예외). `api/v1/chat.py`가 `require_password_changed`로 사용자를 받아 서비스에 넘기고 예외를 404로 바꾼다. 검증: `uv run pytest tests/test_chat_api.py tests/test_chat_service.py`가 모두 통과한다.
- [x] 5.4 `tests/test_route_protection.py`를 작성한다: 앱의 모든 라우트를 순회해 `GET /api/v1/health`와 `POST /api/v1/auth/login` 외에는 쿠키 없이 401을 돌려주는지 확인한다. 검증: 통과하고, 인증 없는 새 라우트를 임시로 추가하면 이 테스트가 실패하는 것을 확인한 뒤 되돌린다.
- [x] 5.5 `tests/test_health.py`에 세션 쿠키 없이, 그리고 변경이 필요한 계정으로 로그인한 상태에서 health가 200임을 검증하는 항목을 추가한다. 검증: `uv run pytest tests/test_health.py`가 통과한다.

## 6. 계약 갱신

- [x] 6.1 `contract.py`의 `build_contract_app()`을 메모리 DB와 관리자 등록 생략으로 고정하고, 라우터에 `securitySchemes`(쿠키)와 `security`, `401`/`403` 응답, `health`와 `login`의 `security: []`를 선언한다. `tests/test_contract.py`에 (a) 채팅이 인증을 요구하고 `401`이 있음, (b) `/admin/*`의 모든 operation에 `401`과 `403`이 있음, (c) `health`와 `login`에는 인증 요구가 없음, (d) `auth`와 `admin`의 `operationId`가 모두 명시되고 중복이 없음, (e) 환경변수(`ADMIN_PASSWORD` 등)를 바꿔도 계약이 변하지 않고 계약에 비밀값이 없음을 먼저 추가한다. 검증: 새 테스트는 구현 전에 실패한다.
- [x] 6.2 `cd apiserver && uv run python scripts/export_openapi.py`로 `contracts/openapi.json`을 갱신하고 diff를 검토한다. 검증: `uv run pytest tests/test_contract.py`가 통과하고, 계약에 `auth`, `admin` 경로와 `securitySchemes`가 있으며 비밀번호, 토큰 예시 값이 없다.
- [x] 6.3 `testui` 계약 테스트가 깨지지 않았는지 확인한다. 검증: `testui`에서 `npm run test:unit -- --run`이 통과한다(`testui` 코드는 이 change에서 바꾸지 않는다).

## 7. 문서와 통합 확인

- [x] 7.1 루트 `README.md`에 "계정과 로그인" 절을 추가한다: 새 환경변수 표, 첫 관리자 등록 순서(환경변수로 기동, 로그인, 비밀번호 변경, `ADMIN_PASSWORD` 제거), 관리자 API로 계정을 만드는 `curl` 예시(쿠키 저장 `-c`/`-b` 사용), 비밀번호 정책과 잠금 동작, 대화가 사용자에게 묶인다는 점, 이 change만으로는 `testui` `/chat`이 `401`이 된다는 안내. 기존 "RAG 백엔드" 절의 `curl` 예시를 로그인 쿠키를 쓰는 형태로 고친다. 검증: README의 순서를 그대로 따라 하면 로그인하고 채팅이 된다(7.3에서 확인).
- [x] 7.2 `apiserver/tests/README.md`를 갱신한다: 인증 테스트 파일 목록, 로그인 헬퍼 픽스처 사용법, 메모리 DB 기본과 파일 DB 테스트 방법, 해시 비용을 낮추는 테스트 설정. 검증: 문서에 적은 `uv run pytest` 명령으로 새 테스트 파일을 골라 실행해 통과한다.
- [x] 7.3 통합 확인: 서버를 실제로 띄우고(`ADMIN_USERNAME`, `ADMIN_PASSWORD`를 환경변수로 지정, 임시 DB 경로 사용) `curl`로 다음을 확인한다: (a) 로그인 전 `POST /chat/stream`이 401 (b) 환경변수 관리자로 로그인하면 변경 필요 상태이고 채팅이 403 (c) 비밀번호를 바꾸면 채팅이 SSE로 동작 (d) 관리자 API로 `user`를 만들고 그 사용자가 로그인해 채팅 (e) 한 사용자의 `conversation_id`를 다른 사용자가 쓰면 404 (f) 사용자를 비활성화하면 그 쿠키로 즉시 401 (g) 서버를 재시작해도 계정이 남고 `ADMIN_PASSWORD`로 로그인되지 않음. 검증: 각 결과를 직접 확인했다.
- [x] 7.4 최종 확인: `apiserver`에서 `uv run pytest`가 모두 통과하고, `contracts/openapi.json`이 코드와 일치하며(`test_contract_file_matches_app`), `testui`에서 `npm run test:unit -- --run`, `npm run lint`, `npm run build`가 통과한다. 서버를 종료하고 임시 DB와 1.1의 `apiserver_backup/`을 삭제한다. 검증: 각 명령의 통과를 직접 확인했고 임시 파일이 남아 있지 않다.

## Workflow follow-up

- 구현 후 `openspec validate auth-accounts --strict`로 artifact 정합성을 확인한다.
- 리뷰가 끝나면 이 change를 archive해 `user-auth`, `account-admin`을 `openspec/specs/`에 추가하고 `rag-chat`, `api-health`, `api-contract` 수정분을 병합한다.
- 다음 change: `llm-provider-settings`(provider 레지스트리, 사용자별 키 암호화 저장, 모델 조회), 이어서 `login-and-settings-ui`. `testui`의 `/chat`은 후자가 끝나야 다시 동작한다.
