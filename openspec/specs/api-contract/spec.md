# api-contract Specification

## Purpose

서버가 제공하는 REST API의 계약(OpenAPI 스펙)을 저장소의 파일로 기록하고, 그 파일이 서버 구현 및 프론트엔드의 API 사용과 어긋나지 않도록 보장하는 규약을 정의한다.

## Requirements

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

### Requirement: 스트리밍 엔드포인트의 계약 기록
`text/event-stream`으로 응답하는 엔드포인트는 계약에 요청 본문 스키마와 `200` 응답의 `text/event-stream` 미디어 타입을 기록해야 하며(MUST), `operationId`를 명시해야 한다(MUST). 스트리밍 엔드포인트가 추가되거나 요청 스키마가 바뀌면 드리프트 검사가 이를 감지해야 한다(SHALL).

#### Scenario: 채팅 스트림이 계약에 기록됨
- **WHEN** 개발자가 `contracts/openapi.json`에서 `POST /api/v1/chat/stream`을 확인한다
- **THEN** `requestBody`에 `question`과 `conversation_id`를 가진 JSON 스키마가 정의되어 있다
- **AND** `200` 응답에 `text/event-stream` 미디어 타입이 정의되어 있다
- **AND** `operationId`는 `chat_stream`이다

#### Scenario: 요청 스키마 변경 감지
- **GIVEN** 개발자가 채팅 요청 모델에 필드를 추가하고 계약 파일은 갱신하지 않았다
- **WHEN** 개발자가 `apiserver`에서 `uv run pytest`를 실행한다
- **THEN** 드리프트 검사가 실패한다

### Requirement: 프론트엔드 API 호출의 계약 준수
`testui`의 api 계층(`src/api/`)이 호출하는 모든 경로와 HTTP 메서드는 `contracts/openapi.json`에 정의되어 있어야 하며(MUST), 정의되지 않은 호출이 있으면 `testui`의 자동 테스트가 실패해야 한다(SHALL). 이 규칙은 일반 JSON 요청과 스트리밍(SSE) 요청 모두에 적용된다(MUST).

#### Scenario: 계약에 있는 호출
- **WHEN** 개발자가 `testui` 디렉터리에서 `npm run test:unit -- --run`을 실행한다
- **THEN** api 계층의 `getHealth()`가 호출하는 `GET /api/v1/health`가 계약에 존재함을 검증하는 테스트가 통과한다

#### Scenario: 계약에 없는 호출
- **GIVEN** api 계층에 계약에 정의되지 않은 경로를 호출하는 함수가 추가되었다
- **WHEN** 개발자가 `npm run test:unit -- --run`을 실행한다
- **THEN** 계약 준수 테스트가 실패한다

#### Scenario: 계약에 있는 스트리밍 호출
- **WHEN** 개발자가 `testui` 디렉터리에서 `npm run test:unit -- --run`을 실행한다
- **THEN** api 계층의 채팅 스트림 함수가 호출하는 `POST /api/v1/chat/stream`이 계약에 존재함을 검증하는 테스트가 통과한다

### Requirement: 계약 갱신 절차 문서화
루트 `README.md`는 계약 파일을 갱신하는 명령, 드리프트 검사가 실패했을 때의 대응, API 변경 시 계약 파일을 함께 커밋해야 한다는 규칙을 포함해야 한다(SHALL).

#### Scenario: API를 변경하려는 개발자
- **WHEN** 개발자가 루트 `README.md`의 계약 관련 절을 읽는다
- **THEN** export 명령이 문서에 있다
- **AND** 드리프트 검사 실패 시 export 명령을 실행해 파일을 갱신하라는 안내가 있다
- **AND** `contracts/openapi.json`을 코드와 함께 커밋해야 한다는 안내가 있다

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

### Requirement: LLM 설정 엔드포인트의 계약 기록
`llm` 엔드포인트는 각각 명시적인 `operationId`를 가져야 하며(MUST), 요청 본문 스키마를 계약에 기록해야 하고(MUST), 모두 세션 쿠키 인증을 요구하고 `401` 응답을 기록해야 한다(MUST). API 키를 받는 요청 필드는 계약에 쓰기 전용으로만 선언되어야 하며(MUST), 응답 스키마에는 키 원문을 담는 필드가 없어야 한다(MUST).

#### Scenario: llm 엔드포인트가 계약에 기록됨
- **WHEN** 개발자가 `contracts/openapi.json`에서 `/api/v1/llm/*` 경로의 operation을 확인한다
- **THEN** 각 operation은 고유하고 명시적인 `operationId`를 가진다
- **AND** 각 operation에 세션 쿠키 인증과 `401` 응답이 정의되어 있다

#### Scenario: API 키 필드는 쓰기 전용
- **WHEN** 개발자가 설정 저장과 모델 조회의 요청 스키마를 확인한다
- **THEN** `api_key` 필드는 쓰기 전용(`writeOnly`)이고 기본값과 예시가 없다

#### Scenario: 응답 스키마에 키 원문이 없음
- **WHEN** 개발자가 설정 조회의 응답 스키마를 확인한다
- **THEN** 키 원문을 담는 필드가 없고, 키 설정 여부와 마스킹된 값만 있다

#### Scenario: llm 계약 변경 감지
- **GIVEN** 개발자가 llm 요청 모델에 필드를 추가하고 계약 파일은 갱신하지 않았다
- **WHEN** 개발자가 `apiserver`에서 `uv run pytest`를 실행한다
- **THEN** 드리프트 검사가 실패한다
