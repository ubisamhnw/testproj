# dev-environment Specification

## Purpose

모노레포의 두 앱(`apiserver`, `testui`)을 개발자가 로컬에서 동일한 방식으로 설치, 실행, 검증할 수 있도록 하는 개발 환경 규약과 프론트-백엔드 연결 방식을 정의한다.

## Requirements

### Requirement: 백엔드 Python 3.12 환경
`apiserver`는 Python 3.12 계열을 기준으로 의존성을 설치하고 실행할 수 있어야 하며(MUST), 프로젝트가 선언하는 최소 Python 버전도 3.12여야 한다(MUST).

#### Scenario: uv로 가상환경 생성
- **WHEN** 개발자가 `apiserver` 디렉터리에서 `uv sync`를 실행한다
- **THEN** Python 3.12로 가상환경이 만들어진다
- **AND** 모든 의존성이 오류 없이 설치된다

#### Scenario: 선언된 Python 버전 확인
- **WHEN** 개발자가 `apiserver/pyproject.toml`과 `apiserver/.python-version`을 확인한다
- **THEN** 두 파일 모두 Python 3.12 계열을 가리킨다

### Requirement: 백엔드 로컬 실행
개발자는 한 개의 명령으로 `apiserver`를 포트 8000에서 실행할 수 있어야 한다(SHALL).

#### Scenario: 개발 서버 기동
- **WHEN** 개발자가 `apiserver` 디렉터리에서 문서화된 실행 명령을 실행한다
- **THEN** 서버가 포트 8000에서 요청을 받는다
- **AND** `GET http://localhost:8000/api/v1/health`가 HTTP 200을 반환한다

### Requirement: 프론트엔드 로컬 실행
개발자는 한 개의 명령으로 `testui` 개발 서버를 포트 5173에서 실행할 수 있어야 한다(SHALL).

#### Scenario: 개발 서버 기동
- **WHEN** 개발자가 `testui` 디렉터리에서 `npm run dev`를 실행한다
- **THEN** 개발 서버가 포트 5173에서 요청을 받는다

### Requirement: /api 프록시를 통한 백엔드 연결
`testui` 개발 서버는 `/api`로 시작하는 요청을 `http://localhost:8000`으로 전달해야 한다(MUST). 그래서 브라우저는 별도의 CORS 설정 없이 백엔드를 호출할 수 있어야 한다(SHALL).

#### Scenario: 프록시를 통한 health 조회
- **GIVEN** `apiserver`와 `testui` 개발 서버가 모두 실행 중이다
- **WHEN** 클라이언트가 `GET http://localhost:5173/api/v1/health`를 요청한다
- **THEN** 응답은 `apiserver`의 health 응답과 동일하게 HTTP 200과 `{"status": "ok"}`이다

#### Scenario: 백엔드가 꺼져 있을 때
- **GIVEN** `testui` 개발 서버만 실행 중이다
- **WHEN** 클라이언트가 `GET http://localhost:5173/api/v1/health`를 요청한다
- **THEN** 요청은 성공 응답을 반환하지 않는다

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

### Requirement: 스트리밍 응답의 프록시 통과
`testui` 개발 서버의 `/api` 프록시는 `text/event-stream` 응답을 버퍼링하지 않고 도착하는 대로 브라우저에 전달해야 한다(MUST).

#### Scenario: 프록시를 통한 스트림 수신
- **GIVEN** `apiserver`와 `testui` 개발 서버가 모두 실행 중이다
- **WHEN** 클라이언트가 `POST http://localhost:5173/api/v1/chat/stream`으로 질문을 보낸다
- **THEN** 이벤트가 전체 응답 완료를 기다리지 않고 순차적으로 도착한다

### Requirement: 홈 화면의 백엔드 상태 표시
`testui` 홈 화면은 백엔드 health 조회 결과를 사용자에게 표시해야 한다(SHALL). 조회 중, 정상, 실패 상태를 구분해 보여야 한다(SHALL).

#### Scenario: 백엔드 정상
- **WHEN** 홈 화면이 열리고 health 조회가 `{"status": "ok"}`를 반환한다
- **THEN** 화면에 백엔드가 정상임을 나타내는 표시가 나타난다

#### Scenario: 조회 중
- **WHEN** 홈 화면이 열리고 health 응답을 기다리는 중이다
- **THEN** 화면에 조회 중임을 나타내는 표시가 나타난다

#### Scenario: 백엔드 오류 또는 연결 실패
- **WHEN** health 조회가 네트워크 오류 또는 2xx가 아닌 응답으로 실패한다
- **THEN** 화면에 백엔드에 연결할 수 없음을 나타내는 표시가 나타난다
- **AND** 화면은 오류로 중단되지 않고 계속 사용할 수 있다

### Requirement: 프론트엔드는 JavaScript만 사용
`testui`의 소스 코드는 JavaScript로 작성되어야 하며(MUST), TypeScript 파일(`.ts`)과 TypeScript 설정(`tsconfig*.json`)을 포함해서는 안 된다(MUST NOT).

#### Scenario: 소스 파일 확인
- **WHEN** 개발자가 `testui/src` 하위 파일을 확인한다
- **THEN** `.ts` 확장자를 가진 파일이 존재하지 않는다

### Requirement: 자동 테스트 실행
각 앱은 자동화된 테스트를 한 개의 명령으로 실행할 수 있어야 하며(SHALL), 이번 change에서 추가한 동작은 테스트로 검증되어야 한다(SHALL).

#### Scenario: 백엔드 테스트 실행
- **WHEN** 개발자가 `apiserver` 디렉터리에서 `uv run pytest`를 실행한다
- **THEN** health 엔드포인트 테스트를 포함한 모든 테스트가 통과한다

#### Scenario: 프론트엔드 테스트 실행
- **WHEN** 개발자가 `testui` 디렉터리에서 `npm run test:unit -- --run`을 실행한다
- **THEN** api 계층과 홈 화면 상태 표시를 검증하는 테스트를 포함한 모든 테스트가 통과한다

### Requirement: 루트 실행 가이드 문서
루트 `README.md`는 두 앱의 설치, 동시 실행, 테스트 방법을 포함해야 한다(SHALL).

#### Scenario: 처음 저장소를 받은 개발자
- **WHEN** 개발자가 루트 `README.md`를 읽는다
- **THEN** 문서에 `apiserver` 설치/실행/테스트 명령이 있다
- **AND** 문서에 `testui` 설치/실행/테스트 명령이 있다
- **AND** 문서에 두 서버를 함께 띄웠을 때 접속할 주소(5173, 8000)가 있다
