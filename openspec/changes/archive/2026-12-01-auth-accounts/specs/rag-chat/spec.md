# Spec Delta

## MODIFIED Requirements

### Requirement: 채팅 스트리밍 엔드포인트
시스템은 로그인한 사용자의 `POST /api/v1/chat/stream` 요청을 받아 HTTP 200과 `text/event-stream` 응답으로 답변을 스트리밍해야 한다(SHALL). 로그인하지 않은 요청은 스트림을 시작하지 않고 HTTP 401로 거부해야 한다(MUST). 요청 본문은 JSON이며 `question`(문자열)과 선택적 `conversation_id`(문자열)를 가져야 한다(MUST).

#### Scenario: 정상 질문
- **GIVEN** 클라이언트가 로그인했다
- **WHEN** 클라이언트가 `{"question": "RAG가 뭐야?"}`로 `POST /api/v1/chat/stream`을 요청한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다
- **AND** 응답 `Content-Type`은 `text/event-stream`으로 시작한다

#### Scenario: conversation_id 생략
- **GIVEN** 클라이언트가 로그인했다
- **WHEN** 클라이언트가 `conversation_id` 없이 질문을 보낸다
- **THEN** 시스템은 새 대화 식별자를 만들어 첫 이벤트로 알려 준다

#### Scenario: 로그인하지 않은 요청
- **WHEN** 클라이언트가 세션 쿠키 없이 질문을 보낸다
- **THEN** 시스템은 HTTP 상태 코드 401을 반환한다
- **AND** 응답은 `text/event-stream`이 아니다

### Requirement: 대화 이력 유지
시스템은 같은 `conversation_id`로 이어지는 요청에서 이전 질문과 답변을 LLM의 입력 맥락에 포함해야 한다(SHALL). 서로 다른 `conversation_id`의 이력은 섞이지 않아야 한다(MUST). 대화는 그것을 만든 사용자에게 속하며, 다른 사용자는 그 `conversation_id`로 이력을 읽거나 이어 갈 수 없어야 한다(MUST). 이력은 서버 프로세스 메모리에만 유지되며 서버를 재시작하면 사라진다.

#### Scenario: 같은 대화에서 이어서 질문
- **GIVEN** 클라이언트가 `conversation_id`가 `c1`인 대화에서 한 번 질문했다
- **WHEN** 클라이언트가 같은 `c1`로 두 번째 질문을 보낸다
- **THEN** LLM 입력 맥락에 첫 질문과 그 답변이 포함된다

#### Scenario: 다른 대화는 이력이 분리됨
- **GIVEN** `c1` 대화에 이력이 있다
- **WHEN** 클라이언트가 `c2`로 질문을 보낸다
- **THEN** LLM 입력 맥락에 `c1`의 이력은 포함되지 않는다

#### Scenario: 다른 사용자의 대화에는 접근할 수 없음
- **GIVEN** `alice`가 `conversation_id`가 `c1`인 대화를 만들었다
- **WHEN** `bob`이 같은 `c1`로 질문을 보낸다
- **THEN** 시스템은 스트림을 시작하지 않고 HTTP 상태 코드 404를 반환한다
- **AND** LLM 입력 맥락에 `alice`의 이력은 포함되지 않는다

#### Scenario: 거부 응답이 소유자를 드러내지 않음
- **GIVEN** `alice`가 `conversation_id`가 `c1`인 대화를 만들었다
- **WHEN** `bob`이 같은 `c1`로 질문을 보내 거부된다
- **THEN** 응답은 "대화를 찾을 수 없음"이라는 고정된 오류 코드와 문구만 담는다
- **AND** 응답 어디에도 `alice`의 아이디, 사용자 식별자, 이력 내용이 포함되지 않는다
- **AND** 다른 사용자가 만들었다는 사실과 아무도 만든 적 없다는 사실을 구분할 수 있는 정보가 없다

#### Scenario: 아무도 쓰지 않은 id는 새 대화로 시작됨
- **GIVEN** 어떤 사용자도 `conversation_id` `c9`를 쓴 적이 없다
- **WHEN** `bob`이 `c9`로 질문한다
- **THEN** `bob`의 새 대화가 `c9`로 시작되고 이후 `bob`만 이어 갈 수 있다

#### Scenario: 내 대화는 계속 이어 갈 수 있음
- **GIVEN** `alice`가 `c1` 대화를 만들었다
- **WHEN** `alice`가 다시 `c1`로 질문한다
- **THEN** 대화가 정상적으로 이어진다
