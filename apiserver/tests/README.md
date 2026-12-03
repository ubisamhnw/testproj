# apiserver 테스트 가이드

`apiserver`의 자동 테스트(pytest)를 준비하고 실행하는 방법을 설명합니다.
서버를 띄우지 않아도, API 키가 없어도, 인터넷이 없어도 모두 실행됩니다.

## 한눈에 보기

| 항목 | 내용 |
|---|---|
| 테스트 도구 | pytest 9, httpx (FastAPI `TestClient`) |
| 테스트 위치 | `apiserver/tests/` (이 폴더) |
| **실행 위치** | **`apiserver/` 디렉터리** (저장소 루트가 아님) |
| 실행 명령 | `uv run pytest` |
| 설정 | `apiserver/pyproject.toml`의 `[tool.pytest.ini_options]` (`testpaths = ["tests"]`) |
| 필요한 서버 | 없음 |
| 필요한 API 키 | 없음 (`fake` LLM 제공자 사용) |
| 필요한 네트워크 | 없음 (외부 연결은 자동으로 차단됨) |

## 1. 사전 준비

- [uv](https://docs.astral.sh/uv/) 설치. Python 3.12가 없으면 uv가 내려받습니다.
- 저장소 전체를 받은 상태여야 합니다. 계약 테스트가 저장소 루트의 `contracts/openapi.json`을 읽기 때문에, `apiserver/`만 따로 복사하면 일부 테스트가 실패합니다.

```
testproj/
+-- apiserver/        <-- 여기서 실행
|   +-- tests/        <-- 이 폴더
+-- contracts/
    +-- openapi.json  <-- test_contract.py가 읽는 파일
```

## 2. 환경 만들기

처음 한 번, 그리고 `pyproject.toml`이나 `uv.lock`이 바뀐 뒤에 실행합니다.

```bash
cd apiserver
uv sync
```

`uv sync`는 Python 3.12 가상환경(`apiserver/.venv`)을 만들고 테스트 도구(`pytest`, `httpx`)를 포함한 개발 의존성까지 설치합니다.
가상환경을 직접 활성화할 필요는 없습니다. 아래 명령은 모두 `uv run`을 앞에 붙여 실행합니다.

## 3. 실행하기

모든 명령은 `apiserver/` 디렉터리에서 실행합니다.

```bash
cd apiserver

uv run pytest                                  # 전체 테스트
uv run pytest -q                               # 요약만 짧게
uv run pytest -v                               # 테스트 이름까지 자세히
uv run pytest tests/test_chat_api.py           # 파일 하나만
uv run pytest tests/test_config.py::test_defaults_to_fake_provider   # 테스트 하나만
uv run pytest -k "contract"                    # 이름에 contract가 들어간 테스트만
uv run pytest -x                               # 처음 실패에서 멈춤
uv run pytest --lf                             # 지난번에 실패한 테스트만 다시
```

정상이라면 마지막 줄이 다음과 같이 끝납니다. 개수는 테스트를 추가하면 달라집니다.

```
436 passed in 9.21s
```

## 4. 테스트 구성

| 파일 | 무엇을 검증하는가 |
|---|---|
| `test_health.py` | `GET /api/v1/health` 응답. 세션 쿠키 없이, 비밀번호 변경이 필요한 계정으로도 200 |
| `test_chat_api.py` | `POST /api/v1/chat/stream`의 SSE 이벤트 순서, 요청 검증(422), 오류 이벤트, 연결 종료, 로그인 요구(401/403), **대화 소유권**(다른 사용자의 `conversation_id`는 404) |
| `test_chat_service.py` | 대화 이력 유지와 대화별 분리, 스트림 중 오류 처리 |
| `test_auth_passwords.py` | 비밀번호 정책(8자 이상만), argon2id 해시, 솔트, 재해시 |
| `test_auth_db.py` | SQLite 스키마 생성과 버전, 대소문자 무시 중복 차단, 세션은 토큰 해시만 저장, 파일 DB 유지 |
| `test_auth_service.py` | 로그인, 5회 실패 잠금과 해제, 세션 유휴 만료와 연장, 비밀번호 변경 시 다른 세션 무효화 (시계를 고정해 날짜 계산을 검증) |
| `test_auth_api.py` | `/auth/*` HTTP 동작: 쿠키 속성, 실패 응답 동일성, 429, 비밀번호 변경 강제, 로그에 비밀번호 없음 |
| `test_auth_csrf.py` | 상태 변경 요청의 `Origin` 허용 목록 검사 |
| `test_auth_bootstrap.py` | 환경변수 첫 관리자 등록: 한 번만 사용, 재시작해도 비밀번호 유지, 잘못된 설정은 기동 거부 |
| `test_admin_api.py` | `/admin/*`: 관리자 전용, 생성/비활성화/초기화, 자기 자신과 마지막 관리자 보호, 삭제 경로 없음 |
| `test_route_protection.py` | 모든 라우트를 순회해 `health`와 `login` 외에는 로그인 없이 401인지 (라우트를 추가하고 인증을 잊으면 실패) |
| `test_conftest_helpers.py` | 아래 픽스처가 제대로 동작하는지 |
| `test_graph.py` | LangGraph 흐름 (`retrieve` -> `generate`) |
| `test_retriever.py` | 인메모리 문서 검색 |
| `test_llm.py` | `fake` 제공자의 결정성, 제공자 선택 |
| `test_config.py` | 환경변수 기반 LLM 설정, 잘못된 설정 거부, API 키와 마스터 키 가림, 타임아웃과 허용 호스트 파싱, `.env.example` |
| `test_llm_crypto.py` | Fernet 암호화·복호화, 마스터 키 검증(오류에 키 값 없음), 마스킹 |
| `test_llm_startup.py` | 마스터 키가 없거나 틀리면 기동 거부, 실패 시 DB 연결 닫기 |
| `test_llm_registry.py` | provider 4개와 각 요구, 서버 기본 `LLM_*` 검증(`custom` 안내 포함) |
| `test_llm_url_policy.py` | `custom` 주소 정책: 사설·루프백 허용, 링크 로컬 등 항상 거부, 허용 호스트, 공인 전용 (가짜 DNS 주입) |
| `test_llm_settings_db.py` | 스키마 버전 1에서 2로 자동 마이그레이션, 사용자당 한 행, 삭제하면 암호문이 파일에 남지 않음 |
| `test_llm_settings_service.py` | 저장·조회·삭제, 키 유지·거부 규칙, 사용자 간 분리 |
| `test_llm_resolver.py` | 설정 없으면 서버 기본 LLM, 있으면 새 LLM, 호출 시점 주소 재검사, 타임아웃·리다이렉트 비허용 |
| `test_llm_errors.py` | `llm_auth_error`·시간 초과·연결 실패 분류, 이벤트와 로그에 키·주소 없음, SDK 예외 변환 |
| `test_llm_models.py` | 모델 목록 조회(원격 성공, 정적 대체, 인증 실패 구분, `custom`은 빈 목록) |
| `test_llm_api.py` | `/llm/*` 5개 엔드포인트, 422 응답에 키가 되풀이되지 않음, 로그에 키 없음, `Origin` 검사 |
| `test_contract.py` | `contracts/openapi.json`이 코드와 일치하는지 (드리프트 검사), `operationId` 규칙, 인증 방식과 401/403 기록, 계약에 비밀값이 없음 |
| `conftest.py` | 공용 설정: 네트워크 차단, async 테스트 설정, 로그인 헬퍼 픽스처 (아래 참조) |

## 5. 알아 둘 동작

### 외부 네트워크는 자동으로 차단됩니다

`conftest.py`의 `block_network` 픽스처가 모든 테스트에 자동 적용되어, 루프백(`127.0.0.1`, `::1`, `localhost`)이 아닌 곳으로의 연결을 `NetworkBlockedError`로 막습니다.
그래서 실수로 실제 LLM 서비스를 호출하는 테스트를 만들어도 비용이 나가거나 키가 쓰이지 않고 바로 실패합니다.

실제 소켓이 꼭 필요한 테스트에만 마커를 붙여 예외로 둡니다.

```python
@pytest.mark.allow_network
def test_something_that_needs_a_real_socket(): ...
```

현재는 이 마커를 쓰는 테스트가 없습니다.

### 로그인해야 쓰는 API 테스트 작성하기

채팅과 관리자 API는 로그인이 필요합니다. `conftest.py`의 픽스처를 쓰면 직접 로그인 코드를 쓰지 않아도 됩니다.

| 픽스처 | 하는 일 |
|---|---|
| `logged_in_client` | `alice`(일반 사용자)로 이미 로그인한 `TestClient`. 앱은 `client.app` |
| `make_app` | 설정을 덮어쓸 수 있는 앱 생성기(`make_app(session_idle_minutes=1)`). 첫 관리자 등록은 건너뜀 |
| `add_user` | `add_user(app, "bob", role="admin", must_change=True)` — 관리자 API 없이 저장소에 직접 사용자를 만들어 테스트를 빠르게 함 |

```python
def test_chat_works(logged_in_client):
    response = logged_in_client.post("/api/v1/chat/stream", json={"question": "안녕"})
    assert response.status_code == 200


def test_two_users(make_app, add_user):
    app = make_app()
    add_user(app, "alice")
    add_user(app, "bob")
    with TestClient(app) as client:
        client.post("/api/v1/auth/login", json={"username": "alice", "password": "correct-password"})
        ...
```

- 기본 비밀번호는 `correct-password`(`conftest.TEST_PASSWORD`)입니다.
- **DB는 기본이 메모리(`:memory:`)** 입니다. 테스트마다 깨끗한 DB로 시작하고 파일을 만들지 않습니다. 재시작 후 데이터가 남는지 등 파일 DB가 필요한 테스트만 `tmp_path`를 쓰고 연결을 명시적으로 닫습니다(`test_auth_db.py`, `test_auth_bootstrap.py` 참고).
- **해시 비용을 낮춰** 빠르게 동작합니다(`password_hash_time_cost=1`, `password_hash_memory_kib=32`; argon2가 허용하는 최소 메모리는 32KiB). 이 설정은 테스트에서만 쓰고 프로덕션 기본값은 argon2 라이브러리 기본값입니다.
- 시간에 따라 달라지는 동작(세션 만료, 잠금 해제)은 실제로 기다리지 않고 `AuthService`에 **가짜 시계**를 주입해 검증합니다(`test_auth_service.py`의 `FakeClock`).
- 로그인 없이 호출하는 새 엔드포인트를 만들면 `test_route_protection.py`가 실패합니다. 의도해서 공개하는 경우에만 그 파일의 `PUBLIC` 목록에 추가하세요.

### API 키와 `.env`는 필요 없고 영향도 없습니다

- 테스트는 `fake` 제공자를 씁니다. 외부 호출 없이 같은 입력에 항상 같은 답을 만듭니다.
- 설정 테스트는 `Settings(_env_file=None)`로 만들어서, 개발 중에 만든 `apiserver/.env`가 결과를 바꾸지 않습니다. `test_config.py`는 `LLM_*` 환경변수도 테스트마다 지웁니다.
- 반대로 셸에 `LLM_PROVIDER`나 `LLM_API_KEY`를 설정해 둔 채 실행해도 계약 테스트는 영향을 받지 않습니다. `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `DATABASE_PATH`도 마찬가지입니다(테스트가 `.env`를 읽지 않고 계약 생성은 메모리 DB를 쓰며 DB 파일을 만들지 않습니다).

### LLM 설정 테스트를 외부 호출 없이 작성하기

- **마스터 키:** `conftest.TEST_MASTER_KEY`가 테스트용 고정 Fernet 키입니다. `make_test_settings()`와 `make_app`이 자동으로 넣습니다. `Settings(...)`를 직접 만들면 `settings_encryption_key=TEST_MASTER_KEY`를 담아 주세요. 없으면 `create_app`이 기동에 실패합니다.
- **가짜 provider:** `app.state.llm_settings`로 설정을 저장하고, `registry._BY_ID`의 `ProviderSpec.build`를 `monkeypatch.setitem`으로 바꾸면 채팅이 지정한 가짜 LLM을 씁니다(`test_chat_api.py`의 `marker_models`).
- **가짜 모델 조회 클라이언트:** `ModelLister`는 `client_factory`를 받습니다. `app.state.model_lister._client_factory`를 바꾸면 `models.list()`가 이름을 돌려주는 대역을 쓸 수 있습니다(`test_llm_api.py`의 `use_models`).
- **가짜 리졸버(DNS):** `BaseUrlPolicy(resolver=...)`에 이름을 주소 목록으로 바꾸는 함수를 주면 실제 DNS를 부르지 않습니다. 테스트 중간에 목록을 바꾸면 "호출 시점 재검사"를 재현합니다(`test_llm_resolver.py`의 `DnsTable`).
- 의도적으로 외부 네트워크로 나가는 테스트는 없습니다. 실수로 나가면 `NetworkBlockedError`로 실패합니다.

```bash
cd apiserver
uv run pytest tests/test_llm_*.py tests/test_llm.py   # LLM 설정 관련만
```

### async 테스트

`async def`로 쓴 테스트에는 anyio 마커가 자동으로 붙고, 이벤트 루프는 `asyncio`로 고정됩니다. 별도 플러그인 설정은 필요 없습니다.

## 6. 계약 테스트가 실패했을 때

`test_contract_file_matches_app`이 실패하면 커밋된 `contracts/openapi.json`이 현재 코드가 만드는 스펙과 다르다는 뜻입니다.
API(엔드포인트, 요청/응답 모델)를 바꾸고 계약 파일을 갱신하지 않았을 때 나타납니다.

```bash
cd apiserver
uv run python scripts/export_openapi.py   # contracts/openapi.json 갱신 (서버 불필요)
uv run pytest                              # 다시 확인
```

갱신한 `contracts/openapi.json`의 diff를 확인하고 코드와 **함께 커밋**하세요. `testui`의 계약 테스트도 이 파일을 읽습니다.

## 7. 문제 해결

| 증상 | 원인과 해결 |
|---|---|
| `uv: command not found` | uv를 설치하세요. |
| `No module named ...` 또는 `pytest`를 찾지 못함 | `apiserver/`에서 `uv sync`를 먼저 실행하세요. |
| `no tests ran` / 테스트가 하나도 수집되지 않음 | 실행 위치가 `apiserver/`가 아닙니다. `cd apiserver` 후 다시 실행하세요. |
| `계약 파일이 없습니다` | 저장소 루트에 `contracts/openapi.json`이 없습니다. 6절의 export 명령을 실행하세요. |
| `NetworkBlockedError` | 테스트가 외부 주소로 연결하려 했습니다. 의도한 것이 아니라면 mock으로 바꾸고, 정말 필요하면 `@pytest.mark.allow_network`를 붙이세요. |
| Windows에서 한글이 깨져 보임 | 터미널을 UTF-8로 두거나 PowerShell에서 `$env:PYTHONUTF8 = "1"`을 설정한 뒤 실행하세요. |
