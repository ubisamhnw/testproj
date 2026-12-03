# Spec Delta

## MODIFIED Requirements

### Requirement: 프론트엔드 서버 통신 계층
`testui`에서 백엔드로 가는 모든 HTTP 요청은 `src/api/` 계층을 통해서만 이루어져야 하며(MUST), 컴포넌트와 뷰가 HTTP 호출을 직접 수행해서는 안 된다(MUST NOT). 요청 경로는 `/api`로 시작하는 상대 경로를 사용해야 한다(MUST). 이 규칙은 응답을 스트림으로 읽는 요청에도 동일하게 적용된다(MUST).

#### Scenario: 컴포넌트가 api 계층을 통해 health 조회
- **WHEN** 홈 화면이 백엔드 상태를 조회한다
- **THEN** 홈 화면은 `src/api/`가 제공하는 함수를 호출한다
- **AND** 컴포넌트 코드에는 `fetch` 등 HTTP 호출이 직접 포함되지 않는다

#### Scenario: 챗봇 화면이 api 계층을 통해 스트림을 읽음
- **WHEN** 챗봇 화면이 질문을 보내고 답변을 받는다
- **THEN** 챗봇 화면은 `src/api/`가 제공하는 스트림 함수를 호출한다
- **AND** 챗봇 화면과 그 하위 컴포넌트에는 `fetch`, `EventSource` 등 HTTP 호출이 직접 포함되지 않는다

## ADDED Requirements

### Requirement: 스트리밍 응답의 프록시 통과
`testui` 개발 서버의 `/api` 프록시는 `text/event-stream` 응답을 버퍼링하지 않고 도착하는 대로 브라우저에 전달해야 한다(MUST).

#### Scenario: 프록시를 통한 스트림 수신
- **GIVEN** `apiserver`와 `testui` 개발 서버가 모두 실행 중이다
- **WHEN** 클라이언트가 `POST http://localhost:5173/api/v1/chat/stream`으로 질문을 보낸다
- **THEN** 이벤트가 전체 응답 완료를 기다리지 않고 순차적으로 도착한다
