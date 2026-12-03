# Design

## Context

동기와 범위는 `proposal.md`를, 요구사항은 `specs/user-auth`, `specs/account-admin`과 수정되는 `specs/rag-chat`, `specs/api-health`, `specs/api-contract`를 참고한다.

현재 상태 (코드에서 확인한 사실):

- `create_app(settings)`가 앱을 만들고, `ChatService`를 `app.state.chat_service`에 둔다. `ChatService`는 생성자에서 `retriever`와 `llm`을 받아 LangGraph 그래프를 만든다.
- 모든 상태가 메모리에 있다. 대화 이력은 LangGraph `InMemorySaver`가 `thread_id`(= `conversation_id`)로 보관한다. **DB도, 사용자도, 인증도 없다.**
- `ChatService.stream(question, conversation_id)`는 `conversation_id`를 그대로 `thread_id`로 쓴다. 따라서 id만 알면 누구나 그 대화를 읽고 이어 갈 수 있다.
- `Settings`(pydantic-settings)가 `.env`와 환경변수에서 값을 읽고, `SecretStr`로 키를 가린다. 잘못된 값은 `create_app` 시점에 `ValueError`로 기동이 실패한다.
- 계약 생성은 `build_contract_app()`이 `Settings(_env_file=None, llm_provider="fake")`로 앱을 만들어 환경을 격리한다. 이 앱이 DB를 만들면 계약 생성과 테스트가 파일을 건드리게 된다(아래 결정 1에서 다룬다).
- 테스트는 `TestClient`로 인프로세스 호출하고, `conftest.py`가 루프백 외 네트워크를 막는다.
- 이 저장소는 git이 없다고 가정한 작업 방식을 쓰고 있고, 개발 호스트는 Windows다.

## Goals / Non-Goals

**Goals:**

- 사용자를 구분하고, 인증 없이는 채팅 API를 쓸 수 없게 한다.
- 대화를 사용자에게 묶어 다른 사용자가 접근하지 못하게 한다.
- 이후 change(provider 설정, UI)가 얹힐 수 있는 계정, 세션, 권한의 경계를 만든다.
- 기존 테스트 구조(인프로세스, 네트워크 차단, 환경 격리)를 유지한다.

**Non-Goals:**

- provider와 키 저장. 다만 이후 `user_id`로 사용자별 설정을 붙일 수 있도록 사용자 식별자를 안정적으로 둔다.
- 대화 이력의 영속화. 소유권 기록도 이력과 같은 수명(메모리)이다.
- 다중 서버 인스턴스. 세션은 서버 한 개를 전제한다.

## Decisions

### 1. 저장소: 표준 라이브러리 `sqlite3`, 저장 접근은 한 모듈로 모은다

```
apiserver/src/apiserver/
+-- auth/
|   +-- db.py          연결, 스키마 생성, 트랜잭션 (sqlite3만 아는 곳)
|   +-- models.py      User, Session 데이터 클래스
|   +-- repository.py  users/sessions 읽기/쓰기 (SQL은 여기에만)
|   +-- passwords.py   해시/검증/정책
|   +-- service.py     로그인, 잠금, 세션, 비밀번호 변경 규칙
|   +-- bootstrap.py   기동 시 첫 관리자 등록
|   +-- deps.py        FastAPI 의존성 (현재 사용자, 역할)
+-- api/v1/auth.py     /auth/*
+-- api/v1/admin.py    /admin/*
```

- ORM(SQLAlchemy)을 쓰지 않고 표준 라이브러리 `sqlite3`로 직접 쓴다. 테이블이 두 개(`users`, `sessions`)뿐이고 의존성을 늘리지 않기 위함이다. SQL은 `repository.py`에만 둔다. 나중에 PostgreSQL로 옮길 때 이 한 곳과 `db.py`만 바꾸면 되도록 하려는 경계다.
- DB 경로는 설정 `DATABASE_PATH`로 받고 기본값은 `apiserver/data/app.db`다. `data/`는 `.gitignore`에 넣는다.
- 요청 처리는 동기 `sqlite3`를 쓰되, 짧은 쿼리만 하므로 라우트를 일반 `def`로 두어 FastAPI 스레드풀에서 실행한다. 스트리밍 엔드포인트의 이벤트 루프를 막지 않는다. 연결은 요청마다 만들고 `check_same_thread`에 의존하지 않는다.
- `PRAGMA journal_mode=WAL`과 `foreign_keys=ON`을 켠다.
- **계약 생성과 테스트는 DB 파일을 만들지 않는다.** `create_app(settings)`가 `database_path=":memory:"`를 받으면 메모리 DB를 쓴다. `build_contract_app()`은 이 값으로 고정한다. 테스트도 기본은 메모리 DB다. 파일 DB 동작(재시작 후 유지)만 `tmp_path`로 따로 검증한다.
- 대안: SQLAlchemy. 마이그레이션 도구와 모델을 얻지만 이 규모에는 과하다. 필요해지면 `repository.py` 뒤에서 교체한다.
- 대안: 계정을 JSON 파일에 저장. 동시 쓰기와 원자성을 직접 풀어야 해서 SQLite가 더 단순하고 안전하다.

스키마(요약):

```
users
  id                    INTEGER PK
  username              TEXT   UNIQUE COLLATE NOCASE   (대소문자 무시 중복 방지)
  password_hash         TEXT
  role                  TEXT   CHECK in ('admin','user')
  is_active             INTEGER
  must_change_password  INTEGER
  failed_attempts       INTEGER
  locked_until          INTEGER NULL   (epoch seconds)
  created_at            INTEGER

sessions
  token_hash            TEXT   PK       (세션 토큰의 해시. 원문은 저장하지 않음)
  user_id               INTEGER FK -> users.id ON DELETE CASCADE
  created_at            INTEGER
  last_seen_at          INTEGER
```

스키마 버전은 `PRAGMA user_version`으로 관리한다. 기동 시 버전이 0이면 스키마를 만들고 1로 올린다. 마이그레이션 도구는 도입하지 않고, 이후 스키마 변경이 생기면 `user_version`을 기준으로 단계별 스크립트를 추가한다.

### 2. 세션: 서버 저장 불투명 토큰 + httpOnly 쿠키

- 로그인 성공 시 `secrets.token_urlsafe(32)`로 토큰을 만들고, **해시(SHA-256)만 DB에 저장**한다. DB가 유출돼도 토큰으로 바로 로그인할 수 없다. 토큰 자체는 충분히 무작위라 느린 해시가 필요 없다.
- 쿠키는 `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure`는 설정(`SESSION_COOKIE_SECURE`, 기본 꺼짐: 로컬 HTTP 개발용)으로 켠다. 쿠키 값에 만료 시각은 두지 않고 서버가 `last_seen_at`으로 판단한다. 요청마다 `last_seen_at`을 갱신한다(슬라이딩 만료). 쓰기를 줄이려고 마지막 갱신으로부터 60초 이내면 건너뛴다.
- 요청마다 세션을 DB에서 읽으므로 **비활성화, 비밀번호 변경, 초기화가 즉시 적용된다.** 세션을 삭제하거나 `is_active`를 확인하면 끝이라서, 토큰 폐기 목록 같은 별도 장치가 필요 없다.
- 대안: 서명된 JWT. DB 조회가 없어 빠르지만, 비활성화와 로그아웃이 즉시 반영되지 않는다. 이 change의 요구사항("비활성화 즉시 세션 무효")과 맞지 않는다.
- 대안: `Authorization` 헤더에 토큰을 두고 `localStorage`에 저장. JavaScript가 토큰을 읽을 수 있어 XSS 한 번에 탈취된다. `testui`가 `fetch`로 SSE를 읽는 구조여도 쿠키는 `credentials` 기본값(같은 출처)으로 자동 전송되므로 쿠키가 더 단순하다. Vite 프록시를 거치는 같은 출처 요청이라 CORS 설정도 필요 없다.

### 3. CSRF: `SameSite=Lax` + 상태 변경 요청의 Origin 검사

쿠키 인증을 쓰면 다른 사이트가 사용자의 브라우저로 요청을 보내게 하는 CSRF를 막아야 한다.

- `SameSite=Lax`는 다른 사이트에서 시작한 `POST`에 쿠키를 보내지 않는다. 이것이 1차 방어다.
- 추가로, 상태를 바꾸는 메서드(`POST`, `PUT`, `PATCH`, `DELETE`)에서 `Origin` 헤더가 있으면 허용 목록(설정 `ALLOWED_ORIGINS`, 기본은 `http://localhost:5173`)에 있는지 검사하고, 아니면 403으로 거부한다. `Origin`이 아예 없는 요청(`curl`, 테스트 클라이언트)은 브라우저의 CSRF 위협 모델에 해당하지 않으므로 허용한다.
- 로그인 요청도 이 검사를 받는다(로그인 CSRF 방지).
- 대안: CSRF 토큰(이중 제출 쿠키). 가장 강하지만 토큰 발급과 프런트 처리까지 늘어난다. 이 서비스는 같은 출처 프록시 뒤에 있고 `SameSite=Lax` 쿠키를 쓰므로, Origin 검사로 충분하다고 판단했다. 배포 구성이 크로스 사이트로 바뀌면 다시 평가한다.

### 4. 비밀번호 해시: argon2id (`argon2-cffi`)

- `argon2-cffi`의 `PasswordHasher` 기본값(argon2id)을 쓴다. 솔트는 라이브러리가 해시 문자열에 포함해 생성하므로, 같은 비밀번호도 계정마다 저장 값이 다르다(스펙의 시나리오).
- 로그인 성공 시 `check_needs_rehash`로 파라미터가 낮아졌는지 보고 필요하면 재해시한다.
- 존재하지 않는 아이디로 로그인할 때도 **가짜 해시에 대해 검증을 한 번 수행**해, 응답 시간으로 아이디 존재 여부를 알아내기 어렵게 한다(스펙의 "구분할 수 없는 동일한 오류").
- 테스트에서는 argon2 비용이 느리므로 `Settings`의 해시 파라미터를 낮출 수 있게 둔다(테스트 전용 설정, 프로덕션 기본값은 라이브러리 기본). 이 값은 계약과 로그에 나오지 않는다.
- 대안: bcrypt/scrypt(표준 라이브러리). bcrypt는 72바이트 제한이 있고, scrypt는 파라미터 관리가 번거롭다. argon2id가 현재 권장 기본이다.
- 대안: 해시 라이브러리 없이 `hashlib.pbkdf2_hmac`. 의존성은 없지만 반복 횟수 관리와 포맷 설계를 직접 해야 해서 실수 여지가 크다. 새 의존성 하나로 이 위험을 없애는 편이 낫다.

### 5. 로그인 실패 잠금: 계정 단위 카운터를 DB에 둔다

- `failed_attempts`와 `locked_until`을 `users`에 둔다. 서버 재시작에도 유지된다.
- 실패하면 `failed_attempts`를 올리고, 임계값(기본 5)에 도달하면 `locked_until = now + 15분`으로 둔다. 성공하면 0으로 되돌린다. 비밀번호 초기화도 둘 다 풀어 준다.
- 잠긴 계정은 **올바른 비밀번호여도** 429와 `Retry-After`를 반환한다. 잠금 중에도 비밀번호 검증은 하지 않아, 잠금이 추측 시도를 막는 역할을 한다.
- 존재하지 않는 아이디는 카운터를 둘 곳이 없다. 이 경우 잠금 대신 동일한 401을 반환한다. 존재하는 계정과 응답이 달라지는 부분은 잠금 응답(429)뿐인데, 이는 5번 연속 틀려야 나타나므로 아이디 열거에 쓰기 어렵다고 판단한다.
- 대안: IP 기준 제한. 프록시 뒤에서는 클라이언트 IP를 믿기 어렵고 NAT 환경에서 정상 사용자가 함께 막힌다. 이번에는 계정 기준만 둔다. 한 공격자가 여러 계정을 돌며 시도하는 경우는 이 change의 범위 밖이다.
- 위험: 공격자가 일부러 틀려서 다른 사용자를 15분간 잠글 수 있다(계정 잠금 DoS). 관리자 초기화로 해제할 수 있고, 잠금이 임시라는 점을 수용한다.

### 6. 첫 관리자 등록: 기동 시 한 번, `create_app` 안에서

`bootstrap_admin(settings, repository)`를 `create_app` 안에서 DB 초기화 직후 호출한다.

```
기동
  DB 열기 + 스키마 확인
     |
     v
  관리자(role=admin)가 1명 이상?
     |-- 예 --> 환경변수 무시, 종료
     |-- 아니오
           |
           v
        ADMIN_USERNAME/PASSWORD 둘 다 있고 비밀번호 정책 통과?
           |-- 아니오 --> ValueError(어떤 변수가 문제인지) --> 기동 실패
           |-- 예 --> 관리자 생성(must_change_password=1)
```

- "관리자가 있는가"는 `is_active`와 무관하게 `role='admin'` 행이 있는지로 본다. 모든 관리자가 비활성화된 상태에서 환경변수로 새 관리자가 생기면, 환경변수가 우회로가 된다. 마지막 활성 관리자는 비활성화할 수 없게 막아 두었으므로(스펙) 이 상태는 정상 경로로는 생기지 않는다.
- 이 시점에 실패하면 `Settings` 검증과 같은 방식(`ValueError`)으로 기동이 중단되어 "기동 시점에 잘못된 설정을 거부"한다는 기존 원칙과 일관된다.
- `ADMIN_PASSWORD`는 `SecretStr`로 받는다. 오류 메시지에는 변수 이름과 최소 길이만 쓴다.
- 대안: CLI 명령으로 생성. 비밀번호가 설정 파일에 남지 않는 장점이 있었지만, 사용자가 환경변수 방식을 선택했다. 대신 "한 번만 사용", "첫 로그인 시 변경 강제"로 노출 기간을 줄인다.

### 7. 인증 의존성과 접근 규칙

FastAPI 의존성으로 계층을 나눈다.

```
get_current_user        쿠키 -> 세션 확인 -> 활성 사용자     (401)
   |
   +-- require_password_changed   must_change_password면 403(password_change_required)
   |       |
   |       +-- chat, (이후 설정 API)
   |
   +-- require_admin              role != admin이면 403
           |
           +-- /admin/*
```

- `auth/me`, `auth/logout`, `auth/password`는 `get_current_user`만 쓰고 `require_password_changed`는 쓰지 않는다. 그래서 변경이 필요한 계정도 비밀번호를 바꿀 수 있다.
- `/admin/*`도 `require_password_changed`를 함께 요구한다. 임시 비밀번호 상태의 관리자가 계정을 관리할 수 없게 하려는 의도다.
- **기본이 거부**가 되도록 인증을 라우터 단위로 붙인다. `health`와 `auth/login` 라우터만 인증 없이 두고, 나머지는 라우터에 의존성을 달아 새 엔드포인트가 실수로 열리지 않게 한다. 테스트에 "모든 라우트를 순회해 `health`, `login` 외에는 인증 없이 401"인지 확인하는 항목을 둔다.
- 오류 본문은 `{"detail": {"code": "...", "message": "..."}}` 형태로 통일해 프런트가 코드로 분기할 수 있게 한다(`unauthorized`, `forbidden`, `password_change_required`, `account_locked`).

### 8. 대화 소유권: 소유 맵 + 서버가 만든 `thread_id`

LangGraph 체크포인터에는 사용자 개념이 없다. 소유권을 그래프 안에 넣지 않고 `ChatService` 바깥에서 지킨다.

- `ChatService`가 `conversation_id -> user_id` 맵(`dict`)을 가진다. 이력과 같은 수명(메모리)이다.
- `stream(question, conversation_id, user_id)`는 다음 순서로 동작한다.
  1. `conversation_id`가 없으면 새로 만들고 소유자를 `user_id`로 기록한다.
  2. 있으면 맵을 확인한다. 기록이 없거나 소유자가 다르면 **같은 방식으로 `ConversationNotFound`를 낸다**(존재 여부를 숨긴다). API는 이를 404로 바꾼다.
  3. 소유자가 맞으면 이어 간다.
- 스트림을 **시작하기 전에** 소유권을 검사해, 거부될 때 `text/event-stream`이 아니라 일반 JSON 404가 나가게 한다. 지금은 `stream()`이 첫 이벤트로 `start`를 내보내는 비동기 제너레이터라서, 검사를 제너레이터 밖(엔드포인트에서 스트림 생성 전)으로 꺼내야 한다.
- 클라이언트가 임의의 `conversation_id`를 처음 쓰는 경우(`c1`을 직접 지정)는 현재 허용되어 있다. 이때 다른 사용자가 이미 쓰는 id와 충돌하면 안 되므로, 맵에 없는 id를 **처음 쓴 사용자가 소유**하게 하고 이후에는 소유자만 쓸 수 있게 한다. 이 경우 다른 사용자가 먼저 id를 선점해 버리는 문제가 있지만, id는 이미 서버가 `uuid4`로 만들 수 있고 사용자가 지정한 값에 의미를 두지 않으므로 수용한다.
- 내부적으로는 `thread_id`를 `f"{user_id}:{conversation_id}"`로 만든다. 소유 맵이 뚫려도 다른 사용자의 이력이 같은 스레드로 섞이지 않게 하는 이중 방어다. 클라이언트에는 `conversation_id`만 노출한다.
- 대안: LangGraph 체크포인트 메타데이터에 `user_id`를 저장하고 필터링. 영속 체크포인터로 갈 때는 맞는 방향이지만, 지금은 인메모리라 소유 맵이 훨씬 단순하다. 대화를 영속화하는 후속 change에서 소유 정보도 DB로 옮긴다.

### 9. 채팅 API 변경과 계약

- `chat_stream`은 `Depends(require_password_changed)`로 현재 사용자를 받아 `user_id`를 서비스에 넘긴다.
- 인증이 필요한 라우터는 OpenAPI에 `securitySchemes`(`apiKey`, `in: cookie`, 이름은 쿠키 이름)를 선언하고 `security`를 적용한다. `health`와 `login`에는 `security: []`를 명시해 인증이 없음을 계약에 남긴다. 각 operation의 `responses`에 `401`, 필요하면 `403`을 `responses=`로 선언한다.
- 모든 새 operation에 `operation_id`를 명시한다: `login`, `logout`, `get_me`, `change_password`, `list_users`, `create_user`, `set_user_active`, `reset_user_password`.
- 요청과 응답 모델에 비밀번호 필드는 `SecretStr`/쓰기 전용으로 두어 계약에 예시 값이 나오지 않게 한다.

### 10. 설정과 환경변수

`Settings`에 항목을 추가한다.

| 변수 | 기본값 | 설명 |
|---|---|---|
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | 없음 | 관리자가 없을 때만 사용 |
| `DATABASE_PATH` | `apiserver/data/app.db` | `:memory:` 허용 |
| `SESSION_IDLE_MINUTES` | 480 | 유휴 만료 |
| `SESSION_COOKIE_NAME` | `session` | |
| `SESSION_COOKIE_SECURE` | false | HTTPS 배포에서 true |
| `LOGIN_MAX_ATTEMPTS` | 5 | |
| `LOGIN_LOCK_MINUTES` | 15 | |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | CSRF Origin 검사 |

- 모든 비밀값은 `SecretStr`다. `.env.example`에 항목만 넣고 `ADMIN_PASSWORD`는 비워 둔다.
- `build_contract_app()`은 인증 관련 값도 고정해(`database_path=":memory:"`, 관리자 환경변수 없이도 계약만 만들 수 있게) 사용자 환경에 영향받지 않게 한다. 계약 생성에서는 **관리자 등록을 건너뛴다**(계약 생성 앱은 요청을 처리하지 않으므로 계정이 필요 없다). 이를 위해 `create_app`에 계약 전용 경로(관리자 등록 생략 옵션)를 둔다.

## Risks / Trade-offs

- **[기본 계정 탈취: `ADMIN_PASSWORD`가 환경과 셸 기록에 남음]** → 한 번만 쓰고 이후 무시, 첫 로그인에서 변경 강제, 로그와 응답에 비노출. 운영 문서에 "첫 로그인 후 `.env`에서 `ADMIN_PASSWORD`를 지우라"고 적는다.
- **[DB 파일에 세션 토큰이 평문이면 유출 시 즉시 도용]** → 토큰은 해시로만 저장한다.
- **[비밀번호 정책이 길이 8자 이상으로만 제한됨]** → 사용자가 정한 범위다. 문자 종류나 흔한 비밀번호 검사는 두지 않는다. 그래서 `password123` 같은 약한 비밀번호도 허용된다. 보완책으로 로그인 실패 잠금(5회/15분)과 argon2id가 무차별 대입을 늦춘다. 정책을 나중에 강화하려면 `user-auth` 스펙의 요구사항을 바꾸는 별도 change가 필요하다.
- **[계정 잠금 DoS]** → 임시 잠금(15분)이고 관리자 초기화로 해제된다. IP 기반 제한은 범위 밖.
- **[SQLite 동시성]** → WAL 모드와 짧은 트랜잭션. 서버는 단일 인스턴스를 전제한다. 쓰기가 몰리는 규모가 되면 PostgreSQL로 옮기는 후속 change가 필요하다(저장 접근을 `repository.py`로 모아 둔 이유).
- **[인증 도입이 기존 테스트 전체에 영향]** → 테스트용 로그인 헬퍼(픽스처)를 `conftest.py`에 만들어 기존 채팅 테스트가 로그인한 클라이언트를 받게 한다. 기존 검증 내용은 바꾸지 않는다.
- **[소유 맵이 메모리여서 재시작하면 대화와 소유권이 함께 사라짐]** → 이력도 같이 사라지므로 불일치가 생기지 않는다. 영속화 change에서 함께 옮긴다.
- **[사용자 지정 `conversation_id` 선점]** → 서버가 만든 id를 쓰는 것이 정상 경로이고, 지정 id는 허용만 한다. 충돌 시 404로 숨긴다.
- **[`testui`가 이 change만으로는 동작하지 않음 (BREAKING)]** → proposal에 명시했다. 두 change를 연달아 진행한다. 그 사이 기간에 화면을 쓰려면 개발용으로 `curl`로 로그인한 쿠키가 필요하지만, 브라우저 화면은 `login-and-settings-ui`가 끝나야 복구된다.
- **[argon2가 테스트를 느리게 함]** → 테스트에서는 해시 비용을 낮춘다.
- **[Windows 개발 환경에서 SQLite 파일 잠금]** → 테스트는 기본이 메모리 DB이고, 파일 DB 테스트는 `tmp_path`를 쓰고 연결을 명시적으로 닫는다.

## Migration Plan

- 기존 배포 상태가 없고(로컬 개발 단계) 데이터 이전은 없다. 첫 기동에서 DB 파일과 스키마가 만들어진다.
- 배포 순서: ① `ADMIN_USERNAME`, `ADMIN_PASSWORD`를 설정하고 서버를 기동 ② 관리자로 로그인해 비밀번호 변경 ③ `ADMIN_PASSWORD`를 환경에서 제거 ④ 관리자 API로 사용자 생성.
- 롤백: 이 change는 코드와 `data/app.db`를 추가할 뿐 기존 데이터를 바꾸지 않는다. 롤백은 코드 되돌리기와 DB 파일 삭제로 충분하다. 단, 롤백하면 채팅 API가 다시 인증 없이 열린다는 점을 알고 해야 한다.

## Open Questions

- 세션 쿠키 이름과 `Secure` 기본값은 배포 구성이 정해질 때 조정한다.
