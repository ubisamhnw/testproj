# Spec Delta

## ADDED Requirements

### Requirement: 인증 요구사항의 계약 기록
인증이 필요한 엔드포인트는 계약에 인증 방식(세션 쿠키)을 `securitySchemes`로 선언하고 각 operation에 적용해야 하며(MUST), `401` 응답을 기록해야 한다(MUST). 역할이 필요한 엔드포인트는 `403` 응답도 기록해야 한다(MUST). 인증이 필요 없는 엔드포인트(`health`, `login`)에는 인증 요구가 적용되지 않아야 한다(MUST).

#### Scenario: 채팅 엔드포인트가 인증을 요구함
- **WHEN** 개발자가 `contracts/openapi.json`에서 `POST /api/v1/chat/stream`을 확인한다
- **THEN** 해당 operation에 세션 쿠키 인증이 요구되어 있다
- **AND** `401` 응답이 정의되어 있다

#### Scenario: 관리자 엔드포인트가 역할을 요구함
- **WHEN** 개발자가 `contracts/openapi.json`에서 `/api/v1/admin/*` 경로의 operation을 확인한다
- **THEN** 각 operation에 `401`과 `403` 응답이 정의되어 있다

#### Scenario: health와 login은 인증이 없음
- **WHEN** 개발자가 `GET /api/v1/health`와 `POST /api/v1/auth/login`을 확인한다
- **THEN** 두 operation에는 인증 요구가 없다

#### Scenario: 인증 변경 감지
- **GIVEN** 개발자가 엔드포인트의 인증 요구를 바꾸고 계약 파일은 갱신하지 않았다
- **WHEN** 개발자가 `apiserver`에서 `uv run pytest`를 실행한다
- **THEN** 드리프트 검사가 실패한다

### Requirement: 인증 관련 엔드포인트의 계약 기록
`auth`와 `admin` 엔드포인트는 각각 명시적인 `operationId`를 가져야 하며(MUST), 요청 본문 스키마를 계약에 기록해야 한다(MUST). 계약은 비밀번호, 세션 식별자, 해시의 실제 값이나 예시 값을 담아서는 안 된다(MUST NOT).

#### Scenario: auth와 admin의 operationId
- **WHEN** 개발자가 `/api/v1/auth/*`와 `/api/v1/admin/*`의 모든 operation을 확인한다
- **THEN** 각 operation이 고유하고 명시적인 `operationId`를 가진다

#### Scenario: 계약에 비밀값이 없음
- **WHEN** 개발자가 `contracts/openapi.json` 전체를 검색한다
- **THEN** 실제 비밀번호나 세션 식별자로 보이는 값이 없다
