# Spec Delta

## Purpose

서버가 제공하는 REST API의 계약(OpenAPI 스펙)을 저장소의 파일로 기록하고, 그 파일이 서버 구현 및 프론트엔드의 API 사용과 어긋나지 않도록 보장하는 규약을 정의한다.

## ADDED Requirements

### Requirement: 계약 파일 위치와 형식
저장소는 루트 `contracts/openapi.json`에 서버의 OpenAPI 3.x 스펙을 JSON으로 포함해야 한다(SHALL). 이 파일은 `apiserver`와 `testui`가 공유하는 유일한 API 계약이어야 한다(MUST).

#### Scenario: 계약 파일 존재
- **WHEN** 개발자가 저장소를 처음 받는다
- **THEN** `contracts/openapi.json`이 존재한다
- **AND** 파일은 유효한 JSON이며 `openapi` 필드가 `3.`으로 시작한다

#### Scenario: 현재 엔드포인트 반영
- **WHEN** 개발자가 `contracts/openapi.json`의 `paths`를 확인한다
- **THEN** `/api/v1/health` 경로의 `get` 메서드가 정의되어 있다

### Requirement: 계약 파일 내보내기
개발자는 한 개의 명령으로 서버를 기동하지 않고 현재 코드로부터 OpenAPI 스펙을 생성해 `contracts/openapi.json`에 쓸 수 있어야 한다(SHALL).

#### Scenario: 스펙 내보내기 실행
- **WHEN** 개발자가 문서화된 export 명령을 실행한다
- **THEN** `contracts/openapi.json`이 현재 코드의 OpenAPI 스펙으로 갱신된다
- **AND** 서버 프로세스를 따로 띄우지 않아도 명령이 성공한다

#### Scenario: 코드가 바뀌지 않았을 때 재실행
- **GIVEN** 코드가 변경되지 않았다
- **WHEN** 개발자가 export 명령을 다시 실행한다
- **THEN** `contracts/openapi.json`의 내용이 이전과 바이트 단위로 동일하다

### Requirement: 결정적인 출력
내보낸 계약 파일은 같은 코드에 대해 실행 환경(운영체제, 실행 시각, 실행 횟수)과 무관하게 항상 같은 내용이어야 한다(MUST). 파일은 키 순서가 고정되고, 사람이 diff로 읽을 수 있게 들여쓰기되며, 끝에 개행 한 개를 가져야 한다(SHALL).

#### Scenario: 줄바꿈과 정렬
- **WHEN** Windows와 Linux에서 같은 코드로 export 명령을 실행한다
- **THEN** 두 결과 파일은 바이트 단위로 동일하다
- **AND** 줄바꿈은 `LF`이다

### Requirement: 읽기 쉬운 operationId
계약의 각 operation은 `operationId`를 가져야 하며(MUST), 경로와 메서드에서 자동 생성된 이름이 아니라 명시적으로 지정한 안정적인 이름이어야 한다(MUST).

#### Scenario: health operationId
- **WHEN** 개발자가 `contracts/openapi.json`에서 `GET /api/v1/health`의 `operationId`를 확인한다
- **THEN** 값은 `get_health`이다

#### Scenario: operationId 중복 없음
- **WHEN** 개발자가 계약의 모든 operation을 확인한다
- **THEN** 같은 `operationId`를 가진 operation은 둘 이상 존재하지 않는다

### Requirement: 계약 드리프트 검사
시스템은 커밋된 `contracts/openapi.json`이 현재 코드가 생성하는 스펙과 같은지 검사해야 하며(SHALL), 다르면 검사는 실패해야 한다(MUST). 실패 메시지에는 계약을 갱신하는 명령이 포함되어야 한다(SHALL).

#### Scenario: 계약이 최신일 때
- **GIVEN** `contracts/openapi.json`이 현재 코드의 스펙과 같다
- **WHEN** 개발자가 `apiserver`에서 `uv run pytest`를 실행한다
- **THEN** 드리프트 검사는 통과한다

#### Scenario: API를 바꾸고 계약을 갱신하지 않았을 때
- **GIVEN** 개발자가 엔드포인트나 응답 모델을 바꾸고 계약 파일은 갱신하지 않았다
- **WHEN** 개발자가 `uv run pytest`를 실행한다
- **THEN** 드리프트 검사가 실패한다
- **AND** 실패 메시지에 export 명령이 안내된다

#### Scenario: 계약 파일이 없을 때
- **GIVEN** `contracts/openapi.json`이 존재하지 않는다
- **WHEN** 개발자가 `uv run pytest`를 실행한다
- **THEN** 드리프트 검사가 실패한다
- **AND** 실패 메시지에 export 명령이 안내된다

### Requirement: 프론트엔드 API 호출의 계약 준수
`testui`의 api 계층(`src/api/`)이 호출하는 모든 경로와 HTTP 메서드는 `contracts/openapi.json`에 정의되어 있어야 하며(MUST), 정의되지 않은 호출이 있으면 `testui`의 자동 테스트가 실패해야 한다(SHALL).

#### Scenario: 계약에 있는 호출
- **WHEN** 개발자가 `testui` 디렉터리에서 `npm run test:unit -- --run`을 실행한다
- **THEN** api 계층의 `getHealth()`가 호출하는 `GET /api/v1/health`가 계약에 존재함을 검증하는 테스트가 통과한다

#### Scenario: 계약에 없는 호출
- **GIVEN** api 계층에 계약에 정의되지 않은 경로를 호출하는 함수가 추가되었다
- **WHEN** 개발자가 `npm run test:unit -- --run`을 실행한다
- **THEN** 계약 준수 테스트가 실패한다

### Requirement: 계약 갱신 절차 문서화
루트 `README.md`는 계약 파일을 갱신하는 명령, 드리프트 검사가 실패했을 때의 대응, API 변경 시 계약 파일을 함께 커밋해야 한다는 규칙을 포함해야 한다(SHALL).

#### Scenario: API를 변경하려는 개발자
- **WHEN** 개발자가 루트 `README.md`의 계약 관련 절을 읽는다
- **THEN** export 명령이 문서에 있다
- **AND** 드리프트 검사 실패 시 export 명령을 실행해 파일을 갱신하라는 안내가 있다
- **AND** `contracts/openapi.json`을 코드와 함께 커밋해야 한다는 안내가 있다
