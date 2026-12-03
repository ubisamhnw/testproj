# Design

## Context

동기와 범위는 `proposal.md`를, 요구사항은 `specs/api-contract/spec.md`를 참고한다.

현재 상태 (확인한 사실):

- `apiserver.main`의 `create_app()`이 `FastAPI(title="apiserver")`를 만들고 `/api/v1` prefix로 라우터를 등록한다. `app.openapi()`는 서버를 띄우지 않고도 호출할 수 있고, 현재 FastAPI 0.165.0에서 OpenAPI `3.1.0` 스펙(약 934 bytes)을 반환한다.
- 같은 코드로 `app.openapi()`를 두 번 생성해 비교하면 동일하다(결정적). 다만 JSON으로 직렬화할 때 키 순서와 들여쓰기를 우리가 고정해야 한다.
- 현재 `operationId`는 FastAPI가 경로와 메서드로 자동 생성한 `get_health_api_v1_health_get`이다. 이 값은 경로나 함수 이름이 바뀌면 같이 바뀌어 계약이 불안정하다.
- Windows에서 `Path.write_text()`는 `\n`을 `\r\n`으로 바꿔 쓴다(실측). `write_bytes()`는 바꾸지 않는다. 계약 파일이 OS마다 달라지면 드리프트 검사가 오탐을 낸다.
- `testui`는 JavaScript만 쓰며, api 계층은 `src/api/client.js`(`request(path)`가 `/api`를 앞에 붙임)와 `src/api/health.js`(`getHealth()`가 `request('/v1/health')` 호출)로 구성된다. 테스트는 vitest + jsdom이다.
- 개발 호스트는 Windows이고 셸은 Git Bash 또는 PowerShell이다. 모노레포 루트에는 `apiserver`, `testui`, `openspec`, `README.md`가 있다.

## Goals / Non-Goals

**Goals:**

- API 변경이 항상 `contracts/openapi.json`의 diff로 드러나게 한다.
- 계약 검사를 별도 도구 없이 기존 테스트 명령(`uv run pytest`, `npm run test:unit`)에서 실행한다.
- 새 런타임/개발 의존성을 추가하지 않는다.

**Non-Goals:**

- 계약에서 클라이언트 코드나 타입을 생성하지 않는다.
- CI를 구성하지 않는다. 같은 테스트 명령을 나중에 CI가 호출하면 된다.
- OpenAPI 스펙 자체의 문법 검증(린트)은 하지 않는다. FastAPI가 생성하는 스펙을 신뢰한다.

## Decisions

### 1. export 로직은 `apiserver` 패키지 안의 모듈로 두고, 스크립트는 얇은 진입점으로 쓴다

```
apiserver/src/apiserver/contract.py      # render_openapi(app) -> bytes, CONTRACT_PATH, write_contract()
apiserver/scripts/export_openapi.py      # python scripts/export_openapi.py : write_contract() 호출
apiserver/tests/test_contract.py         # 드리프트 검사
```

- `contract.render_openapi(app)`은 `json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"`을 UTF-8 바이트로 반환한다. 렌더링 로직이 한 곳에 있어서 export와 드리프트 검사가 항상 같은 함수를 쓴다.
- 파일 쓰기는 `Path.write_bytes()`로 한다. `write_text()`는 Windows에서 CRLF를 만들어 spec의 "LF" 요건과 드리프트 검사를 깨뜨린다.
- `CONTRACT_PATH`는 `contract.py` 위치를 기준으로 계산한다(`Path(__file__).resolve().parents[3] / "contracts" / "openapi.json"`). 현재 작업 디렉터리에 의존하지 않아서 어느 디렉터리에서 실행해도 같은 파일을 가리킨다. 이는 `apiserver/src/apiserver/contract.py` 기준으로 저장소 루트까지 3단계 위라는 레이아웃 가정에 의존하며, 테스트로 파일 위치를 고정한다.
- 대안: `scripts/`에만 로직을 두고 테스트가 스크립트를 import. `scripts/`는 패키지가 아니라 import 경로가 번거롭고, 로직이 설치된 패키지 밖에 있게 된다. 패키지 모듈이 낫다.
- 대안: 서버를 띄우고 `/openapi.json`을 HTTP로 받기. 포트와 기동 대기가 필요해 느리고 불안정하다. `app.openapi()` 직접 호출이 단순하고 결정적이다.

### 2. export 명령: `uv run python scripts/export_openapi.py` 하나로 통일

`apiserver` 디렉터리에서 `uv run python scripts/export_openapi.py`를 실행하면 루트 `contracts/openapi.json`이 갱신된다. 새 `[project.scripts]` 항목은 만들지 않는다(실행 파일 진입점이 늘면 `uv_build` 패키징 대상이 되어 불필요한 공개 표면이 생긴다).

- 드리프트 실패 메시지와 README가 이 명령을 그대로 인용한다. 명령 문자열은 `contract.py`의 상수(`EXPORT_COMMAND`) 한 곳에 두고 테스트 메시지가 이를 사용한다.
- 대안: `uv run apiserver export-openapi` 같은 서브커맨드. 서버 진입점 `main()`이 서버 기동 전용이라, 인자 처리를 넣으면 이번 범위를 넘는다.

### 3. 직렬화 규칙: `indent=2`, `sort_keys=True`, `ensure_ascii=False`, LF, 마지막 개행 1개

- `sort_keys=True`는 FastAPI/Pydantic 버전 업그레이드로 내부 딕셔너리 삽입 순서가 달라져도 diff가 흔들리지 않게 한다. 대신 사람이 보기에 `openapi`, `info`, `paths` 순서가 아니라 알파벳 순서가 된다. 안정성이 가독성보다 중요하다고 판단했다.
- `ensure_ascii=False`는 이후 한국어 description이 `\uXXXX`로 깨지지 않고 diff에서 읽히게 한다. 파일 인코딩은 UTF-8로 고정한다.
- 대안: YAML로 저장. 사람이 읽기는 낫지만 직렬화가 라이브러리(PyYAML, 신규 의존성)에 의존하고 JSON이 도구 호환성이 더 넓다.

### 4. 드리프트 검사는 pytest 테스트로 구현한다

`tests/test_contract.py`:

- `test_contract_file_matches_app`: `CONTRACT_PATH.read_bytes() == render_openapi(create_app())`를 비교한다. 파일이 없으면 `FileNotFoundError` 대신 `pytest.fail`로 export 명령을 안내한다. 불일치 시에도 `EXPORT_COMMAND`를 담은 메시지로 실패한다.
- `test_operation_ids_are_explicit_and_unique`: 모든 operation에 `operationId`가 있고 중복이 없으며, health는 `get_health`임을 검증한다.
- `test_contract_is_lf_only_json_with_trailing_newline`: `\r`이 없고, 끝이 `\n` 하나이며, `openapi`가 `3.`으로 시작하는 유효한 JSON임을 검증한다.
- 대안: pre-commit 훅이나 CI 전용 스크립트. 훅은 개발자가 설치해야 하고, CI는 아직 없다. `pytest`는 이미 모두가 실행하는 명령이라 가장 확실하다.

### 5. `operationId`는 라우트 데코레이터에서 명시한다

`health.py`의 `@router.get("/health", ...)`에 `operation_id="get_health"`를 지정한다. 규칙은 `<동사>_<리소스>` 형태의 snake_case이며 앞으로 추가되는 모든 라우트가 따른다. 이 규칙은 테스트(고유성/존재 검증)로만 강제하고, 형식 검증(정규식)은 오탐 위험이 있어 이번에는 두지 않는다.

- 대안: `FastAPI(generate_unique_id_function=...)`로 일괄 규칙 지정. 규칙을 한 곳에서 강제할 수 있지만 라우트 하나뿐인 지금은 과하다. 라우트가 늘어 중복 실수가 반복되면 그때 도입한다.

### 6. 프론트 계약 검증은 `testui` vitest에서 `contracts/openapi.json`을 읽어 수행한다

`testui/src/api/__tests__/contract.spec.js`:

- Node 내장 `node:fs`와 `node:path`로 저장소 루트의 `contracts/openapi.json`을 읽는다. vitest `environment: 'jsdom'`에서도 `node:fs`는 사용 가능하다. 경로는 `fileURLToPath(new URL('../../../../contracts/openapi.json', import.meta.url))`로 만든다.
- `client.js`의 `request`를 `vi.mock`으로 가로채 `health.js`가 어떤 경로를 부르는지 수집하고(`/v1/health`), `/api`를 붙여 `/api/v1/health`로 만든 뒤 `GET`이 계약 `paths`에 있는지 검증한다.
- 지금은 `getHealth()`만 있다. api 모듈 함수를 자동으로 모두 순회하는 일반화는 하지 않는다. 대신 `src/api/*.js`에서 export된 함수 목록을 import해 각 함수가 호출 경로를 하나 이상 만든다는 가정은 두지 않고, 새 api 함수를 추가하는 개발자가 같은 테스트에 항목을 추가하는 패턴을 README에 적는다.
- 대안: 정적 분석으로 `src/api/*.js`의 문자열 리터럴을 스캔. 동적으로 만든 경로를 놓칠 수 있고 구현이 복잡하다.
- 대안: 계약에서 클라이언트를 생성해 컴파일 단계에서 차단. TypeScript를 쓰지 않아 얻는 이득이 작아 범위 밖이다.

### 7. 계약 파일은 루트 `contracts/`에 두고, 두 앱 모두 상대 경로로 읽는다

`apiserver`는 `contract.py`가 계산한 경로로, `testui`는 `import.meta.url` 상대 경로로 읽는다. 두 앱이 서로의 코드를 import하지 않고 이 파일 하나로만 만난다. 모노레포가 아닌 구조로 분리되면 `contracts/`를 별도 패키지로 빼야 하며 이는 현재 범위 밖이다.

### 8. 문서

루트 `README.md`에 "API 계약" 절을 추가한다: export 명령, 드리프트 테스트가 실패했을 때의 대응(export 명령 실행 후 diff 검토), API 변경 시 `contracts/openapi.json`을 코드와 함께 커밋한다는 규칙, `testui`에서 새 api 함수를 추가할 때 계약 테스트에 항목을 추가한다는 규칙을 적는다.

## Risks / Trade-offs

- **[FastAPI/Pydantic 업그레이드로 스펙 내용이 바뀜]** → 드리프트 테스트가 실패해 변경을 PR에서 드러낸다. 의도된 변화이므로 export를 다시 실행해 diff를 검토하고 커밋한다.
- **[`contract.py`의 `parents[3]` 경로 계산이 레이아웃 변경에 취약]** → 파일이 없을 때 실패 메시지가 기대 경로를 함께 출력하게 하고, 테스트가 `CONTRACT_PATH.parent.name == "contracts"`를 확인해 경로가 어긋나면 즉시 실패시킨다.
- **[`sort_keys=True`로 키 순서가 알파벳순이라 읽기 불편]** → 의도적인 선택이다(안정성 우선). 계약 파일은 사람이 편집하지 않고 항상 생성한다.
- **[`testui` 계약 테스트가 `apiserver` 없이도 돌지만 `contracts/openapi.json`이 최신인지는 모른다]** → 최신 여부는 `apiserver`의 드리프트 테스트가 책임진다. 두 테스트가 같은 파일을 보므로 합쳐서 일관성이 보장된다.
- **[Windows CRLF 오염]** → `write_bytes` 사용과 LF-only 테스트로 막는다. 사용자가 에디터나 Git `autocrlf` 설정으로 체크아웃 시 CRLF로 바꾸면 드리프트 테스트가 실패할 수 있다. 이 경우 `.gitattributes`로 `contracts/openapi.json text eol=lf`를 지정해 방지한다(tasks에 포함).
- **[스크립트가 `apiserver` 디렉터리 기준으로만 문서화됨]** → `contract.py`가 절대 경로를 쓰므로 어느 디렉터리에서 실행해도 동작하지만, 문서에는 `apiserver` 디렉터리 기준 명령 하나만 적어 혼란을 줄인다.

## Migration Plan

기존 동작을 바꾸지 않는 추가 변경이라 롤백은 새 파일 삭제와 `health.py`의 `operation_id` 제거로 충분하다. 단, `operationId`가 `get_health_api_v1_health_get`에서 `get_health`로 바뀌므로 이 값을 참조하는 코드가 있으면 갱신해야 한다. 현재 저장소에는 참조하는 코드가 없다(확인 필요: 구현 시 `grep`으로 재확인한다).
