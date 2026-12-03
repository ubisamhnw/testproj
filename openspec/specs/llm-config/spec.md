# llm-config Specification

## Purpose

LLM 제공자, 모델, 자격 증명을 환경변수로 설정하고, 자격 증명이 없어도 개발과 테스트가 가능한 기본 동작을 보장하며, 비밀값이 저장소와 응답에 노출되지 않도록 하는 규약을 정의한다.

## Requirements

### Requirement: 환경변수 기반 LLM 설정
시스템은 서버 기본 LLM 설정을 환경변수에서 읽어야 한다(SHALL). 이 설정은 사용자가 자기 LLM 설정을 저장하지 않았을 때 쓰이는 기본값이다. 지원하는 설정은 다음과 같다: 제공자(`LLM_PROVIDER`, 값은 `fake`, `openai`, `openrouter`, `custom`), 모델 이름(`LLM_MODEL`), API 키(`LLM_API_KEY`), 서버 주소(`LLM_BASE_URL`, `custom`에서 필수). 프로젝트 루트나 `apiserver` 디렉터리의 `.env` 파일이 있으면 그 값도 읽어야 하며(SHALL), 실제 환경변수가 `.env`보다 우선해야 한다(MUST). 사용자가 저장한 LLM 설정은 이 서버 기본값보다 우선한다. 서버 소유자가 정한 값이므로 `LLM_BASE_URL`에는 사용자 설정용 주소 정책을 적용하지 않는다.

#### Scenario: 환경변수로 제공자 선택
- **GIVEN** 사용자가 자기 LLM 설정을 저장하지 않았다
- **WHEN** 서버가 `LLM_PROVIDER=openai`, `LLM_API_KEY=<키>`, `LLM_MODEL=<모델>`로 기동하고 그 사용자가 채팅한다
- **THEN** 채팅 답변은 해당 제공자의 모델로 생성된다

#### Scenario: 사설 서버를 서버 기본값으로 사용
- **WHEN** 서버가 `LLM_PROVIDER=custom`, `LLM_BASE_URL=http://10.1.2.3:11434/v1`, `LLM_MODEL=<모델>`로 기동하고 설정이 없는 사용자가 채팅한다
- **THEN** 채팅 답변은 그 사설 서버로 생성된다

#### Scenario: 환경변수가 .env보다 우선
- **GIVEN** `.env`에 `LLM_MODEL=a`가 있고 환경변수 `LLM_MODEL=b`가 설정되어 있다
- **WHEN** 서버가 기동한다
- **THEN** 사용되는 모델 이름은 `b`이다

#### Scenario: 사용자 설정이 서버 기본값보다 우선
- **GIVEN** 서버가 `LLM_PROVIDER=fake`로 기동했다
- **WHEN** 사용자가 `openai` 설정을 저장하고 채팅한다
- **THEN** 그 사용자의 답변은 사용자가 저장한 설정으로 생성된다
- **AND** 서버의 `LLM_*` 값은 바뀌지 않는다

### Requirement: 키 없이 동작하는 기본값
`LLM_PROVIDER`가 설정되지 않으면 시스템은 `fake` 제공자로 동작해야 한다(MUST). `fake` 제공자는 외부 네트워크 호출 없이, 같은 입력에 항상 같은 토큰 순서로 답변을 만들어야 한다(MUST).

#### Scenario: 아무 설정 없이 기동
- **GIVEN** LLM 관련 환경변수가 하나도 없다
- **WHEN** 서버가 기동하고 클라이언트가 질문을 보낸다
- **THEN** 외부 네트워크 호출 없이 답변이 스트리밍된다

#### Scenario: fake 제공자의 결정성
- **WHEN** 같은 질문과 같은 검색 결과로 `fake` 제공자가 두 번 답변한다
- **THEN** 두 답변의 토큰 순서와 내용이 동일하다

### Requirement: 잘못된 설정은 기동 시점에 거부
`LLM_PROVIDER`가 지원하지 않는 값이거나, 키가 필수인 제공자(`openai`, `openrouter`)인데 `LLM_API_KEY`가 비어 있거나, `custom`인데 `LLM_BASE_URL`이 비어 있으면 시스템은 서버 기동 시점에 어떤 설정이 잘못됐는지 알려 주고 시작하지 않아야 한다(MUST). 주소가 고정인 제공자(`openai`, `openrouter`)에 `LLM_BASE_URL`이 설정되어 있으면 이를 무시하지 않고 `custom`을 쓰라는 안내와 함께 기동을 거부해야 한다(MUST). 요청이 들어온 뒤에야 설정 오류가 드러나서는 안 된다(MUST NOT).

#### Scenario: 알 수 없는 제공자
- **WHEN** 서버가 `LLM_PROVIDER=unknown`으로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 `LLM_PROVIDER`와 지원하는 값이 포함된다

#### Scenario: openai인데 키가 없음
- **WHEN** 서버가 `LLM_PROVIDER=openai`이고 `LLM_API_KEY`가 비어 있는 상태로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 `LLM_API_KEY`가 필요하다는 안내가 포함된다

#### Scenario: openrouter인데 키가 없음
- **WHEN** 서버가 `LLM_PROVIDER=openrouter`이고 `LLM_API_KEY`가 비어 있는 상태로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 `LLM_API_KEY`가 필요하다는 안내가 포함된다

#### Scenario: custom인데 주소가 없음
- **WHEN** 서버가 `LLM_PROVIDER=custom`이고 `LLM_BASE_URL`이 비어 있는 상태로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 `LLM_BASE_URL`이 필요하다는 안내가 포함된다

#### Scenario: custom은 키 없이 기동됨
- **WHEN** 서버가 `LLM_PROVIDER=custom`이고 `LLM_BASE_URL`만 있고 `LLM_API_KEY`는 비어 있는 상태로 기동한다
- **THEN** 서버는 정상적으로 기동한다

#### Scenario: 주소가 고정인 제공자에 주소를 지정
- **WHEN** 서버가 `LLM_PROVIDER=openai`이고 `LLM_BASE_URL`이 설정된 상태로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 다른 서버를 쓰려면 `LLM_PROVIDER=custom`을 쓰라는 안내가 포함된다

### Requirement: 비밀값 비노출
시스템은 `LLM_API_KEY`와 `SETTINGS_ENCRYPTION_KEY`를 로그, API 응답, 오류 이벤트, OpenAPI 계약 어디에도 출력해서는 안 된다(MUST NOT). 저장소에는 실제 키가 담긴 `.env`가 포함되어서는 안 되며(MUST NOT), 설정 항목과 예시 값만 담은 `.env.example`을 제공해야 한다(SHALL).

#### Scenario: .env.example 제공
- **WHEN** 개발자가 저장소를 처음 받는다
- **THEN** `apiserver/.env.example`이 존재한다
- **AND** 파일에는 `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`, `SETTINGS_ENCRYPTION_KEY` 항목이 있고 `LLM_API_KEY`와 `SETTINGS_ENCRYPTION_KEY`의 값은 비어 있다

#### Scenario: .env는 버전 관리에서 제외
- **WHEN** 개발자가 `apiserver/.gitignore`를 확인한다
- **THEN** `.env`가 무시 대상에 포함되어 있다

#### Scenario: 설정 객체 출력 시 키 가림
- **WHEN** 설정 객체를 문자열로 출력하거나 로그로 남긴다
- **THEN** `LLM_API_KEY`와 `SETTINGS_ENCRYPTION_KEY`의 값은 나타나지 않는다

### Requirement: 사용자 키 암호화용 마스터 키
시스템은 환경변수 `SETTINGS_ENCRYPTION_KEY`로 사용자 API 키를 암호화하는 마스터 키를 받아야 한다(SHALL). 이 값이 비어 있거나 형식이 올바르지 않으면 서버 기동 시점에 어떤 설정이 문제인지 알려 주고 기동을 거부해야 한다(MUST). 코드에 기본 마스터 키를 두어서는 안 된다(MUST NOT).

#### Scenario: 마스터 키가 없음
- **WHEN** 서버가 `SETTINGS_ENCRYPTION_KEY` 없이 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 `SETTINGS_ENCRYPTION_KEY`가 필요하다는 안내와 키를 만드는 방법이 포함된다

#### Scenario: 형식이 올바르지 않은 마스터 키
- **WHEN** 서버가 형식이 올바르지 않은 `SETTINGS_ENCRYPTION_KEY`로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 마스터 키 값은 포함되지 않는다

#### Scenario: 올바른 마스터 키
- **WHEN** 서버가 올바른 형식의 `SETTINGS_ENCRYPTION_KEY`로 기동한다
- **THEN** 서버는 정상적으로 기동한다

### Requirement: 호출 시간 제한과 주소 정책 설정
시스템은 환경변수로 LLM 호출의 시간 제한(`LLM_REQUEST_TIMEOUT_SECONDS`, 기본 120초)과 모델 목록 조회의 시간 제한(`LLM_MODELS_TIMEOUT_SECONDS`, 기본 10초)을 받아야 한다(SHALL). 값은 양수여야 하며 그렇지 않으면 기동을 거부해야 한다(MUST). 사용자가 지정하는 사설 서버 주소를 제한하기 위해 허용 호스트 목록(`LLM_ALLOWED_BASE_URL_HOSTS`, 쉼표 구분, 기본 비어 있음)과 공인 주소만 허용하는 강화 옵션(`LLM_RESTRICT_BASE_URL_TO_PUBLIC`, 기본 꺼짐)을 받아야 한다(SHALL).

#### Scenario: 기본값
- **GIVEN** 이 환경변수들이 하나도 설정되어 있지 않다
- **WHEN** 서버가 기동한다
- **THEN** 호출 시간 제한은 120초, 모델 목록 조회 시간 제한은 10초다
- **AND** 허용 호스트 목록은 비어 있고 공인 주소만 허용하는 옵션은 꺼져 있다

#### Scenario: 잘못된 시간 제한
- **WHEN** 서버가 `LLM_REQUEST_TIMEOUT_SECONDS=0` 또는 음수로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 해당 환경변수 이름이 포함된다

#### Scenario: 허용 호스트 목록 읽기
- **WHEN** 서버가 `LLM_ALLOWED_BASE_URL_HOSTS=10.1.2.3,lmstudio.corp.local`로 기동한다
- **THEN** 두 호스트가 허용 목록으로 쓰인다
