# Spec Delta

## Purpose

사용자의 질문을 받아 관련 문서를 검색하고 LLM이 그 문서를 근거로 답변을 생성해, 답변과 참고 문서를 스트리밍으로 돌려주는 채팅 API와 대화 이력 유지 동작을 정의한다.

## ADDED Requirements

### Requirement: 채팅 스트리밍 엔드포인트
시스템은 `POST /api/v1/chat/stream` 요청을 받아 HTTP 200과 `text/event-stream` 응답으로 답변을 스트리밍해야 한다(SHALL). 요청 본문은 JSON이며 `question`(문자열)과 선택적 `conversation_id`(문자열)를 가져야 한다(MUST).

#### Scenario: 정상 질문
- **WHEN** 클라이언트가 `{"question": "RAG가 뭐야?"}`로 `POST /api/v1/chat/stream`을 요청한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다
- **AND** 응답 `Content-Type`은 `text/event-stream`으로 시작한다

#### Scenario: conversation_id 생략
- **WHEN** 클라이언트가 `conversation_id` 없이 질문을 보낸다
- **THEN** 시스템은 새 대화 식별자를 만들어 첫 이벤트로 알려 준다

### Requirement: 스트리밍 이벤트 종류와 순서
스트림은 다음 이벤트로만 구성되어야 한다(MUST): `start`(대화 식별자), `sources`(참고 문서 목록), `token`(답변 조각), 그리고 정상 종료 시 `done` 또는 실패 시 `error`. 한 스트림은 `start`로 시작하고 `done` 또는 `error` 중 정확히 하나로 끝나야 한다(MUST). 각 이벤트의 `data`는 JSON 객체여야 한다(MUST).

#### Scenario: 정상 스트림의 순서
- **WHEN** 클라이언트가 유효한 질문을 보낸다
- **THEN** 이벤트는 `start`, `sources`, 하나 이상의 `token`, `done` 순서로 도착한다
- **AND** `start`의 `data`에는 `conversation_id`가 있다
- **AND** `token`의 `data`에는 `text`(문자열)가 있다

#### Scenario: 이벤트 data 형식
- **WHEN** 클라이언트가 스트림의 어떤 이벤트든 읽는다
- **THEN** `data`는 유효한 JSON 객체로 파싱된다

### Requirement: 답변은 검색된 문서를 근거로 생성
시스템은 질문으로 문서를 검색한 뒤, 검색된 문서를 LLM의 입력 맥락에 포함해 답변을 생성해야 한다(SHALL). 검색된 문서는 `sources` 이벤트로 클라이언트에 전달되어야 하며(MUST), 각 항목은 `id`, `title`, `snippet`을 가져야 한다(MUST).

#### Scenario: 관련 문서가 있는 질문
- **GIVEN** 질문과 관련된 문서가 검색 대상에 있다
- **WHEN** 클라이언트가 그 질문을 보낸다
- **THEN** `sources` 이벤트에 하나 이상의 문서가 포함된다
- **AND** 각 문서는 `id`, `title`, `snippet`을 가진다

#### Scenario: 관련 문서가 없는 질문
- **GIVEN** 질문과 관련된 문서가 검색 대상에 없다
- **WHEN** 클라이언트가 그 질문을 보낸다
- **THEN** `sources` 이벤트의 문서 목록은 비어 있다
- **AND** 스트림은 오류 없이 `done`으로 끝난다

### Requirement: 대화 이력 유지
시스템은 같은 `conversation_id`로 이어지는 요청에서 이전 질문과 답변을 LLM의 입력 맥락에 포함해야 한다(SHALL). 서로 다른 `conversation_id`의 이력은 섞이지 않아야 한다(MUST). 이력은 서버 프로세스 메모리에만 유지되며 서버를 재시작하면 사라진다.

#### Scenario: 같은 대화에서 이어서 질문
- **GIVEN** 클라이언트가 `conversation_id`가 `c1`인 대화에서 한 번 질문했다
- **WHEN** 클라이언트가 같은 `c1`로 두 번째 질문을 보낸다
- **THEN** LLM 입력 맥락에 첫 질문과 그 답변이 포함된다

#### Scenario: 다른 대화는 이력이 분리됨
- **GIVEN** `c1` 대화에 이력이 있다
- **WHEN** 클라이언트가 `c2`로 질문을 보낸다
- **THEN** LLM 입력 맥락에 `c1`의 이력은 포함되지 않는다

### Requirement: 요청 검증
시스템은 `question`이 없거나 비어 있거나(공백만 포함) 길이가 4000자를 넘으면 스트림을 시작하지 않고 HTTP 422로 거부해야 한다(MUST). `conversation_id`가 주어지면 1~64자의 영문, 숫자, `-`, `_`만 허용해야 한다(MUST).

#### Scenario: 빈 질문
- **WHEN** 클라이언트가 `{"question": "   "}`를 보낸다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다
- **AND** 응답은 `text/event-stream`이 아니다

#### Scenario: 너무 긴 질문
- **WHEN** 클라이언트가 4001자의 `question`을 보낸다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

#### Scenario: 허용되지 않는 conversation_id
- **WHEN** 클라이언트가 `conversation_id`로 `../x`를 보낸다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

### Requirement: 스트림 중 오류 처리
스트림이 시작된 뒤 검색이나 LLM 호출에서 오류가 발생하면, 시스템은 `error` 이벤트(`code`와 사람이 읽을 수 있는 `message` 포함)를 보내고 스트림을 종료해야 한다(MUST). 오류 메시지에 API 키, 내부 스택 트레이스, 서버 파일 경로를 포함해서는 안 된다(MUST NOT).

#### Scenario: LLM 호출 실패
- **GIVEN** LLM 제공자가 오류를 반환한다
- **WHEN** 클라이언트가 질문을 보낸다
- **THEN** 스트림은 `error` 이벤트로 끝난다
- **AND** `error`의 `data`에는 `code`와 `message`가 있다
- **AND** `data` 어디에도 API 키 문자열이 포함되지 않는다

#### Scenario: 오류 이후 서버 지속
- **GIVEN** 한 요청이 `error`로 끝났다
- **WHEN** 클라이언트가 다음 요청을 보낸다
- **THEN** 서버는 정상적으로 응답한다

### Requirement: 클라이언트 연결 종료 처리
클라이언트가 스트림을 끊으면 시스템은 해당 요청의 생성 작업을 중단해야 한다(SHALL). 끊긴 요청 때문에 서버가 오류로 종료되거나 다른 요청에 영향을 주어서는 안 된다(MUST NOT).

#### Scenario: 답변 도중 연결 종료
- **GIVEN** 스트림이 진행 중이다
- **WHEN** 클라이언트가 연결을 끊는다
- **THEN** 서버는 해당 요청의 생성을 중단한다
- **AND** 이후 다른 요청은 정상적으로 처리된다
