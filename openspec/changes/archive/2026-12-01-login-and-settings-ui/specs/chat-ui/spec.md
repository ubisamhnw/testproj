# Spec Delta

## MODIFIED Requirements

### Requirement: 챗봇 화면 접근
`testui`는 `/chat` 경로에 챗봇 화면을 제공해야 하며(SHALL), 로그인한 사용자의 내비게이션에서 이 화면으로 이동할 수 있어야 한다(SHALL). 로그인하지 않은 사용자는 이 화면을 열 수 없고 로그인 화면으로 보내져야 한다(MUST).

#### Scenario: 내비게이션으로 이동
- **GIVEN** 사용자가 로그인했다
- **WHEN** 사용자가 내비게이션의 챗봇 링크를 선택한다
- **THEN** `/chat` 화면이 열린다
- **AND** 질문 입력창과 전송 버튼이 보인다

#### Scenario: 로그인 없이 접근
- **GIVEN** 사용자가 로그인하지 않았다
- **WHEN** 사용자가 `/chat`을 연다
- **THEN** 화면이 `/login`으로 이동하고 질문은 전송되지 않는다

### Requirement: 오류 표시와 재시도
스트림이 `error` 이벤트로 끝나거나 네트워크 오류로 실패하거나 스트림 시작 전에 오류 응답(`401`, `409`)을 받으면, 화면은 해당 답변 말풍선에 원인에 맞는 안내를 표시하고(SHALL) 같은 질문을 다시 보낼 수 있게 해야 한다(SHALL). 오류 후에도 화면은 계속 사용할 수 있어야 하고(MUST), 서버의 내부 정보를 그대로 노출해서는 안 된다(MUST NOT). 원인별 안내는 아래 시나리오가 정한다.

#### Scenario: 서버가 error 이벤트를 보냄
- **WHEN** 스트림이 `error` 이벤트로 끝난다
- **THEN** 답변 말풍선에 오류 안내와 "다시 시도" 동작이 나타난다
- **AND** 전송이 다시 활성화된다

#### Scenario: 네트워크 연결 실패
- **GIVEN** `apiserver`가 꺼져 있다
- **WHEN** 사용자가 질문을 보낸다
- **THEN** 답변 말풍선에 서버에 연결할 수 없다는 안내가 나타난다
- **AND** 화면은 오류로 중단되지 않는다

#### Scenario: LLM 키가 거부됨
- **GIVEN** 스트림이 `code`가 `llm_auth_error`인 `error` 이벤트로 끝난다
- **WHEN** 오류가 표시된다
- **THEN** 말풍선에 설정에서 API 키를 확인하라는 안내와 `/settings`로 가는 링크가 나타난다

#### Scenario: 사설 서버의 시간 초과와 연결 실패
- **GIVEN** 스트림이 `code`가 `llm_error`이고 `message`가 시간 초과나 연결 실패를 알리는 `error` 이벤트로 끝난다
- **WHEN** 오류가 표시된다
- **THEN** 말풍선에 서버가 준 `message` 문구가 보이고 "다시 시도" 동작이 나타난다

#### Scenario: 저장된 설정을 쓸 수 없음
- **GIVEN** 서버가 스트림 시작 전에 `409`와 `llm_settings_unusable`로 응답한다
- **WHEN** 사용자가 질문을 보낸다
- **THEN** 말풍선에 저장된 LLM 설정을 다시 확인해 저장하라는 안내와 `/settings`로 가는 링크가 나타난다

#### Scenario: 그 밖의 error 이벤트는 일반 안내
- **GIVEN** 스트림이 `llm_auth_error`와 `llm_error`가 아닌 코드의 `error` 이벤트로 끝난다
- **WHEN** 오류가 표시된다
- **THEN** 말풍선에 일반 오류 안내와 "다시 시도" 동작이 나타난다

#### Scenario: 세션이 만료됨
- **GIVEN** 서버가 `401`로 응답한다
- **WHEN** 사용자가 질문을 보낸다
- **THEN** 화면이 `/login`으로 이동한다
