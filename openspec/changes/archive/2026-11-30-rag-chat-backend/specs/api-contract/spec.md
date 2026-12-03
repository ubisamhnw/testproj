# Spec Delta

## ADDED Requirements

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
