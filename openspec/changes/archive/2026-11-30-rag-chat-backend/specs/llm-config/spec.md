# Spec Delta

## Purpose

LLM 제공자, 모델, 자격 증명을 환경변수로 설정하고, 자격 증명이 없어도 개발과 테스트가 가능한 기본 동작을 보장하며, 비밀값이 저장소와 응답에 노출되지 않도록 하는 규약을 정의한다.

## ADDED Requirements

### Requirement: 환경변수 기반 LLM 설정
시스템은 LLM 설정을 환경변수에서 읽어야 한다(SHALL). 지원하는 설정은 다음과 같다: 제공자(`LLM_PROVIDER`, 값은 `fake` 또는 `openai`), 모델 이름(`LLM_MODEL`), API 키(`LLM_API_KEY`), 호환 API 주소(`LLM_BASE_URL`, 선택). 프로젝트 루트나 `apiserver` 디렉터리의 `.env` 파일이 있으면 그 값도 읽어야 하며(SHALL), 실제 환경변수가 `.env`보다 우선해야 한다(MUST).

#### Scenario: 환경변수로 제공자 선택
- **WHEN** 서버가 `LLM_PROVIDER=openai`, `LLM_API_KEY=<키>`, `LLM_MODEL=<모델>`로 기동한다
- **THEN** 채팅 답변은 해당 제공자의 모델로 생성된다

#### Scenario: 환경변수가 .env보다 우선
- **GIVEN** `.env`에 `LLM_MODEL=a`가 있고 환경변수 `LLM_MODEL=b`가 설정되어 있다
- **WHEN** 서버가 기동한다
- **THEN** 사용되는 모델 이름은 `b`이다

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
`LLM_PROVIDER`가 지원하지 않는 값이거나, `openai`인데 `LLM_API_KEY`가 비어 있으면 시스템은 서버 기동 시점에 어떤 설정이 잘못됐는지 알려 주고 시작하지 않아야 한다(MUST). 요청이 들어온 뒤에야 설정 오류가 드러나서는 안 된다(MUST NOT).

#### Scenario: 알 수 없는 제공자
- **WHEN** 서버가 `LLM_PROVIDER=unknown`으로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 `LLM_PROVIDER`와 지원하는 값이 포함된다

#### Scenario: openai인데 키가 없음
- **WHEN** 서버가 `LLM_PROVIDER=openai`이고 `LLM_API_KEY`가 비어 있는 상태로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 `LLM_API_KEY`가 필요하다는 안내가 포함된다

### Requirement: 비밀값 비노출
시스템은 `LLM_API_KEY`를 로그, API 응답, 오류 이벤트, OpenAPI 계약 어디에도 출력해서는 안 된다(MUST NOT). 저장소에는 실제 키가 담긴 `.env`가 포함되어서는 안 되며(MUST NOT), 설정 항목과 예시 값만 담은 `.env.example`을 제공해야 한다(SHALL).

#### Scenario: .env.example 제공
- **WHEN** 개발자가 저장소를 처음 받는다
- **THEN** `apiserver/.env.example`이 존재한다
- **AND** 파일에는 `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL` 항목이 있고 `LLM_API_KEY`의 값은 비어 있다

#### Scenario: .env는 버전 관리에서 제외
- **WHEN** 개발자가 `apiserver/.gitignore`를 확인한다
- **THEN** `.env`가 무시 대상에 포함되어 있다

#### Scenario: 설정 객체 출력 시 키 가림
- **WHEN** 설정 객체를 문자열로 출력하거나 로그로 남긴다
- **THEN** `LLM_API_KEY`의 값은 나타나지 않는다
