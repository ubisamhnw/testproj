# account-admin Specification

## Purpose

공개 회원가입 없이 관리자만 계정을 만들고 관리하는 방식에서, 첫 관리자를 환경변수로 등록하는 절차와 관리자가 계정을 생성, 비활성화, 비밀번호 초기화하는 동작을 정의한다.

## Requirements

### Requirement: 환경변수로 첫 관리자 등록
시스템은 `ADMIN_USERNAME`과 `ADMIN_PASSWORD`가 설정되어 있고 `admin` 역할의 계정이 하나도 없으면, 서버 기동 시 그 값으로 관리자 계정을 만들어야 한다(SHALL). 이렇게 만든 계정은 비밀번호 변경이 필요한 상태여야 한다(MUST).

#### Scenario: 관리자가 없을 때 기동
- **GIVEN** DB에 관리자 계정이 없고 `ADMIN_USERNAME`, `ADMIN_PASSWORD`가 설정되어 있다
- **WHEN** 서버가 기동한다
- **THEN** 그 아이디의 `admin` 계정이 만들어진다
- **AND** 해당 계정은 `must_change_password`가 참이다

#### Scenario: 환경변수로 로그인
- **GIVEN** 서버가 환경변수로 관리자를 만들고 기동했다
- **WHEN** 클라이언트가 `ADMIN_USERNAME`과 `ADMIN_PASSWORD`로 로그인한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다

### Requirement: 환경변수는 기동 때 한 번만 사용
관리자 계정이 이미 하나라도 있으면 시스템은 `ADMIN_USERNAME`과 `ADMIN_PASSWORD`를 무시해야 한다(MUST). 환경변수 값으로 기존 계정의 비밀번호, 역할, 활성 상태를 바꿔서는 안 된다(MUST NOT).

#### Scenario: 재시작해도 비밀번호가 되돌아가지 않음
- **GIVEN** 관리자가 환경변수로 만들어진 뒤 비밀번호를 바꿨다
- **WHEN** 같은 환경변수로 서버를 다시 기동한다
- **THEN** 바꾼 비밀번호로 로그인할 수 있다
- **AND** 환경변수에 적힌 비밀번호로는 로그인할 수 없다

#### Scenario: 환경변수를 바꿔도 기존 관리자에 영향 없음
- **GIVEN** 관리자 계정이 이미 있다
- **WHEN** 서버가 다른 `ADMIN_USERNAME`으로 기동한다
- **THEN** 새 계정이 만들어지지 않는다

### Requirement: 잘못된 관리자 설정은 기동 시점에 거부
관리자가 하나도 없는데 `ADMIN_USERNAME` 또는 `ADMIN_PASSWORD`가 비어 있거나, 비밀번호가 정책(8자 이상)을 만족하지 않으면 시스템은 어떤 설정이 문제인지 알려 주고 기동을 거부해야 한다(MUST). 코드에 기본 관리자 계정이나 기본 비밀번호를 두어서는 안 된다(MUST NOT).

#### Scenario: 비밀번호가 짧음
- **GIVEN** DB에 관리자 계정이 없다
- **WHEN** 서버가 `ADMIN_PASSWORD`가 7자인 상태로 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 `ADMIN_PASSWORD`와 필요한 최소 길이가 포함된다
- **AND** 오류 메시지에 비밀번호 값은 포함되지 않는다

#### Scenario: 관리자도 환경변수도 없음
- **GIVEN** DB에 관리자 계정이 없다
- **WHEN** 서버가 `ADMIN_USERNAME`, `ADMIN_PASSWORD` 없이 기동한다
- **THEN** 서버는 기동에 실패한다
- **AND** 오류 메시지에 두 환경변수가 필요하다는 안내가 포함된다

#### Scenario: 관리자가 있으면 환경변수가 없어도 기동
- **GIVEN** DB에 관리자 계정이 이미 있다
- **WHEN** 서버가 `ADMIN_USERNAME`, `ADMIN_PASSWORD` 없이 기동한다
- **THEN** 서버는 정상적으로 기동한다

### Requirement: 관리자만 계정 관리 가능
계정 관리 API(`/api/v1/admin/*`)는 `admin` 역할의 로그인한 사용자만 호출할 수 있어야 한다(MUST). `user` 역할은 HTTP 403, 로그인하지 않은 요청은 HTTP 401로 거부해야 한다(MUST).

#### Scenario: 일반 사용자의 접근
- **GIVEN** 클라이언트가 `user` 역할로 로그인했다
- **WHEN** 클라이언트가 `GET /api/v1/admin/users`를 요청한다
- **THEN** 시스템은 HTTP 상태 코드 403을 반환한다

#### Scenario: 로그인하지 않은 접근
- **WHEN** 클라이언트가 쿠키 없이 `GET /api/v1/admin/users`를 요청한다
- **THEN** 시스템은 HTTP 상태 코드 401을 반환한다

### Requirement: 계정 목록 조회
관리자는 `GET /api/v1/admin/users`로 모든 계정의 `username`, `role`, 활성 여부, 비밀번호 변경 필요 여부를 조회할 수 있어야 한다(SHALL). 응답에는 비밀번호 해시를 포함해서는 안 된다(MUST NOT).

#### Scenario: 목록 조회
- **GIVEN** 관리자와 일반 사용자 계정이 있다
- **WHEN** 관리자가 계정 목록을 요청한다
- **THEN** 모든 계정이 `username`, `role`, 활성 여부와 함께 반환된다
- **AND** 응답 어디에도 비밀번호 해시가 없다

### Requirement: 계정 생성
관리자는 `POST /api/v1/admin/users`로 `username`, `password`, `role`을 보내 계정을 만들 수 있어야 한다(SHALL). 새 계정은 활성 상태이고 비밀번호 변경이 필요한 상태여야 한다(MUST). `username`은 중복될 수 없고(MUST), 대소문자를 구분하지 않고 같은 이름도 중복으로 본다(MUST). 시스템은 이 방법 외에 계정을 만드는 공개 경로를 제공해서는 안 된다(MUST NOT).

#### Scenario: 계정 생성 성공
- **GIVEN** 관리자가 로그인했다
- **WHEN** 관리자가 `username`, 정책을 만족하는 `password`, `role`을 보낸다
- **THEN** 시스템은 HTTP 상태 코드 201을 반환한다
- **AND** 새 계정은 `must_change_password`가 참이다
- **AND** 응답에 비밀번호는 포함되지 않는다

#### Scenario: 중복된 아이디
- **GIVEN** `alice` 계정이 있다
- **WHEN** 관리자가 `Alice`로 계정 생성을 요청한다
- **THEN** 시스템은 HTTP 상태 코드 409를 반환한다

#### Scenario: 잘못된 입력
- **WHEN** 관리자가 비밀번호가 짧거나 `role`이 `admin`, `user`가 아닌 값으로 계정 생성을 요청한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

#### Scenario: 공개 가입 경로 없음
- **WHEN** 로그인하지 않은 클라이언트가 계정 생성을 요청한다
- **THEN** 시스템은 HTTP 상태 코드 401을 반환한다
- **AND** 계정은 만들어지지 않는다

### Requirement: 계정 비활성화와 재활성화
관리자는 계정을 비활성화하거나 다시 활성화할 수 있어야 한다(SHALL). 비활성화된 계정은 로그인할 수 없어야 하고(MUST), 이미 발급된 세션도 즉시 무효가 되어야 한다(MUST). 시스템은 계정을 삭제하는 기능을 제공하지 않는다. 관리자가 자기 자신을 비활성화하는 것과, 마지막 활성 관리자를 비활성화하는 것은 거부해야 한다(MUST).

#### Scenario: 비활성화 즉시 세션 무효
- **GIVEN** `alice`가 로그인해 있다
- **WHEN** 관리자가 `alice`를 비활성화한다
- **THEN** `alice`의 기존 세션으로 인증된 API를 요청하면 HTTP 상태 코드 401을 반환한다
- **AND** `alice`는 올바른 비밀번호로도 로그인할 수 없다

#### Scenario: 재활성화
- **GIVEN** `alice`가 비활성화되어 있다
- **WHEN** 관리자가 `alice`를 다시 활성화한다
- **THEN** `alice`는 올바른 비밀번호로 로그인할 수 있다

#### Scenario: 자기 자신은 비활성화할 수 없음
- **WHEN** 관리자가 자신의 계정을 비활성화하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 409를 반환한다
- **AND** 계정은 활성 상태로 남는다

#### Scenario: 마지막 관리자 보호
- **GIVEN** 활성 관리자가 한 명뿐이다
- **WHEN** 그 관리자를 비활성화하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 409를 반환한다

### Requirement: 비밀번호 초기화
관리자는 계정의 비밀번호를 새 임시 비밀번호로 초기화할 수 있어야 한다(SHALL). 초기화하면 그 계정은 비밀번호 변경이 필요한 상태가 되어야 하고(MUST), 기존 세션은 모두 무효가 되어야 하며(MUST), 로그인 실패 잠금도 풀려야 한다(MUST).

#### Scenario: 초기화 후 로그인
- **GIVEN** `alice`가 비밀번호를 잊었다
- **WHEN** 관리자가 `alice`의 비밀번호를 임시 비밀번호로 초기화한다
- **THEN** `alice`는 임시 비밀번호로 로그인할 수 있다
- **AND** `alice`는 `must_change_password`가 참이다
- **AND** 이전 비밀번호로는 로그인할 수 없다

#### Scenario: 잠긴 계정 해제
- **GIVEN** `alice`가 로그인 실패로 잠겨 있다
- **WHEN** 관리자가 `alice`의 비밀번호를 초기화한다
- **THEN** `alice`는 임시 비밀번호로 즉시 로그인할 수 있다

### Requirement: 관리자 비밀값 비노출
시스템은 `ADMIN_PASSWORD`와 계정 생성, 초기화에 쓰인 임시 비밀번호를 로그, API 응답, 오류 메시지, OpenAPI 계약 어디에도 출력해서는 안 된다(MUST NOT). 설정 객체를 문자열로 출력해도 `ADMIN_PASSWORD` 값은 나타나지 않아야 한다(MUST).

#### Scenario: 설정 객체 출력
- **WHEN** 설정 객체를 문자열로 출력하거나 로그로 남긴다
- **THEN** `ADMIN_PASSWORD`의 값은 나타나지 않는다

#### Scenario: 기동 로그
- **WHEN** 서버가 환경변수로 관리자를 만들며 기동한다
- **THEN** 기동 로그에 관리자 아이디는 남을 수 있다
- **AND** 기동 로그에 비밀번호는 나타나지 않는다
