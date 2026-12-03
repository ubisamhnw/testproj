# Proposal

## Why

`apiserver`(uv init 기본 구조)와 `testui`(npm create vue 기본 구조)는 각각 생성만 되어 있을 뿐 서로 연결되어 있지 않다. `apiserver`에는 의존성이 없고(`dependencies = []`), `requires-python = ">=3.15"`와 `.python-version = 3.15`로 FastAPI 생태계의 휠 호환성이 불확실한 버전에 묶여 있다. `testui`에는 백엔드 호출 경로가 없다. 이후 기능(users, auth, API 계약 등)을 얹으려면 먼저 "두 앱이 로컬에서 함께 뜨고, 프론트가 백엔드 health를 확인하는" 최소 수직 경로를 검증해 두어야 한다.

## What Changes

- `apiserver`를 Python 3.12 기준으로 전환한다 (`requires-python`, `.python-version`, `uv`로 3.12 가상환경 재생성).
- `apiserver`에 FastAPI와 uvicorn 의존성을 추가하고, `apiserver/src/apiserver/` 아래에 앱 팩토리와 health 엔드포인트(`GET /api/v1/health`)를 만든다.
- `apiserver`에 서버 실행 진입점을 정의한다 (포트 8000).
- `apiserver`에 pytest + httpx 기반 테스트 환경과 health 테스트를 추가한다.
- `testui`의 Vite dev server(포트 5173)에 `/api` -> `http://localhost:8000` 프록시를 설정한다.
- `testui`에 서버 통신 전용 api 계층(`src/api/`)을 만들고, 홈 화면에서 이 계층을 통해 health 상태를 표시한다. 컴포넌트는 HTTP를 직접 호출하지 않는다. TypeScript는 사용하지 않는다.
- 루트 `README.md`에 두 앱을 함께 실행하는 방법과 테스트 방법을 문서화한다.

### 범위 밖 (Out of Scope)

- DB, ORM, 마이그레이션
- 인증/인가, users 등 도메인 기능
- OpenAPI 스펙 export 및 드리프트 검사 (`contracts/openapi.json`) - 다음 change(`api-contract`)에서 다룬다
- Docker, docker-compose, CI 구성
- 루트 단위 작업 러너(Makefile/justfile)

## Capabilities

### New Capabilities

- `api-health`: 서버 상태를 확인하는 health 엔드포인트와 API 버전 prefix(`/api/v1`) 규약.
- `dev-environment`: Python 3.12 + uv 기반 백엔드 환경, 두 앱의 로컬 실행, `/api` 프록시를 통한 프론트-백엔드 연결, 프론트의 api 계층 규약.

### Modified Capabilities

(없음 - `openspec/specs/`가 비어 있다)

## Impact

- **apiserver**: `pyproject.toml`(Python 버전, 의존성, dev 의존성, 스크립트), `.python-version`, `uv.lock`, `.venv`(3.12로 재생성), `src/apiserver/` 하위 신규 모듈, `tests/` 신규.
- **testui**: `vite.config.js`(proxy 및 server.port), `src/api/` 신규, 홈 화면(`src/views/HomeView.vue`)과 관련 테스트 변경.
- **루트**: `README.md` 신규.
- **의존성 추가**: Python - `fastapi`, `uvicorn[standard]`, dev: `pytest`, `httpx`. JS - 신규 의존성 없음(내장 `fetch` 사용).
- **환경 요구**: uv가 Python 3.12를 내려받을 수 있어야 한다 (현재 로컬에는 3.15만 설치되어 있다).
