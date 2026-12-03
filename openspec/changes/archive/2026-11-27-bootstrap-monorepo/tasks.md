# Tasks

## 1. apiserver: Python 3.12 환경 전환

- [x] 1.1 `apiserver/pyproject.toml`의 `requires-python`을 `>=3.12`로 변경하고 `uv python pin 3.12`로 `apiserver/.python-version`을 `3.12`로 갱신한다. 검증: 두 파일 모두 3.12 계열을 가리킨다.
- [x] 1.2 기존 `apiserver/.venv`(3.15.2)를 삭제하고 `uv sync`로 3.12 가상환경을 재생성한다(3.12가 없으면 uv가 내려받는다). 검증: `uv run python --version`이 `Python 3.12.x`를 출력하고 `apiserver/.venv/pyvenv.cfg`의 `version_info`가 3.12.x이다.

## 2. apiserver: FastAPI health 엔드포인트

- [x] 2.1 `apiserver`에서 `uv add fastapi "uvicorn[standard]"`와 `uv add --dev pytest httpx`를 실행하고 `pyproject.toml`에 `[tool.pytest.ini_options] testpaths = ["tests"]`를 추가한다. 검증: `uv.lock`이 갱신되고 `uv run python -c "import fastapi, uvicorn, httpx, pytest"`가 오류 없이 끝난다.
- [x] 2.2 `apiserver/tests/test_health.py`를 먼저 작성한다: `GET /api/v1/health`는 200 + `{"status": "ok"}` + `application/json`, `GET /health`는 404, `POST /api/v1/health`는 405, 인증 헤더 없이도 200. 검증: 구현 전에는 `uv run pytest`가 실패한다(앱이 없음).
- [x] 2.3 `src/apiserver/api/v1/health.py`(응답 모델 포함 `GET /health`), `src/apiserver/api/v1/router.py`(`api_router`), 각 패키지의 `__init__.py`, `src/apiserver/main.py`(`create_app()`이 `prefix="/api/v1"`로 라우터 등록, `app = create_app()`)를 구현한다. 검증: `uv run pytest`가 2.2의 모든 테스트를 통과한다.
- [x] 2.4 `src/apiserver/__init__.py`의 `main()`을 `uvicorn.run("apiserver.main:app", host="127.0.0.1", port=8000, reload=True)` 호출로 바꾼다. 검증: `uv run apiserver`로 서버가 뜨고 `curl http://localhost:8000/api/v1/health`가 200과 `{"status":"ok"}`를 반환한다. 확인 후 서버를 종료한다.

## 3. testui: /api 프록시와 api 계층

- [x] 3.1 `testui/vite.config.js`에 `server: { port: 5173, proxy: { '/api': { target: 'http://localhost:8000', changeOrigin: true } } }`를 추가한다. 검증: `npm run dev`가 5173에서 뜨고, apiserver를 함께 띄운 상태에서 `curl http://localhost:5173/api/v1/health`가 200과 `{"status":"ok"}`를 반환한다. apiserver를 끄면 성공 응답이 오지 않는다.
- [x] 3.2 `testui/src/api/__tests__/health.spec.js`를 먼저 작성한다: `fetch`를 `vi.stubGlobal`로 대체해 (a) 성공 시 `{status: 'ok'}` 반환, (b) 2xx가 아닌 응답이면 `Error` throw, (c) 네트워크 오류 시 reject, (d) 요청 URL이 `/api/v1/health`인지 검증한다. 검증: 구현 전에는 `npm run test:unit -- --run`이 실패한다.
- [x] 3.3 `testui/src/api/client.js`(`/api` 상대 경로 기반 `request()`, `response.ok`가 아니면 `Error` throw, JSON 파싱)와 `testui/src/api/health.js`(`getHealth()`)를 구현한다. 검증: `npm run test:unit -- --run`에서 3.2의 테스트가 통과한다.

## 4. testui: 홈 화면 백엔드 상태 표시

- [x] 4.1 `testui/src/components/__tests__/ApiStatus.spec.js`를 먼저 작성한다: `@/api/health`의 `getHealth`를 `vi.mock`으로 대체해 조회 중(`api-status-loading`), 정상(`api-status-ok`), 실패(`api-status-error`) 세 상태가 `data-testid`로 구분되어 렌더링되는지, 실패해도 마운트가 예외 없이 끝나는지 검증한다. 검증: 구현 전에는 테스트가 실패한다.
- [x] 4.2 `testui/src/components/ApiStatus.vue`를 구현한다(마운트 시 `getHealth()` 호출, 컴포넌트 안에 `fetch` 직접 사용 금지, 상태는 로컬 `ref`)하고 `testui/src/views/HomeView.vue`가 `TheWelcome` 위에 `ApiStatus`를 렌더링하게 한다. 검증: `npm run test:unit -- --run`이 기존 `HelloWorld` 테스트를 포함해 모두 통과하고 `grep -rn "fetch(" testui/src --include=*.vue`에 스캐폴드 데모 `TheWelcome.vue`의 Vue DevTools 호출(`/__open-in-editor`, 백엔드 호출 아님) 외에 결과가 없다.
- [x] 4.3 `npm run lint`와 `npm run build`를 실행한다. 검증: 두 명령이 오류 없이 끝나고 `testui/src` 아래에 `.ts` 파일과 `tsconfig*.json`이 없다.

## 5. 루트 문서와 통합 확인

- [x] 5.1 루트 `README.md`를 작성한다: 저장소 구조, 사전 요구사항(uv, Node ^22.18.0 또는 >=24.12.0), `apiserver` 설치/실행(`uv sync`, `uv run apiserver`)/테스트(`uv run pytest`), `testui` 설치/실행(`npm install`, `npm run dev`)/테스트(`npm run test:unit -- --run`), 접속 주소(5173, 8000). 검증: README의 명령을 문서에 적힌 그대로 순서대로 실행해 모두 성공한다.
- [x] 5.2 통합 확인: 두 서버를 함께 띄우고 브라우저에서 `http://localhost:5173`을 열어 홈 화면에 정상 표시가 나타나는지, apiserver를 종료하고 새로고침하면 오류 표시가 나타나고 화면이 계속 동작하는지 확인한다. 검증: 두 상태를 직접 확인했고, `uv run pytest`와 `npm run test:unit -- --run`이 모두 통과한다.

## Workflow follow-up

- 구현 후 `openspec validate bootstrap-monorepo`로 artifact 정합성을 확인한다.
- 리뷰가 끝나면 change를 archive해 `api-health`, `dev-environment` spec을 `openspec/specs/`에 병합한다.
- 다음 change `api-contract`에서 OpenAPI export와 드리프트 검사를 다룬다.
