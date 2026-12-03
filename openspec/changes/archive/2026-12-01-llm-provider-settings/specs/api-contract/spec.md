# Spec Delta

## ADDED Requirements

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
