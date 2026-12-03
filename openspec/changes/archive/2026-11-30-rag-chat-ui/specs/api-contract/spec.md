# Spec Delta

## MODIFIED Requirements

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
