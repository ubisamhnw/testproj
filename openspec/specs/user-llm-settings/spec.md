# user-llm-settings Specification

## Purpose

로그인한 사용자가 지원되는 LLM provider(외부 서비스와 사내 사설 서버) 중 하나를 고르고, 필요한 키와 모델과 주소를 설정해 그 설정으로 채팅하도록 하며, 키가 암호화되어 저장되고 어떤 경로로도 다시 노출되지 않도록 하는 사용자별 LLM 설정 동작을 정의한다.

## Requirements

### Requirement: 지원 provider 목록 조회
시스템은 `GET /api/v1/llm/providers`로 지원하는 provider의 `id`, 표시 이름, API 키 요구(`required`, `optional`, `none`), 주소 요구(`fixed`, `required`, `none`), 기본 주소 안내를 돌려줘야 한다(SHALL). 지원하는 provider는 `fake`, `openai`, `openrouter`, `custom`(사설 호환 서버)이다. 이 목록은 코드의 선언에서 만들어져야 하며(MUST), 새 provider는 목록에 항목을 추가하는 것으로 지원할 수 있어야 한다(SHALL).

#### Scenario: provider 목록
- **GIVEN** 클라이언트가 로그인했다
- **WHEN** 클라이언트가 `GET /api/v1/llm/providers`를 요청한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다
- **AND** 목록에 `fake`, `openai`, `openrouter`, `custom`이 있다

#### Scenario: provider별 요구가 구분됨
- **WHEN** 클라이언트가 provider 목록을 확인한다
- **THEN** `fake`는 키와 주소가 모두 필요 없다고 표시된다
- **AND** `openai`와 `openrouter`는 키가 필수이고 주소는 고정이라고 표시된다
- **AND** `custom`은 키가 선택이고 주소가 필수라고 표시된다

#### Scenario: custom의 기본 주소 안내
- **WHEN** 클라이언트가 provider 목록에서 `custom`을 확인한다
- **THEN** Ollama와 LM Studio를 쓰는 경우의 예시 주소가 안내로 포함된다

#### Scenario: 로그인하지 않은 요청
- **WHEN** 클라이언트가 세션 쿠키 없이 provider 목록을 요청한다
- **THEN** 시스템은 HTTP 상태 코드 401을 반환한다

### Requirement: 내 LLM 설정 저장
로그인한 사용자는 `PUT /api/v1/llm/settings`로 자기 설정(`provider`, `model`, `api_key`, `base_url`)을 저장할 수 있어야 한다(SHALL). 설정은 사용자마다 하나이며 다시 저장하면 덮어써야 한다(MUST). 입력은 provider의 요구를 따라야 한다: 지원하지 않는 `provider`, 키가 필수인 provider에서 비어 있는 키, `custom`에서 비어 있는 주소, 주소가 고정이거나 필요 없는 provider에 주어진 `base_url`, 비어 있는 모델 이름은 HTTP 422로 거부해야 한다(MUST). 한 사용자의 설정은 다른 사용자에게 보이거나 영향을 주어서는 안 된다(MUST NOT).

#### Scenario: 설정 저장
- **GIVEN** 클라이언트가 `alice`로 로그인했다
- **WHEN** `provider`가 `openai`, `model`이 `gpt-4o-mini`, 유효한 형식의 `api_key`로 저장을 요청한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다
- **AND** 이후 `GET /api/v1/llm/settings`는 같은 `provider`와 `model`을 돌려준다

#### Scenario: 다시 저장하면 덮어씀
- **GIVEN** `alice`가 설정을 저장했다
- **WHEN** `alice`가 다른 `model`로 다시 저장한다
- **THEN** 설정은 하나만 존재하고 새 값이 적용된다

#### Scenario: 지원하지 않는 provider
- **WHEN** 사용자가 `provider`를 `unknown`으로 저장하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다
- **AND** 오류 메시지에 지원하는 provider 목록이 포함된다

#### Scenario: 키가 필수인데 비어 있음
- **WHEN** 사용자가 `provider`를 `openai` 또는 `openrouter`로, `api_key`를 비워 저장하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

#### Scenario: fake는 키와 주소 없이 저장됨
- **WHEN** 사용자가 `provider`를 `fake`로, `api_key`와 `base_url` 없이 저장한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다

#### Scenario: custom은 키 없이 저장됨
- **WHEN** 사용자가 `provider`를 `custom`으로, `base_url`을 지정하고 `api_key` 없이 저장한다
- **THEN** 시스템은 HTTP 상태 코드 200을 반환한다
- **AND** 이후 조회는 키가 설정되지 않았다고 알려 준다

#### Scenario: custom은 주소가 필수
- **WHEN** 사용자가 `provider`를 `custom`으로, `base_url` 없이 저장하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

#### Scenario: 주소가 고정인 provider에 주소를 줄 수 없음
- **WHEN** 사용자가 `provider`를 `openai`로, `base_url`을 지정해 저장하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다
- **AND** 키는 지정한 주소로 전송되지 않는다

#### Scenario: 사용자별로 분리됨
- **GIVEN** `alice`가 `openai` 설정을 저장했다
- **WHEN** `bob`이 `GET /api/v1/llm/settings`를 요청한다
- **THEN** `bob`에게는 `alice`의 설정이 보이지 않는다

#### Scenario: 설정이 없는 사용자의 조회
- **GIVEN** `bob`이 설정을 저장한 적이 없다
- **WHEN** `bob`이 `GET /api/v1/llm/settings`를 요청한다
- **THEN** 시스템은 HTTP 상태 코드 200과 설정이 없다는 표시(`configured`가 거짓)를 반환한다

#### Scenario: provider를 바꾸면서 키를 생략할 수 없음
- **GIVEN** `alice`가 `openai` 키를 저장했다
- **WHEN** `alice`가 키가 필수인 다른 provider로 바꾸면서 `api_key`를 생략한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다
- **AND** 기존 키는 다른 provider로 전송되지 않는다

#### Scenario: 주소를 바꾸면서 키를 생략할 수 없음
- **GIVEN** `alice`가 `custom`의 `base_url`과 키를 저장했다
- **WHEN** `alice`가 `base_url`을 다른 주소로 바꾸면서 `api_key`를 생략한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다
- **AND** 기존 키는 새 주소로 전송되지 않는다

### Requirement: API 키는 암호화해 저장하고 다시 노출하지 않음
시스템은 사용자의 API 키를 DB에 평문으로 저장해서는 안 되며(MUST NOT), 서버 마스터 키로 암호화한 값만 저장해야 한다(MUST). 설정 조회 응답은 키 원문을 포함해서는 안 되고(MUST NOT), 키가 설정되어 있는지 여부와 끝 4자리만 보이는 마스킹된 값만 돌려줘야 한다(MUST). 키 원문을 돌려주는 API는 어디에도 없어야 한다(MUST). 설정을 저장할 때 `api_key`를 생략하면 같은 provider와 같은 주소의 기존 키를 유지해야 한다(SHALL). 키가 필요 없거나 선택인 provider로 바꾸는 경우 이전 provider의 키는 지워져야 한다(MUST).

#### Scenario: DB에는 암호문만 있음
- **GIVEN** 사용자가 API 키 `sk-user-secret-1234`로 설정을 저장했다
- **WHEN** 개발자가 DB에 저장된 값을 확인한다
- **THEN** `sk-user-secret-1234`는 어디에도 없다
- **AND** 같은 키를 저장한 두 사용자의 저장된 값은 서로 다르다

#### Scenario: 조회 응답은 마스킹된 값만 돌려줌
- **GIVEN** 사용자가 API 키 `sk-user-secret-1234`를 저장했다
- **WHEN** 사용자가 `GET /api/v1/llm/settings`를 요청한다
- **THEN** 응답에 `api_key_set`이 참으로 있다
- **AND** 응답에 끝 4자리(`1234`)만 보이는 마스킹된 값이 있다
- **AND** 응답 어디에도 `sk-user-secret-1234` 전체는 없다

#### Scenario: 키를 생략하고 저장하면 기존 키 유지
- **GIVEN** 사용자가 키를 저장했다
- **WHEN** 사용자가 같은 provider와 주소로 `api_key` 없이 `model`만 바꿔 저장한다
- **THEN** 이후 채팅은 기존 키로 동작한다
- **AND** 마스킹된 값은 그대로다

#### Scenario: 키가 필요 없는 provider로 바꾸면 이전 키가 지워짐
- **GIVEN** 사용자가 `openai` 키를 저장했다
- **WHEN** 사용자가 `fake`로 바꿔 저장한다
- **THEN** 이전 키의 암호문이 DB에 남아 있지 않다

#### Scenario: 마스터 키가 다르면 복호화할 수 없음
- **GIVEN** 한 마스터 키로 저장된 설정이 있다
- **WHEN** 서버가 다른 마스터 키로 기동하고 그 사용자가 채팅한다
- **THEN** 시스템은 키를 복호화하지 못했음을 알리는 오류로 끝난다
- **AND** 오류와 로그에 키 원문과 마스터 키가 포함되지 않는다

### Requirement: 내 설정 삭제
로그인한 사용자는 `DELETE /api/v1/llm/settings`로 자기 설정을 삭제할 수 있어야 한다(SHALL). 삭제하면 저장된 암호화된 키도 함께 사라져야 하고(MUST), 이후 채팅은 서버 기본 LLM으로 동작해야 한다(MUST).

#### Scenario: 삭제 후 기본값으로 돌아감
- **GIVEN** 사용자가 `openai` 설정을 저장했다
- **WHEN** 사용자가 설정을 삭제하고 채팅한다
- **THEN** 답변은 서버 기본 LLM으로 생성된다
- **AND** `GET /api/v1/llm/settings`는 설정이 없다고 알려 준다

#### Scenario: 키가 DB에서 사라짐
- **GIVEN** 사용자가 키를 저장했다
- **WHEN** 사용자가 설정을 삭제한다
- **THEN** 해당 사용자의 암호화된 키 값이 DB에 남아 있지 않다

### Requirement: 설정이 없으면 서버 기본 LLM 사용
사용자 설정이 없으면 채팅은 서버의 `LLM_*` 환경변수가 가리키는 LLM(기본 `fake`)으로 동작해야 한다(MUST). 사용자 설정이 있으면 그 설정이 서버 기본보다 우선해야 한다(MUST). 사용자의 설정은 같은 사용자의 이후 모든 채팅 요청에 적용되어야 한다(SHALL).

#### Scenario: 설정이 없는 사용자
- **GIVEN** `alice`가 설정을 저장한 적이 없다
- **WHEN** `alice`가 채팅한다
- **THEN** 답변은 서버 기본 LLM으로 생성된다

#### Scenario: 사용자 설정이 우선함
- **GIVEN** 서버 기본 LLM은 `fake`이고 `alice`가 다른 provider 설정을 저장했다
- **WHEN** `alice`가 채팅한다
- **THEN** 답변은 `alice`의 설정으로 만든 LLM으로 생성된다

#### Scenario: 다른 사용자의 설정이 영향을 주지 않음
- **GIVEN** `alice`는 사용자 설정이 있고 `bob`은 없다
- **WHEN** `bob`이 채팅한다
- **THEN** 답변은 서버 기본 LLM으로 생성된다

#### Scenario: 설정 변경이 다음 요청부터 적용됨
- **GIVEN** `alice`가 `model`을 바꿔 저장했다
- **WHEN** `alice`가 서버 재시작 없이 다음 질문을 보낸다
- **THEN** 새 `model`이 사용된다

### Requirement: 모델 목록 조회
로그인한 사용자는 `POST /api/v1/llm/models`로 `provider`, 선택적 `api_key`, 선택적 `base_url`을 보내 그 provider가 제공하는 모델 목록을 받을 수 있어야 한다(SHALL). `api_key`를 생략하면 같은 provider와 주소로 저장된 자기 키를 쓸 수 있어야 한다(SHALL). 응답은 모델 `id` 목록과 목록의 출처(`remote` 또는 `static`)를 포함해야 한다(MUST). 이 요청으로 보낸 키는 저장되어서는 안 된다(MUST NOT). `custom`처럼 정적 목록이 없는 provider는 원격 조회가 실패하면 빈 목록과 실패 사실을 돌려줘야 한다(MUST).

#### Scenario: 원격 조회 성공
- **GIVEN** 사용자가 유효한 키를 가지고 있다
- **WHEN** 사용자가 `openai`와 그 키로 모델 목록을 요청한다
- **THEN** provider가 알려 준 모델 `id` 목록이 반환된다
- **AND** 출처는 `remote`다

#### Scenario: 사설 서버의 설치된 모델 목록
- **GIVEN** 사내 Ollama 또는 LM Studio 서버가 모델 목록 API를 제공한다
- **WHEN** 사용자가 `custom`과 그 서버 주소로 모델 목록을 요청한다
- **THEN** 서버에 설치된 모델 `id` 목록이 반환된다
- **AND** 출처는 `remote`다
- **AND** 키가 없어도 조회된다

#### Scenario: 원격 조회 실패 시 정적 목록으로 대체
- **GIVEN** `openai`에 연결할 수 없거나 모델 목록 API가 실패한다
- **WHEN** 사용자가 모델 목록을 요청한다
- **THEN** 시스템은 해당 provider의 정적 모델 목록을 돌려준다
- **AND** 출처는 `static`이고 원격 조회에 실패했다는 사실이 응답에 표시된다
- **AND** HTTP 상태 코드는 200이다

#### Scenario: 정적 목록이 없는 provider의 조회 실패
- **GIVEN** 사설 서버에 연결할 수 없다
- **WHEN** 사용자가 `custom`과 그 주소로 모델 목록을 요청한다
- **THEN** 시스템은 빈 목록과 원격 조회에 실패했다는 사실을 돌려준다
- **AND** HTTP 상태 코드는 200이다

#### Scenario: 키가 틀린 경우를 구분해 알림
- **GIVEN** provider가 키를 거부한다
- **WHEN** 사용자가 모델 목록을 요청한다
- **THEN** 응답은 키가 유효하지 않다는 사실을 구분해 알린다
- **AND** 응답에 키 원문과 provider의 원본 오류 문자열이 포함되지 않는다

#### Scenario: fake의 모델 목록
- **WHEN** 사용자가 `fake`의 모델 목록을 요청한다
- **THEN** 외부 호출 없이 정적 목록이 반환된다

#### Scenario: 조회에 쓴 키는 저장되지 않음
- **GIVEN** 사용자가 저장된 설정이 없다
- **WHEN** 사용자가 키를 보내 모델 목록을 조회한다
- **THEN** `GET /api/v1/llm/settings`는 여전히 설정이 없다고 알려 준다

### Requirement: 사설 호환 서버 주소 정책
`custom` provider의 `base_url`은 `http` 또는 `https` 주소여야 한다(MUST). 사내 서비스에서 Ollama, LM Studio 같은 사설 서버를 쓸 수 있도록 사설 주소(`10.x`, `172.16.x`~`172.31.x`, `192.168.x`)와 루프백(`localhost`, `127.0.0.1`, `::1`)은 기본으로 허용해야 한다(MUST). 반면 클라우드 메타데이터 주소를 포함한 링크 로컬(`169.254.0.0/16`, `fe80::/10`), 미지정(`0.0.0.0`, `::`), 멀티캐스트, 예약 주소는 어떤 설정에서도 거부해야 한다(MUST). 호스트 이름은 해석된 모든 주소를 기준으로 판정하며 하나라도 거부 대상이면 거부해야 한다(MUST). 이 정책은 호출하는 시점마다 다시 적용되어야 한다(SHALL).

#### Scenario: 사설 주소는 기본으로 허용됨
- **WHEN** 사용자가 `custom`의 `base_url`을 `http://192.168.0.5:1234/v1`로 저장한다
- **THEN** 시스템은 설정을 저장한다

#### Scenario: Ollama의 기본 주소는 허용됨
- **WHEN** 사용자가 `custom`의 `base_url`을 `http://localhost:11434/v1`로 저장한다
- **THEN** 시스템은 설정을 저장한다

#### Scenario: 클라우드 메타데이터 주소는 거부됨
- **WHEN** 사용자가 `base_url`을 `http://169.254.169.254/latest/meta-data/`로 저장하거나 모델을 조회하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다
- **AND** 해당 주소로 요청을 보내지 않는다

#### Scenario: 미지정, 멀티캐스트, 예약 주소는 거부됨
- **WHEN** 사용자가 `base_url`을 `http://0.0.0.0:8080/v1` 또는 `http://224.0.0.1/` 또는 `http://[::]:8080/v1`로 지정한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

#### Scenario: http, https 이외의 주소
- **WHEN** 사용자가 `base_url`을 `file:///etc/passwd` 또는 `ftp://example.com`으로 지정한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

#### Scenario: 이름이 거부 대상 주소로 해석되는 호스트
- **GIVEN** 어떤 호스트 이름이 링크 로컬 주소로 해석된다
- **WHEN** 사용자가 그 호스트 이름을 `base_url`로 지정한다
- **THEN** 시스템은 해석된 주소를 기준으로 거부한다

#### Scenario: 여러 주소 중 하나라도 거부 대상이면 거부
- **GIVEN** 어떤 호스트 이름이 공인 주소와 링크 로컬 주소로 함께 해석된다
- **WHEN** 사용자가 그 호스트 이름을 `base_url`로 지정한다
- **THEN** 시스템은 거부한다

#### Scenario: 저장 후 주소가 바뀌어도 호출 시점에 다시 거부함
- **GIVEN** 저장 당시 허용되던 호스트 이름이 이후 링크 로컬 주소로 해석된다
- **WHEN** 사용자가 채팅하거나 모델을 조회한다
- **THEN** 시스템은 해당 주소로 요청을 보내지 않고 설정을 다시 확인하라는 안내로 끝난다

### Requirement: 허용 호스트 목록으로 주소 제한
서버 소유자는 환경변수로 `custom`의 `base_url`에 쓸 수 있는 호스트를 지정한 목록으로 제한할 수 있어야 한다(SHALL). 목록이 비어 있으면 위 주소 정책만 적용한다(기본). 목록이 있으면 호스트가 목록에 없는 `base_url`은 거부해야 한다(MUST). 이 제한을 바꾸는 것은 서버 설정으로만 가능해야 하고(MUST), 사용자 요청으로는 바꿀 수 없어야 한다(MUST). 서버 소유자는 사설 주소와 루프백을 모두 거부하고 공인 주소만 허용하도록 강화할 수도 있어야 한다(SHALL).

#### Scenario: 허용 목록에 없는 호스트는 거부됨
- **GIVEN** 서버 소유자가 허용 호스트를 `10.1.2.3`, `lmstudio.corp.local`로 지정했다
- **WHEN** 사용자가 `custom`의 `base_url`을 `http://10.9.9.9:11434/v1`로 저장하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

#### Scenario: 허용 목록에 있는 호스트는 허용됨
- **GIVEN** 서버 소유자가 허용 호스트를 `10.1.2.3`으로 지정했다
- **WHEN** 사용자가 `custom`의 `base_url`을 `http://10.1.2.3:11434/v1`로 저장한다
- **THEN** 시스템은 설정을 저장한다

#### Scenario: 허용 목록이 있어도 위험한 주소는 거부됨
- **GIVEN** 서버 소유자가 허용 호스트에 `169.254.169.254`를 넣었다
- **WHEN** 사용자가 그 주소를 `base_url`로 저장하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

#### Scenario: 공인 주소만 허용하도록 강화
- **GIVEN** 서버 소유자가 공인 주소만 허용하도록 설정했다
- **WHEN** 사용자가 `custom`의 `base_url`을 `http://192.168.0.5:1234/v1`로 저장하려고 한다
- **THEN** 시스템은 HTTP 상태 코드 422를 반환한다

#### Scenario: 목록이 비어 있으면 제한 없음
- **GIVEN** 서버 소유자가 허용 호스트를 지정하지 않았다
- **WHEN** 사용자가 위험하지 않은 사설 주소를 `base_url`로 저장한다
- **THEN** 시스템은 설정을 저장한다

### Requirement: 사설 서버 호출의 타임아웃과 키 없는 호출
시스템은 LLM 호출에 서버가 정한 시간 제한을 적용해야 하며(MUST), 시간이 초과되면 요청을 끝내고 오류 이벤트로 알려야 한다(MUST). 키가 없는 `custom` 설정으로 호출할 때는 서버가 호출 라이브러리의 요구를 맞추기 위한 자리표시 값을 대신 사용해야 하고(MUST), 이 값은 저장되거나 응답과 로그로 노출되어서는 안 된다(MUST NOT). 호출은 리다이렉트를 따라가서는 안 된다(MUST NOT).

#### Scenario: 키 없이 사설 서버와 채팅
- **GIVEN** 사용자가 키 없이 `custom` 설정을 저장했다
- **WHEN** 사용자가 채팅한다
- **THEN** 호출은 사설 서버로 전송되고 답변이 스트리밍된다
- **AND** 자리표시 값이 저장되거나 응답에 나타나지 않는다

#### Scenario: 시간 초과
- **GIVEN** 사설 서버가 서버가 정한 시간 안에 응답하지 않는다
- **WHEN** 사용자가 채팅한다
- **THEN** 스트림은 시간 초과를 알리는 `error` 이벤트로 끝난다
- **AND** 이후 요청은 정상적으로 처리된다

#### Scenario: 리다이렉트를 따라가지 않음
- **GIVEN** 사설 서버가 다른 주소로 리다이렉트 응답을 보낸다
- **WHEN** 사용자가 채팅하거나 모델을 조회한다
- **THEN** 시스템은 리다이렉트된 주소로 요청을 보내지 않는다

### Requirement: 키 비노출
시스템은 사용자의 API 키와 서버 마스터 키를 로그, API 응답, 오류 이벤트, 예외 메시지, OpenAPI 계약 어디에도 출력해서는 안 된다(MUST NOT). 요청 본문의 `api_key` 필드는 계약에 값이나 예시 없이 쓰기 전용으로만 기록되어야 한다(MUST).

#### Scenario: 채팅 오류에 키가 없음
- **GIVEN** 사용자의 키가 provider에서 거부된다
- **WHEN** 사용자가 채팅한다
- **THEN** 스트림의 `error` 이벤트와 서버 로그 어디에도 키 원문이 없다

#### Scenario: 설정 저장 요청의 로그
- **WHEN** 사용자가 키를 포함해 설정을 저장한다
- **THEN** 서버 로그에 키 원문이 나타나지 않는다

#### Scenario: 검증 오류 응답이 키를 되돌려주지 않음
- **WHEN** 사용자가 키를 포함한 설정 저장 요청이 입력 검증으로 거부된다
- **THEN** 오류 응답 본문에 키 원문이 포함되지 않는다

#### Scenario: 계약에 키 값이 없음
- **WHEN** 개발자가 `contracts/openapi.json`을 확인한다
- **THEN** `api_key` 필드는 쓰기 전용으로 선언되어 있고 기본값이나 예시가 없다
