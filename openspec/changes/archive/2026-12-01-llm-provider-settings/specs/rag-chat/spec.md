# Spec Delta

## MODIFIED Requirements

### Requirement: 답변은 검색된 문서를 근거로 생성
시스템은 질문으로 문서를 검색한 뒤, 검색된 문서를 LLM의 입력 맥락에 포함해 답변을 생성해야 한다(SHALL). 답변을 생성하는 LLM은 요청한 사용자의 LLM 설정으로 만들어야 하며, 설정이 없으면 서버 기본 LLM을 써야 한다(MUST). 검색된 문서는 `sources` 이벤트로 클라이언트에 전달되어야 하며(MUST), 각 항목은 `id`, `title`, `snippet`을 가져야 한다(MUST).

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

#### Scenario: 사용자의 LLM 설정으로 답변
- **GIVEN** `alice`가 자기 LLM 설정을 저장했고 `bob`은 저장하지 않았다
- **WHEN** `alice`와 `bob`이 각각 질문을 보낸다
- **THEN** `alice`의 답변은 `alice`의 설정으로, `bob`의 답변은 서버 기본 LLM으로 생성된다

#### Scenario: 사내 사설 서버로 답변
- **GIVEN** `alice`가 `custom`과 사내 Ollama 서버 주소로 설정을 저장했다
- **WHEN** `alice`가 질문을 보낸다
- **THEN** 답변은 그 사설 서버가 생성한 토큰으로 스트리밍된다

#### Scenario: 대화 중 모델을 바꾸면 이력은 유지됨
- **GIVEN** `alice`가 한 대화에서 질문했고 그 뒤 LLM 설정의 모델을 바꿨다
- **WHEN** `alice`가 같은 `conversation_id`로 다음 질문을 보낸다
- **THEN** 이전 질문과 답변이 입력 맥락에 포함된다
- **AND** 답변은 바뀐 모델로 생성된다

#### Scenario: 사용할 수 없는 설정은 스트림 시작 전에 알림
- **GIVEN** 사용자의 저장된 키를 현재 마스터 키로 복호화할 수 없거나, 저장된 주소가 주소 정책에 더 이상 맞지 않는다
- **WHEN** 사용자가 질문을 보낸다
- **THEN** 시스템은 스트림을 시작하지 않고 HTTP 상태 코드 409를 반환한다
- **AND** 응답은 `text/event-stream`이 아니다
- **AND** 응답은 설정을 다시 저장하거나 확인하라는 안내를 담는다
- **AND** 응답과 로그에 키 원문, 마스터 키, 저장된 주소 전체가 없다

### Requirement: 스트림 중 오류 처리
스트림이 시작된 뒤 검색이나 LLM 호출에서 오류가 발생하면, 시스템은 `error` 이벤트(`code`와 사람이 읽을 수 있는 `message` 포함)를 보내고 스트림을 종료해야 한다(MUST). LLM 제공자가 사용자의 API 키를 거부한 경우에는 사용자가 고칠 수 있는 오류임을 알리는 별도 `code`(`llm_auth_error`)를 써야 한다(MUST). LLM 호출이 서버가 정한 시간 안에 끝나지 않은 경우에는 `code`는 `llm_error`로 하되 `message`로 시간 초과임을 구분해 알려야 한다(MUST). 오류 메시지에 API 키, 내부 스택 트레이스, 서버 파일 경로, 제공자의 원본 오류 문자열을 포함해서는 안 된다(MUST NOT).

#### Scenario: LLM 호출 실패
- **GIVEN** LLM 제공자가 오류를 반환한다
- **WHEN** 클라이언트가 질문을 보낸다
- **THEN** 스트림은 `error` 이벤트로 끝난다
- **AND** `error`의 `data`에는 `code`와 `message`가 있다
- **AND** `data` 어디에도 API 키 문자열이 포함되지 않는다

#### Scenario: 사용자의 키가 거부됨
- **GIVEN** 사용자가 저장한 API 키를 LLM 제공자가 거부한다
- **WHEN** 사용자가 질문을 보낸다
- **THEN** 스트림은 `code`가 `llm_auth_error`인 `error` 이벤트로 끝난다
- **AND** `message`는 설정에서 API 키를 확인하라는 안내를 담는다
- **AND** `data`와 서버 로그 어디에도 키 원문과 제공자의 원본 오류 문자열이 없다

#### Scenario: LLM 호출이 시간 초과됨
- **GIVEN** 사설 서버가 서버가 정한 시간 안에 응답하지 않는다
- **WHEN** 사용자가 질문을 보낸다
- **THEN** 스트림은 `code`가 `llm_error`인 `error` 이벤트로 끝난다
- **AND** `message`는 응답 시간이 초과되었다는 사실을 담는다
- **AND** `data`에 서버 주소나 제공자의 원본 오류 문자열이 없다

#### Scenario: 사설 서버에 연결할 수 없음
- **GIVEN** 사용자가 저장한 사설 서버에 연결할 수 없다
- **WHEN** 사용자가 질문을 보낸다
- **THEN** 스트림은 `code`가 `llm_error`인 `error` 이벤트로 끝난다
- **AND** `message`는 서버에 연결할 수 없으니 설정을 확인하라는 안내를 담는다

#### Scenario: 오류 이후 서버 지속
- **GIVEN** 한 요청이 `error`로 끝났다
- **WHEN** 클라이언트가 다음 요청을 보낸다
- **THEN** 서버는 정상적으로 응답한다
