# Tasks

## 1. 준비: 의존성, 설정, 기준선

- [x] 1.1 현재 기준선을 기록한다: `apiserver`에서 `uv run pytest`가 통과하는지(현재 217개)와 `contracts/openapi.json`이 코드와 일치하는지 확인하고, 이 저장소에는 git이 없으므로 `apiserver/src`와 `apiserver/tests`를 `apiserver_backup/`(저장소 루트 아래 임시 폴더, 9.4에서 삭제)로 복사한다. 검증: 테스트가 모두 통과하고 백업 폴더의 파일 수가 원본과 같다.
- [x] 1.2 `apiserver`에 `cryptography`를 추가한다(`uv add cryptography`). 검증: `pyproject.toml`과 `uv.lock`에 반영되고 `uv run python -c "from cryptography.fernet import Fernet"`가 성공한다.
- [x] 1.3 `core/config.py`의 `Settings`에 `settings_encryption_key`(`SecretStr`), `llm_request_timeout_seconds`(120), `llm_models_timeout_seconds`(10), `llm_allowed_base_url_hosts`(쉼표 구분 문자열을 소문자 목록으로, 기본 빈 목록), `llm_restrict_base_url_to_public`(false)를 추가한다. 먼저 `test_config.py`에 테스트를 쓴다: (a) 기본값, (b) 환경변수 읽기, (c) 두 타임아웃이 0 이하면 기동 거부하고 오류에 변수 이름이 있다, (d) 허용 호스트는 쉼표로 나누고 앞뒤 공백을 지우고 빈 항목을 버리고 소문자로 만든다, (e) `str(settings)`, `repr`, `model_dump_json()`에 마스터 키가 나타나지 않는다. 검증: `uv run pytest tests/test_config.py`가 통과한다.
- [x] 1.4 `apiserver/.env.example`에 `SETTINGS_ENCRYPTION_KEY`(값은 비워 두고 생성 명령을 주석으로), `LLM_REQUEST_TIMEOUT_SECONDS`, `LLM_MODELS_TIMEOUT_SECONDS`, `LLM_ALLOWED_BASE_URL_HOSTS`, `LLM_RESTRICT_BASE_URL_TO_PUBLIC`을 추가하고 `LLM_PROVIDER` 주석에 네 가지 값(`fake`, `openai`, `openrouter`, `custom`)과 `custom`에서 `LLM_BASE_URL`이 필수임을 적는다. 검증: `test_config.py`의 `.env.example` 검사에 새 항목을 더하고 `SETTINGS_ENCRYPTION_KEY`의 값이 비어 있음을 확인하는 테스트가 통과한다.

## 2. 암호화와 마스터 키

- [x] 2.1 `tests/test_llm_crypto.py`를 먼저 작성한다: (a) 암호화한 값을 복호화하면 원문이 나온다, (b) 같은 평문을 두 번 암호화하면 암호문이 서로 다르다, (c) 암호문에 평문이 들어 있지 않다, (d) 다른 마스터 키로는 복호화할 수 없고 `KeyDecryptionError`가 난다, (e) 변조된 암호문은 복호화에 실패한다, (f) 비었거나 형식이 틀린 마스터 키는 오류이고 오류 메시지에 마스터 키 값이 없다, (g) 마스킹은 `*` 8개와 끝 4자리이고 4자 이하 키는 모두 가린다, (h) `KeyDecryptionError`와 마스킹 결과의 문자열 표현에 키 원문이 없다. 검증: 구현 전에는 실패한다.
- [x] 2.2 `llm/crypto.py`를 구현한다(Fernet, 마스터 키 검증, 암호화, 복호화, 마스킹, `KeyDecryptionError`). 검증: `uv run pytest tests/test_llm_crypto.py`가 통과한다.
- [x] 2.3 `create_app`에서 마스터 키를 기동 시점에 검증한다. `tests/test_llm_startup.py`를 먼저 작성한다: (a) 마스터 키가 없으면 기동 실패하고 오류에 `SETTINGS_ENCRYPTION_KEY`와 키 생성 방법이 있다, (b) 형식이 틀리면 기동 실패하고 오류에 키 값이 없다, (c) 올바르면 기동한다, (d) 기동 실패 시 DB 연결이 닫힌다. 기존 테스트 헬퍼(`make_test_settings`)와 계약 생성(`build_contract_app`)이 고정된 테스트용 마스터 키를 쓰게 고친다. 검증: `uv run pytest tests/test_llm_startup.py`와 기존 전체 테스트가 통과한다.

## 3. provider 레지스트리와 주소 정책

- [x] 3.1 `tests/test_llm_registry.py`를 먼저 작성한다: (a) 지원 provider는 `fake`, `openai`, `openrouter`, `custom` 네 개다, (b) 각 provider의 요구가 올바르다(`fake`: 키 없음, 주소 없음 / `openai`, `openrouter`: 키 필수, 주소 고정 / `custom`: 키 선택, 주소 필수), (c) 알 수 없는 id 조회는 오류다, (d) `fake`로 만든 LLM은 기존 `FakeLLM`처럼 결정적으로 동작한다, (e) 정적 모델 목록은 `fake`, `openai`, `openrouter`에 있고 `custom`에는 없다, (f) `custom`에는 예시 주소 안내가 있고 `localhost` 함정을 알린다, (g) 서버 기본 `LLM_PROVIDER` 허용값이 레지스트리와 같은 목록에서 나온다(기존 `SUPPORTED_PROVIDERS` 중복 제거), (h) 서버 기본 설정 검증: 키가 필수인 provider에 `LLM_API_KEY`가 없으면 거부, `custom`에 `LLM_BASE_URL`이 없으면 거부, `custom`은 키 없이 통과, `openai`와 `openrouter`에 `LLM_BASE_URL`이 있으면 `custom`을 쓰라는 안내와 함께 거부. 검증: 구현 전에는 실패한다.
- [x] 3.2 `llm/registry.py`, `llm/providers.py`를 만들고 기존 `rag/llm.py`의 `LLM` 프로토콜, `FakeLLM`, `OpenAILLM`을 옮긴다(`OpenAILLM`은 `OpenAICompatibleLLM`으로 이름을 바꾸고 호환 별칭을 둔다). `rag/llm.py`는 같은 이름을 다시 내보내는 얇은 모듈로 남겨 기존 import가 깨지지 않게 한다. `config.py`의 `SUPPORTED_PROVIDERS`와 서버 기본 설정 검증을 레지스트리 기반으로 일반화한다. 검증: `uv run pytest tests/test_llm_registry.py tests/test_llm.py tests/test_config.py tests/test_graph.py`가 통과한다.
- [x] 3.3 `tests/test_llm_url_policy.py`를 먼저 작성한다(DNS는 가짜 리졸버로 주입): (a) 공인 주소(`https://api.example.com/v1`)와 사설(`http://10.1.2.3:11434/v1`, `http://172.16.0.5/v1`, `http://192.168.0.5:1234/v1`)은 기본으로 허용, (b) 루프백(`http://localhost:11434/v1`, `127.0.0.1`, `[::1]`)은 기본으로 허용, (c) `http://169.254.169.254/...`와 `169.254.x.x`, `fe80::`은 거부, (d) `0.0.0.0`, `[::]`, 멀티캐스트(`224.0.0.1`), 예약, 브로드캐스트는 거부, (e) `file://`, `ftp://`, 스킴 없음, 호스트 없음은 거부, (f) `::ffff:169.254.169.254`처럼 IPv4-mapped 주소는 IPv4로 풀어 판정, (g) 이름이 링크 로컬로 해석되면 거부하고 여러 주소 중 하나라도 거부 대상이면 거부, (h) 이름을 풀 수 없으면 거부, (i) 허용 호스트 목록이 있으면 목록에 있는 호스트만 허용하고 대소문자와 포트를 무시, (j) 허용 목록에 `169.254.169.254`를 넣어도 거부, (k) 공인 주소만 허용 옵션을 켜면 사설과 루프백이 거부되고 공인은 허용, (l) 거부 메시지가 `base_url` 전체를 되풀이하지 않는다. 검증: 구현 전에는 실패한다.
- [x] 3.4 `llm/url_policy.py`를 구현한다(스킴 검사, IP 리터럴과 이름 해석 판정, "항상 거부" 목록, 허용 호스트 목록, 공인 전용 옵션, 리졸버 주입). 검증: `uv run pytest tests/test_llm_url_policy.py`가 통과한다.

## 4. 설정 저장소와 서비스

- [x] 4.1 `tests/test_llm_settings_db.py`를 먼저 작성한다: (a) 새 DB는 스키마 버전 2이고 `user_llm_settings` 테이블이 있다, (b) 스키마 버전 1인 기존 DB를 열면 2로 올라가고 `users`, `sessions` 데이터가 그대로 남는다, (c) 이미 2인 DB를 다시 열어도 문제없다, (d) 사용자마다 한 행이고 같은 사용자의 저장은 덮어쓴다, (e) 사용자를 지우면 설정도 지워진다, (f) 삭제하면 암호문 컬럼 값이 DB에 남지 않는다. 검증: 구현 전에는 실패한다.
- [x] 4.2 `auth/db.py`의 마이그레이션을 버전 2로 확장하고(`user_llm_settings` 생성, 한 트랜잭션), `llm/repository.py`를 구현한다. `sqlite3`는 `db.py`, `auth/repository.py`, `llm/repository.py` 외에서 쓰지 않는다. 검증: `uv run pytest tests/test_llm_settings_db.py tests/test_auth_db.py`가 통과하고 `grep -rln "sqlite3" apiserver/src`가 위 세 파일만 보여 준다.
- [x] 4.3 `tests/test_llm_settings_service.py`를 먼저 작성한다(메모리 DB, 테스트용 마스터 키, 가짜 리졸버): (a) 저장하면 암호문이 DB에 있고 평문 키는 어디에도 없다, (b) 같은 키를 두 사용자가 저장하면 암호문이 다르다, (c) 조회는 `api_key_set`과 마스킹 값만 주고 원문은 주지 않는다, (d) `api_key`를 생략하면 같은 provider와 같은 주소의 기존 키를 유지한다, (e) provider를 바꾸면서 키를 생략하면 422 상당 오류이고 기존 키는 유지된다, (f) `custom`의 `base_url`을 바꾸면서 키를 생략하면 같은 오류, (g) `fake`로 바꾸면 이전 키의 암호문이 지워진다, (h) `custom`은 키 없이 저장되고 조회는 `api_key_set`이 거짓, (i) `custom`에서 `base_url`이 비면 거부, `openai`와 `openrouter`와 `fake`에 `base_url`이 오면 거부, (j) 키가 필수인 provider에서 키가 비면 거부, 지원하지 않는 provider와 빈 모델 이름도 거부, (k) 삭제하면 설정과 암호문이 사라진다, (l) `custom`의 `base_url`은 저장 시 주소 정책 검사를 받는다, (m) 다른 사용자의 설정은 보이지 않는다. 검증: 구현 전에는 실패한다.
- [x] 4.4 `llm/service.py`의 설정 서비스(저장, 조회, 삭제)를 구현한다. 검증: `uv run pytest tests/test_llm_settings_service.py`가 통과한다.

## 5. 사용자 설정으로 채팅

- [x] 5.1 `tests/test_llm_resolver.py`를 먼저 작성한다: (a) 설정이 없으면 서버 기본 LLM을 돌려준다, (b) 설정이 있으면 그 설정으로 LLM을 새로 만든다(서버 기본 LLM과 다른 객체), (c) 설정을 바꾸면 다음 해석부터 새 모델이 쓰인다, (d) 다른 사용자의 설정은 영향이 없다, (e) 복호화에 실패하면 `KeyDecryptionError`, (f) `custom`의 `base_url`이 저장 이후 링크 로컬로 해석되도록 바뀐 경우(가짜 리졸버)에도 호출 시점에 다시 거부한다, (g) 서버 기본 `LLM_BASE_URL`에는 주소 정책을 적용하지 않는다, (h) 키 없는 `custom`은 자리표시 값으로 LLM을 만들고 그 값이 어떤 문자열 표현에도 새지 않는다, (i) 호출은 리다이렉트를 따르지 않고 설정된 타임아웃을 쓴다. 검증: 구현 전에는 실패한다.
- [x] 5.2 `llm/service.py`에 `LLMResolver`를 구현한다(설정 조회, 복호화, 정책 재검사, 자리표시 키, 타임아웃과 리다이렉트 설정, `ProviderSpec.build`). 검증: `uv run pytest tests/test_llm_resolver.py`가 통과한다.
- [x] 5.3 `tests/test_graph.py`와 `tests/test_chat_service.py`를 새 구조(LLM을 호출마다 전달)로 먼저 고치고 다음을 추가한다: (a) 같은 서비스, 같은 대화에서 두 번째 질문에 다른 LLM을 줘도 이력이 이어진다, (b) 호출마다 준 LLM이 쓰인다(서로 다른 가짜 LLM으로 확인), (c) 체크포인트에 LLM 객체와 키가 저장되지 않는다(체크포인터의 저장 내용을 직접 확인). 검증: 구현 전에는 실패한다.
- [x] 5.4 `rag/graph.py`의 `build_graph`에서 `llm` 인자를 없애고 `generate` 노드가 `config`에서 LLM을 읽게 한다. `ChatService`는 생성자에서 `llm`을 받지 않고 `stream(question, conversation_id, user_id, llm)`으로 받는다. 체크포인트에 LLM이 저장된다면(5.3 (c) 실패) 다른 전달 방식으로 바꾼다. 검증: `uv run pytest tests/test_graph.py tests/test_chat_service.py`가 통과한다.
- [x] 5.5 `tests/test_chat_api.py`에 먼저 추가한다: (a) 설정이 없는 사용자의 채팅은 서버 기본 LLM으로 동작, (b) 설정을 저장한 사용자의 채팅은 그 설정으로 만든 LLM(가짜 팩토리 주입)을 쓰고 다른 사용자는 영향이 없음, (c) 설정 저장 직후 서버 재시작 없이 다음 질문부터 바뀐 모델이 쓰임, (d) 대화 중 모델을 바꿔도 이력이 이어짐, (e) 복호화 실패와 저장 후 정책에 맞지 않게 된 주소는 스트림을 시작하기 전에 JSON 오류(`409`, 코드 `llm_settings_unusable`과 설정을 다시 확인하라는 안내)로 끝나고 `text/event-stream`이 아니며 응답에 저장된 주소 전체가 없음. 검증: 구현 전에는 실패한다.
- [x] 5.6 `main.py`가 서버 기본 LLM을 `app.state.default_llm`에 만들고 `ChatService`와 `LLMResolver`를 연결하게 하고, `api/v1/chat.py`가 요청한 사용자의 LLM을 해석해 서비스에 넘기게 한다. 검증: `uv run pytest tests/test_chat_api.py`와 전체 기존 채팅 테스트가 통과한다.
- [x] 5.7 `tests/test_llm_errors.py`를 먼저 작성한다(가짜 LLM이 예외를 던짐): (a) provider가 키를 거부하면(`LLMAuthError`) 스트림이 `code=llm_auth_error`로 끝나고 `message`가 설정에서 키를 확인하라는 안내를 담는다, (b) 호출이 시간 초과되면(`LLMTimeoutError`) `code=llm_error`로 끝나고 `message`가 응답 시간이 초과되었다고 알린다, (c) 서버에 연결할 수 없으면(`LLMConnectionError`) `code=llm_error`로 끝나고 `message`가 설정을 확인하라고 안내한다, (d) 그 밖의 provider 오류는 기존 일반 `llm_error` 메시지, (e) 예외 메시지에 가짜 키(`sk-LEAK-...`)와 서버 주소를 넣어도 `error` 이벤트와 서버 로그(`caplog`) 어디에도 나타나지 않는다, (f) 네 경우 모두 이후 요청이 정상이다. `OpenAICompatibleLLM`이 SDK의 인증 오류(401, 403), 타임아웃, 연결 오류를 각각 `LLMAuthError`, `LLMTimeoutError`, `LLMConnectionError`로 바꾸는 단위 테스트도 가짜 응답으로 추가한다. 검증: 구현 전에는 실패한다.
- [x] 5.8 `LLMAuthError`, `LLMTimeoutError`, `LLMConnectionError`와 `ErrorEvent.code`의 `llm_auth_error`, `ChatService`의 분류와 고정 메시지, 로그에서 예외 메시지를 빼고 클래스 이름과 상태 코드만 남기는 처리를 구현한다. 검증: `uv run pytest tests/test_llm_errors.py tests/test_chat_service.py`가 통과한다.

## 6. 설정 API와 모델 목록

- [x] 6.1 `tests/test_llm_models.py`를 먼저 작성한다(가짜 `AsyncOpenAI` 주입, 네트워크 없음): (a) 원격 성공은 모델 id 목록과 `source=remote`, (b) `custom`과 사설 주소(`http://10.1.2.3:11434/v1`)로 키 없이 조회가 되고 설치된 모델이 나온다, (c) `openai`는 연결 실패, 타임아웃, 404에서 정적 목록과 `source=static`, `remote_error=true`로 200, (d) `custom`은 같은 실패에서 빈 목록과 `remote_error=true`로 200, (e) 인증 실패(401, 403)는 `auth_failed=true`이고 응답에 원본 오류 문자열과 키가 없다, (f) `fake`는 외부 호출 없이 정적 목록, (g) `api_key`를 생략하면 같은 provider와 같은 주소로 저장된 내 키를 쓰고, provider나 주소가 다르면 저장된 키를 쓰지 않는다, (h) `custom`의 `base_url`은 호출 전에 주소 정책 검사를 받아 위험한 주소면 요청을 보내지 않는다, (i) 리다이렉트를 따르지 않고 `LLM_MODELS_TIMEOUT_SECONDS`를 쓴다, (j) 이 요청의 키는 저장되지 않는다. 검증: 구현 전에는 실패한다.
- [x] 6.2 `llm/models.py`를 구현한다(원격 조회, 짧은 타임아웃, 재시도 없음, 리다이렉트 비허용, 정적 대체, 정적 목록이 없으면 빈 목록, 인증 실패 구분). 검증: `uv run pytest tests/test_llm_models.py`가 통과한다.
- [x] 6.3 `tests/test_llm_api.py`를 먼저 작성한다: (a) 5개 엔드포인트 모두 로그인 없이 401, 변경이 필요한 계정은 403, (b) `GET /llm/providers`가 네 provider와 각 요구(키, 주소)와 `custom`의 안내를 돌려줌, (c) `GET /llm/settings`는 설정이 없으면 200과 `configured=false`, (d) `PUT` 후 `GET`이 같은 provider와 model, 마스킹된 키만 돌려주고 응답 본문 어디에도 키 원문이 없음, (e) 지원하지 않는 provider, 키 없는 `openai`, 키 없는 `openrouter`, 주소 없는 `custom`, 주소가 온 `openai`, 빈 모델, 위험한 `base_url`은 422이고 422 응답 본문에 `api_key` 값(`input`)이 되풀이되지 않음, (f) 키 없는 `custom` 저장이 200이고 조회에서 `api_key_set`이 거짓, (g) 키 생략 시 같은 provider와 주소의 기존 키 유지, provider나 주소를 바꾸면서 키를 생략하면 422, (h) `DELETE` 후 `GET`은 설정 없음, (i) `PUT`, `DELETE`, `POST /models`는 허용되지 않은 `Origin`이면 403, (j) 키를 포함한 저장 요청 뒤 서버 로그(`caplog`)에 키 원문이 없음, (k) 두 사용자의 설정이 서로 보이지 않음, (l) 허용 호스트 목록이 설정되면 목록 밖의 `custom` 주소는 422. 검증: 구현 전에는 실패한다.
- [x] 6.4 `api/v1/llm.py`를 구현하고 `router.py`에 연결한다. `operation_id`는 `list_llm_providers`, `get_llm_settings`, `save_llm_settings`, `delete_llm_settings`, `list_llm_models`로 명시한다. `api_key`는 `SecretStr`로 받고, 이 라우트들의 검증 오류 응답에서 `input`을 제거하는 처리를 넣는다. 검증: `uv run pytest tests/test_llm_api.py`가 통과한다.
- [x] 6.5 `tests/test_route_protection.py`가 새 `llm` 경로를 자동으로 포함해 로그인 없이 401임을 확인하는지 점검한다(공개 목록 `PUBLIC`은 바꾸지 않는다). 검증: `uv run pytest tests/test_route_protection.py`가 통과한다.

## 7. 계약

- [x] 7.1 `tests/test_contract.py`에 먼저 추가한다: (a) `llm` 5개 operation이 고유하고 명시적인 `operationId`를 가지고 모두 쿠키 인증과 `401`을 기록, (b) 요청 스키마의 `api_key`는 `writeOnly`이고 기본값과 예시가 없음, (c) 설정 조회 응답 스키마에 키 원문을 담는 필드가 없고 `api_key_set`과 마스킹 값만 있음, (d) 마스터 키와 `LLM_*`, 사용자 키 값이 계약에 없고 환경변수(`LLM_PROVIDER`, `SETTINGS_ENCRYPTION_KEY`, `LLM_ALLOWED_BASE_URL_HOSTS` 등)를 바꿔도 계약이 변하지 않음. 검증: 구현 전에는 실패한다.
- [x] 7.2 `cd apiserver && uv run python scripts/export_openapi.py`로 `contracts/openapi.json`을 갱신하고 diff를 검토한다. 검증: `uv run pytest tests/test_contract.py`가 통과하고, 계약에 `llm` 경로가 있으며 키 값이 없다.
- [x] 7.3 `testui`에서 `npm run test:unit -- --run`이 통과하는지 확인한다(`testui` 코드는 이 change에서 바꾸지 않는다). 검증: 통과한다.

## 8. 문서

- [x] 8.1 루트 `README.md`에 "LLM 설정" 절을 추가한다: 마스터 키 생성 명령과 보관, 마스터 키를 잃으면 사용자 키를 복구할 수 없다는 경고, 새 환경변수 표, provider 네 가지의 표(키와 주소 요구), **Ollama와 LM Studio 설정 예**(`custom`, 주소, 키 없음, 모델 이름), **`localhost` 함정**(서버의 `localhost`와 사용자 PC의 `localhost`는 다르며 사용자 PC의 LM Studio는 그 PC의 사내 IP를 쓰고 외부 접속 허용과 방화벽이 필요함), 서버 기본 LLM(`LLM_*`)과 사용자 설정의 우선순위, `curl`로 설정 저장과 모델 조회와 채팅하는 예(쿠키 사용), 서버 기본 `LLM_API_KEY` 사용 시 비용이 모든 사용자에게 공유된다는 경고, 주소 정책(사설 허용, 위험 주소 거부, `LLM_ALLOWED_BASE_URL_HOSTS`로 좁히기, `LLM_RESTRICT_BASE_URL_TO_PUBLIC`)과 사내망 탐색 위험의 한계와 네트워크 수준 차단 권고, 첫 응답이 느린 사설 모델과 `LLM_REQUEST_TIMEOUT_SECONDS`, 키 오류(`llm_auth_error`)의 의미, SSE `error` 이벤트 코드 목록, `LLM_PROVIDER=openai`와 `LLM_BASE_URL` 조합이 더 이상 안 되고 `custom`을 써야 한다는 변경 안내. 기존 "실제 LLM 연결하기" 절을 새 구조에 맞게 고친다. 검증: README의 순서를 따라 하면 설정 저장과 채팅이 된다(9.3에서 확인).
- [x] 8.2 `apiserver/tests/README.md`를 갱신한다: 새 테스트 파일 목록, 암호화 테스트용 마스터 키, 가짜 provider와 가짜 모델 조회 클라이언트와 가짜 리졸버 사용법, 외부 호출 없이 검증하는 방법. 검증: 문서에 적은 `uv run pytest` 명령으로 새 테스트 파일을 골라 실행해 통과한다.

## 9. 통합 확인

- [x] 9.1 통합 확인을 위해 가짜 OpenAI 호환 서버를 임시로 띄운다(표준 라이브러리 `http.server`, 루프백 주소, `/v1/models`, `/v1/chat/completions` SSE, 키가 필요한 모드(`good-key`가 아니면 401)와 키가 필요 없는 모드(Ollama처럼 아무 값이나 허용), 응답을 일부러 늦추는 모드를 지원). 서버는 임시 DB와 임시 마스터 키로 기동한다. 사설 주소 허용이 기본이므로 별도 설정 없이 루프백 주소를 쓸 수 있다. 검증: 가짜 서버가 `curl`로 응답한다.
- [x] 9.2 `curl`로 다음을 확인한다: (a) 설정 저장 전 채팅은 서버 기본 `fake` (b) `custom`으로 가짜 서버 주소를 **키 없이** 저장하면 200이고 `GET /llm/settings`가 `api_key_set=false` (c) 모델 목록이 원격에서 옴(`source=remote`, 키 없이) (d) 채팅이 가짜 서버의 답으로 나옴 (e) 키가 필요한 모드의 서버에 틀린 키로 저장하면 채팅이 `llm_auth_error`로 끝나고 키가 응답과 서버 로그에 없음 (f) 응답이 느린 모드에서 `LLM_REQUEST_TIMEOUT_SECONDS`를 짧게 한 서버가 시간 초과 메시지로 끝남 (g) 가짜 서버를 끄면 `custom` 모델 목록이 빈 목록과 `remote_error=true`로 오고 채팅은 연결 실패 안내로 끝남 (h) 다른 사용자는 영향이 없고 서버 기본 LLM을 씀 (i) 설정 삭제 후 다시 `fake` (j) 서버를 재시작해도 설정이 남고 같은 마스터 키로 채팅이 됨 (k) 다른 마스터 키로 재시작하면 키가 있는 설정의 채팅이 `409`로 설정을 다시 확인하라고 안내하고 키 없는 `custom` 설정은 영향이 없음 (l) `http://169.254.169.254/`는 422 (m) `LLM_ALLOWED_BASE_URL_HOSTS`를 지정해 재기동하면 목록 밖 주소는 422 (n) `LLM_PROVIDER=openai`와 `LLM_BASE_URL`을 함께 주면 기동이 거부되고 `custom`을 쓰라는 안내가 나옴. 검증: 각 결과를 직접 확인했다.
- [x] 9.3 README의 `curl` 예시를 실제 `curl`로 따라 해 본다. 검증: 문서에 적은 대로 설정 저장, 모델 조회, 채팅이 동작한다.
- [x] 9.4 최종 확인: `apiserver`에서 `uv run pytest`가 모두 통과하고 `contracts/openapi.json`이 코드와 일치하며(`test_contract_file_matches_app`), `testui`에서 `npm run test:unit -- --run`, `npm run lint`, `npm run build`가 통과한다. 서버를 종료하고 임시 DB, 가짜 서버 스크립트, 1.1의 `apiserver_backup/`을 삭제한다. 검증: 각 명령의 통과를 직접 확인했고 임시 파일과 `apiserver/data/`가 남아 있지 않다.

## Workflow follow-up

- 구현 후 `openspec validate llm-provider-settings --strict`로 artifact 정합성을 확인한다.
- 리뷰가 끝나면 이 change를 archive해 `user-llm-settings`를 `openspec/specs/`에 추가하고 `llm-config`, `rag-chat`, `api-contract` 수정분을 병합한다.
- 다음 change: `login-and-settings-ui`(로그인 화면, 설정 화면(provider -> 키/주소 -> 모델), 관리자 화면, 로그인 가드). `testui`의 `/chat`은 이 change가 끝나야 다시 동작한다.
- 후속 후보: OpenAI 호환이 아닌 provider(Anthropic 등), Groq 같은 호환 공인 서비스의 `ProviderSpec` 추가, 마스터 키 회전 도구, 사용자별 사용량 제한, 대화 이력 영속화.
