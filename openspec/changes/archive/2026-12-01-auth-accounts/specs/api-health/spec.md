# Spec Delta

## MODIFIED Requirements

### Requirement: Health 엔드포인트는 인증과 외부 의존성이 없어야 한다
Health 엔드포인트는 세션 쿠키를 포함한 어떤 인증 정보 없이도 호출 가능해야 하며(MUST), 로그인 기능이 추가된 뒤에도 마찬가지여야 한다(MUST). 데이터베이스 등 외부 시스템 상태와 무관하게 서버 프로세스가 요청을 받을 수 있으면 200을 반환해야 한다(MUST).

#### Scenario: 인증 헤더 없이 호출
- **WHEN** 클라이언트가 인증 헤더 없이 `GET /api/v1/health`를 요청한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다

#### Scenario: 세션 쿠키 없이 호출
- **WHEN** 로그인하지 않은 클라이언트가 세션 쿠키 없이 `GET /api/v1/health`를 요청한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다

#### Scenario: 비밀번호 변경이 필요한 계정이어도 호출 가능
- **GIVEN** 클라이언트가 `must_change_password`가 참인 계정으로 로그인했다
- **WHEN** 클라이언트가 `GET /api/v1/health`를 요청한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다
