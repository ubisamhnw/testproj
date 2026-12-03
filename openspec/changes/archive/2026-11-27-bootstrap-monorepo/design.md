# Design

## Context

동기와 범위는 `proposal.md`를 참고한다. 요구사항은 `specs/api-health`, `specs/dev-environment`에 있다.

현재 상태 (확인한 사실):

- `apiserver`: `uv init` 결과물. `pyproject.toml`은 `requires-python = ">=3.15"`, `dependencies = []`, `[project.scripts] apiserver = "apiserver:main"`, 빌드 백엔드는 `uv_build`이다. `.python-version`은 `3.15`이고 `.venv`는 CPython 3.15.2로 만들어져 있다. 소스는 `src/apiserver/__init__.py`(`main()`이 print만 함) 하나뿐이다. 로컬에는 Python 3.12가 설치되어 있지 않다.
- `testui`: `npm create vue` 결과물(JavaScript). `vite.config.js`에는 `@` alias 외 server 설정이 없다. `src/main.js`는 pinia와 router를 등록하고, `HomeView.vue`는 데모용 `TheWelcome`을 렌더링한다. 테스트는 vitest + jsdom + `@vue/test-utils`이고 `vitest.config.js`가 `vite.config.js`를 병합한다.
- 루트에는 `README.md`, `.gitignore`가 없다.
- 개발 호스트는 Windows이고 셸은 Git Bash 또는 PowerShell이다. 명령은 두 셸에서 모두 동작해야 한다.

## Goals / Non-Goals

**Goals:**

- 두 앱을 각자 독립된 도구 체인(uv, npm)으로 설치, 실행, 테스트할 수 있게 한다.
- 이후 기능(users, auth, API 계약)을 얹을 때 구조를 바꾸지 않아도 되는 최소한의 뼈대를 둔다.

**Non-Goals:**

- 앱 간 코드 공유나 루트 단위 빌드 도구(워크스페이스, Makefile)는 도입하지 않는다.
- 운영 배포(정적 파일 서빙, 리버스 프록시)는 다루지 않는다. 지금은 개발용 프록시만 둔다.

## Decisions

### 1. Python 3.12 고정: `requires-python = ">=3.12"` + `.python-version = 3.12`

`requires-python`은 하한(`>=3.12`)으로 두고, 실제 개발 인터프리터는 `.python-version`으로 3.12에 고정한다. `uv python pin 3.12`로 파일을 갱신하고, `.venv`는 3.15.2로 만들어져 있으므로 삭제 후 `uv sync`(또는 `uv venv --python 3.12`)로 재생성한다. uv는 로컬에 없는 3.12를 내려받을 수 있다(네트워크 필요).

- 대안: `requires-python = "==3.12.*"`로 상한까지 막기. 라이브러리가 아니라 애플리케이션이라 재현성은 `.python-version`과 `uv.lock`이 보장하므로, 상한 제약은 불필요한 마찰이라 채택하지 않았다.
- 대안: 3.15 유지. FastAPI 의존성(`pydantic-core` 등)의 휠 지원이 불확실해 사용자가 3.12를 지정했다.

### 2. 백엔드 모듈 구성: 앱 팩토리 + 버전별 라우터

```
apiserver/src/apiserver/
+-- __init__.py        # main(): uvicorn 실행 (스크립트 진입점)
+-- main.py            # create_app() 앱 팩토리, app = create_app()
+-- api/
    +-- __init__.py
    +-- v1/
        +-- __init__.py
        +-- router.py  # api_router: /health 등을 모으는 APIRouter
        +-- health.py  # GET /health
apiserver/tests/
+-- test_health.py
```

- `main.py`의 `create_app()`이 `FastAPI` 인스턴스를 만들고 `api_router`를 `prefix="/api/v1"`로 등록한다. prefix는 한 곳(`main.py`)에서만 지정한다.
- `health.py`는 응답 모델을 두지 않고 `{"status": "ok"}` dict를 반환해도 되지만, 이후 OpenAPI 계약 change를 고려해 `response_model`(Pydantic)을 지정한다.
- 이전 explore 단계에서 정한 `modules/<기능>/` 구조는 도메인 기능이 생길 때 도입한다. 지금은 health 하나뿐이라 `api/v1/`만 만든다.
- 대안: 단일 `main.py`에 모두 작성. 가장 단순하지만 router 분리와 버전 prefix 규약을 처음부터 보여 주지 못해 채택하지 않았다.

### 3. 서버 실행 진입점: 기존 `[project.scripts]`를 활용

`apiserver = "apiserver:main"`을 유지하고, `apiserver/__init__.py`의 `main()`이 `uvicorn.run("apiserver.main:app", host="127.0.0.1", port=8000, reload=True)`를 호출하게 바꾼다. 개발자는 `uv run apiserver`로 실행한다. 개발 중 핫 리로드를 위해 `reload=True`를 기본으로 둔다.

- 대안: `uv run uvicorn apiserver.main:app --reload --port 8000`을 README에 문서화. 별도 코드가 필요 없지만 포트/호스트가 문서에만 존재해 분산된다. 진입점 함수로 한 곳에 모은다. 필요하면 README에 uvicorn 직접 실행도 함께 적는다.
- 호스트는 `127.0.0.1`로 두어 의도치 않은 외부 노출을 막는다. Vite 프록시도 `localhost`를 사용한다.

### 4. 백엔드 의존성과 테스트

- 런타임: `fastapi`, `uvicorn[standard]`. `uv add`로 추가해 `uv.lock`에 기록한다.
- 개발: `pytest`, `httpx`를 `uv add --dev`로 추가한다. 테스트는 `fastapi.testclient.TestClient`(내부적으로 httpx 사용)를 쓴다.
- 테스트 대상: `GET /api/v1/health` 200 + 본문, `GET /health` 404, `POST /api/v1/health` 405.
- pytest 설정은 `pyproject.toml`의 `[tool.pytest.ini_options]`에 `testpaths = ["tests"]`만 둔다. src 레이아웃은 `uv sync`가 프로젝트를 editable로 설치하므로 `pythonpath` 설정이 필요 없다.

### 5. Vite 개발 서버: 포트 고정과 `/api` 프록시

`vite.config.js`에 다음을 추가한다.

```js
server: {
  port: 5173,
  proxy: {
    '/api': { target: 'http://localhost:8000', changeOrigin: true },
  },
},
```

- `rewrite`는 사용하지 않는다. 백엔드가 이미 `/api/v1` prefix를 가지므로 경로를 그대로 전달한다.
- `strictPort`는 켜지 않는다. 5173이 이미 사용 중이면 Vite가 다른 포트로 뜨는데, 프록시는 포트와 무관하게 동작한다. 단 spec과 README의 포트 안내는 5173 기준이다.
- 대안: 백엔드에 CORS 허용 + 프론트에서 `http://localhost:8000` 직접 호출. 운영 환경과 호출 방식이 달라지고 CORS 설정이 늘어난다. 프록시가 모노레포 개발 흐름과 운영 리버스 프록시 구조에 더 가깝다.

### 6. 프론트 api 계층: `fetch` 기반 얇은 클라이언트

```
testui/src/api/
+-- client.js          # request(path, options): fetch 래퍼, 비정상 응답은 Error throw
+-- health.js          # getHealth(): client를 통해 GET /api/v1/health
+-- __tests__/
    +-- health.spec.js
```

- `client.js`는 `BASE_URL = '/api'` 상대 경로를 쓰고, `response.ok`가 아니면 `Error`를 던진다. JSON 파싱도 한 곳에서 처리한다. 이후 인증 헤더나 공통 에러 처리를 이 파일에 모은다.
- 새 의존성을 추가하지 않기 위해 axios 대신 내장 `fetch`를 사용한다.
- 홈 화면 상태 로직은 컴포넌트에서 `getHealth()`를 호출하는 방식으로 두되, 컴포넌트 안에 `fetch`를 직접 쓰지 않는다. 상태(`loading` / `ok` / `error`)는 컴포넌트 로컬 `ref`로 관리하고, pinia 스토어는 이번 범위에서 만들지 않는다. 전역 공유가 필요해지면 그때 승격한다.

### 7. 홈 화면 변경: 데모 콘텐츠 교체 최소화

`HomeView.vue`의 `TheWelcome` 데모를 그대로 두고, 그 위에 백엔드 상태 표시 컴포넌트 `components/ApiStatus.vue`를 추가한다. 데모 코드 삭제는 이번 change의 목적이 아니므로 하지 않는다. `ApiStatus.vue`는 마운트 시 `getHealth()`를 호출하고 세 상태를 텍스트로 표시한다. 상태별로 `data-testid`(`api-status-loading`, `api-status-ok`, `api-status-error`)를 둬서 테스트가 문구에 의존하지 않게 한다.

### 8. 테스트 전략

- `apiserver`: pytest 단위/API 테스트(위 4번).
- `testui`: vitest로 `health.js`(fetch를 `vi.stubGlobal`로 대체해 성공/실패 검증)와 `ApiStatus.vue`(`getHealth`를 `vi.mock`으로 대체해 세 상태 검증)를 테스트한다.
- 프록시 연결은 두 서버를 실제로 띄워 수동으로 확인한다(`curl http://localhost:5173/api/v1/health`). 자동화된 E2E는 범위 밖이다.

### 9. 루트 문서

루트 `README.md`에 저장소 구조, 사전 요구사항(uv, Node.js ^22.18.0 또는 >=24.12.0), 각 앱 설치/실행/테스트 명령, 접속 주소(5173, 8000)를 적는다. 두 서버는 터미널 두 개로 각각 실행한다. 루트 `.gitignore`는 만들지 않는다(각 앱이 자체 `.gitignore`를 가지고 있다). 루트 레벨에서 무시할 파일이 생기면 그때 추가한다.

## Risks / Trade-offs

- **[Python 3.12 다운로드 실패(오프라인/프록시 환경)]** → `uv python install 3.12`가 실패하면 3.12를 수동 설치한 뒤 `uv venv --python <경로>`를 사용한다. README에 사전 요구사항으로 명시한다.
- **[기존 `.venv`(3.15)와 `uv.lock`이 3.12와 불일치]** → `.venv`를 삭제하고 `uv sync`로 재생성하며, `requires-python` 변경으로 `uv.lock`이 다시 해석된다. `.venv`는 git에 포함되지 않는다.
- **[`reload=True`와 `uv run apiserver` 조합]** → 스크립트 진입점에서 reload를 쓰면 import 문자열(`"apiserver.main:app"`)로 앱을 지정해야 한다. 설계에서 이미 문자열 방식을 채택했다. Windows에서 reload가 동작하지 않는 문제가 있으면 `--reload` 없이 실행하도록 완화한다.
- **[Node 버전]** → `package.json`의 `engines`(`^22.18.0 || >=24.12.0`)를 따른다. 현재 로컬 Node는 v26.13.1로 범위를 만족한다.
- **[프록시 대상이 꺼져 있을 때 Vite가 500/504 응답]** → 프론트는 2xx가 아닌 응답과 네트워크 오류를 모두 실패로 취급하므로(spec `dev-environment`) 화면은 오류 상태를 표시한다.
- **[`GET /health` 404 시나리오가 FastAPI 기본 동작에 의존]** → 별도 코드 없이 라우트가 `/api/v1`에만 등록되면 충족된다. 테스트로 고정한다.
