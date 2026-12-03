# Proposal

## Why

`apiserver`는 FastAPI가 OpenAPI 스펙을 자동으로 만들어 주지만, 그 스펙은 서버를 띄워야만 볼 수 있고 저장소에 기록되지 않는다. 그래서 API가 바뀌어도 PR에서 변경이 보이지 않고, `testui`가 어떤 API를 기대하는지 확인할 계약 문서도 없다. 지금은 엔드포인트가 health 하나뿐이라 계약 관리 장치를 가장 싸게 들여놓을 수 있는 시점이다. users, auth 같은 기능을 얹기 전에 "API 변경은 반드시 스펙 diff로 드러난다"는 규칙을 먼저 세운다.

## What Changes

- `apiserver`에서 OpenAPI 스펙을 결정적인(재생성해도 같은) JSON 파일로 내보내는 export 스크립트를 추가한다.
- 내보낸 스펙을 루트 `contracts/openapi.json`으로 저장소에 커밋한다. 이 파일이 두 앱의 유일한 공유 접점이다.
- 커밋된 스펙이 현재 코드에서 생성한 스펙과 같은지 검사하는 드리프트 검사를 추가한다. 다르면 실패하고, 어떻게 고치는지 알려 준다.
- 드리프트 검사를 `apiserver`의 자동 테스트(`uv run pytest`)에 포함시켜, 별도 CI 없이도 어긋남이 바로 드러나게 한다.
- 자동 생성되는 `operationId`(예: `get_health_api_v1_health_get`)를 읽기 쉬운 이름으로 고정해, 계약 파일이 안정적이고 이후 클라이언트 생성에 쓸 수 있게 한다.
- `testui`에는 이번에 코드 생성기나 의존성을 추가하지 않는다. 대신 `testui`의 테스트가 `contracts/openapi.json`을 읽어, 프론트 api 계층이 호출하는 경로와 메서드가 계약에 존재하는지 검증한다.
- 루트 `README.md`에 계약 갱신 절차(export 명령, 드리프트 실패 시 대응)를 문서화한다.

### 범위 밖 (Out of Scope)

- OpenAPI에서 JS 클라이언트/타입을 자동 생성하는 도구 도입 (`testui`는 JavaScript만 쓰므로 이득이 작다. 필요해지면 별도 change로 다룬다)
- 응답 본문의 JSON Schema를 프론트 런타임에서 검증하는 기능
- CI 파이프라인 구성 (드리프트 검사는 로컬 `pytest`로 실행되며, 이후 CI에서 같은 명령을 호출하면 된다)
- 루트 단위 작업 러너(Makefile/justfile)
- API 버전 정책 변경이나 새 엔드포인트 추가

## Capabilities

### New Capabilities

- `api-contract`: 서버의 OpenAPI 스펙을 저장소의 계약 파일로 내보내고, 그 계약 파일이 서버 구현과 항상 일치하도록 검사하며, 프론트엔드가 계약에 없는 API를 호출하지 않도록 검증하는 규약.

### Modified Capabilities

(없음 - `api-health`와 `dev-environment`의 기존 요구사항은 바뀌지 않는다. 계약 관련 요구사항은 새 capability가 소유한다.)

## Impact

- **apiserver**: `scripts/export_openapi.py` 신규(또는 동등한 export 진입점), `src/apiserver/api/v1/health.py`(`operation_id` 지정), `tests/`에 드리프트 검사 테스트 신규. 런타임 의존성 추가 없음.
- **testui**: `src/api/__tests__/`에 계약 검증 테스트 신규. 런타임/개발 의존성 추가 없음(Node 내장 `fs`로 JSON을 읽는다).
- **루트**: `contracts/openapi.json` 신규, `README.md`에 계약 갱신 절차 추가.
- **개발 흐름 변화**: 이후 API를 바꾸는 PR은 코드와 `contracts/openapi.json`을 함께 갱신해야 `pytest`가 통과한다.
- **의존**: `bootstrap-monorepo`에서 만든 `apiserver.main`의 `create_app()`과 `testui/src/api/` 계층을 재사용한다.
