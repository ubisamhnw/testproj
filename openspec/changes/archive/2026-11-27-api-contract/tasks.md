# Tasks

## 1. apiserver: 계약 렌더링과 operationId

- [x] 1.1 `apiserver/tests/test_contract.py`에 `operationId` 테스트를 먼저 작성한다: 모든 operation에 `operationId`가 있고 중복이 없으며, `GET /api/v1/health`의 값이 `get_health`이다. 검증: 구현 전에는 `uv run pytest tests/test_contract.py`가 실패한다(현재 값이 `get_health_api_v1_health_get`).
- [x] 1.2 `apiserver/src/apiserver/api/v1/health.py`의 `@router.get("/health", ...)`에 `operation_id="get_health"`를 지정한다. 검증: `uv run pytest tests/test_contract.py`의 operationId 테스트가 통과하고, 기존 `tests/test_health.py` 4개도 계속 통과한다.
- [x] 1.3 `apiserver/src/apiserver/contract.py`를 구현한다: `CONTRACT_PATH`(파일 위치 기준으로 루트 `contracts/openapi.json`), `EXPORT_COMMAND` 상수, `render_openapi(app) -> bytes`(`indent=2`, `sort_keys=True`, `ensure_ascii=False`, UTF-8, 끝 개행 1개, LF), `write_contract(app)`(`write_bytes` 사용). 검증: `uv run python -c "from apiserver.contract import CONTRACT_PATH; print(CONTRACT_PATH)"`가 `<저장소>/contracts/openapi.json`을 출력하고, 출력된 바이트에 `\r`이 없다.

## 2. apiserver: export 스크립트와 드리프트 검사

- [x] 2.1 `apiserver/tests/test_contract.py`에 나머지 테스트를 먼저 추가한다: (a) `test_contract_file_matches_app` - 파일이 없거나 `render_openapi(create_app())`와 다르면 `EXPORT_COMMAND`를 담은 메시지로 실패, (b) `test_contract_is_lf_only_json_with_trailing_newline` - `\r` 없음, 끝 개행 1개, 유효한 JSON이며 `openapi`가 `3.`으로 시작, (c) `CONTRACT_PATH.parent.name == "contracts"` 경로 고정. 검증: `contracts/openapi.json`이 없는 상태에서 `uv run pytest`가 (a)(b)에서 실패하고 실패 메시지에 export 명령이 보인다.
- [x] 2.2 `apiserver/scripts/export_openapi.py`를 만든다(`create_app()`으로 앱을 만들어 `write_contract()` 호출, 쓴 경로를 출력). 루트에 `contracts/` 폴더를 만들고 `apiserver`에서 `uv run python scripts/export_openapi.py`를 실행해 `contracts/openapi.json`을 생성한다. 검증: 파일이 생성되고 `"/api/v1/health"`와 `"operationId": "get_health"`를 포함하며, 서버를 띄우지 않았다.
- [x] 2.3 결정성을 확인한다: export를 두 번 실행해 결과 파일이 바이트 단위로 같은지 비교하고(`sha256sum`), 다른 작업 디렉터리(루트와 `apiserver/scripts`)에서 실행해도 같은 파일이 갱신되는지 확인한다. 검증: 해시가 모두 같고 `uv run pytest`가 드리프트 검사를 포함해 모두 통과한다.
- [x] 2.4 드리프트 실패를 실제로 확인한다: `health.py`의 응답 모델에 임시로 필드를 추가해 `uv run pytest`가 드리프트 테스트에서 실패하고 메시지에 export 명령이 나오는지 보고, 변경을 되돌린 뒤 다시 통과하는지 확인한다. 검증: 실패 메시지에 `uv run python scripts/export_openapi.py`가 포함되고, 되돌린 뒤 `uv run pytest` 전체가 통과하며 `contracts/openapi.json`은 변경되지 않았다.
- [x] 2.5 루트 `.gitattributes`를 만들어 `contracts/openapi.json text eol=lf`를 지정한다. 검증: 파일이 존재하고 해당 줄을 포함하며, `testui/.gitattributes`와 충돌하지 않는다(`testui` 쪽은 `* text=auto eol=lf`).

## 3. testui: 프론트 API 호출의 계약 준수

- [x] 3.1 `testui/src/api/__tests__/contract.spec.js`를 먼저 작성한다: `node:fs`로 `contracts/openapi.json`을 읽고(`import.meta.url` 상대 경로), `../client`의 `request`를 `vi.mock`으로 대체해 `getHealth()`가 호출한 경로를 수집한 뒤 `/api`를 붙여 `GET /api/v1/health`가 계약 `paths`에 있는지 검증한다. 계약에 없는 경로를 넣었을 때 실패하는지 확인하는 음성 테스트도 하나 둔다(허용 경로 판별 함수에 `/api/v1/unknown`을 넣으면 `false`). 검증: `contracts/openapi.json`이 있으면 통과하고, 임시로 파일 이름을 바꾸면 실패한다.
- [x] 3.2 `testui`의 전체 테스트와 lint를 실행한다. 검증: `npm run test:unit -- --run`이 기존 9개와 새 테스트 모두 통과하고 `npm run lint`가 오류 없이 끝난다. `testui/package.json`의 의존성이 변경되지 않았다.

## 4. 문서

- [x] 4.1 루트 `README.md`에 "API 계약" 절을 추가한다: `contracts/openapi.json`의 역할, export 명령(`cd apiserver && uv run python scripts/export_openapi.py`), 드리프트 테스트 실패 시 대응(export 실행 후 diff 검토), API 변경 시 계약 파일을 코드와 함께 커밋한다는 규칙, `testui`에 새 api 함수를 추가하면 `contract.spec.js`에 항목을 추가한다는 규칙. 검증: README에 적힌 export 명령을 문서 그대로 실행하면 성공하고 파일이 변경되지 않는다(이미 최신).

## 5. 통합 확인

- [x] 5.1 처음부터 끝까지 흐름을 확인한다: `health.py`에 필드 하나를 추가 -> `uv run pytest`가 드리프트로 실패 -> README의 export 명령 실행 -> `contracts/openapi.json` diff에 새 필드가 보임 -> `uv run pytest` 통과 -> 변경을 되돌리고 export를 다시 실행해 원래 계약으로 복원. 검증: 각 단계의 결과를 직접 확인했고, 최종 상태에서 `uv run pytest`와 `npm run test:unit -- --run`이 모두 통과하며 `contracts/openapi.json`이 원래 내용과 같다.

## Workflow follow-up

- 구현 후 `openspec validate api-contract --strict`로 artifact 정합성을 확인한다.
- 리뷰가 끝나면 change를 archive해 `api-contract` spec을 `openspec/specs/`에 병합한다.
- 후속 후보: OpenAPI에서 클라이언트/타입 생성 도입 여부, CI에서 두 테스트 명령 실행.
