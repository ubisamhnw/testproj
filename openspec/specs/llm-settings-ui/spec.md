# llm-settings-ui Specification

## Purpose

사용자가 `testui`에서 자기 LLM provider를 고르고 필요한 키와 주소와 모델을 단계에 따라 입력해 저장하며, 현재 설정을 안전하게 확인하고 삭제할 수 있도록 하는 프론트엔드 동작을 정의한다.

## Requirements

### Requirement: 설정 화면 접근과 현재 설정 표시
`testui`는 `/settings` 경로에 LLM 설정 화면을 제공해야 하며(SHALL) 로그인한 사용자의 내비게이션에서 이동할 수 있어야 한다(SHALL). 화면은 열릴 때 `GET /api/v1/llm/settings`로 현재 설정을 읽어 provider, 모델, 주소, 키 설정 여부를 보여야 한다(MUST). 키는 서버가 준 마스킹된 값(`api_key_masked`)만 보여야 한다(MUST). 저장된 설정이 없으면 서버 기본 LLM을 쓴다는 안내를 보여야 한다(SHALL).

#### Scenario: 저장된 설정이 있음
- **GIVEN** 사용자가 `openai`와 키를 저장했다
- **WHEN** 사용자가 `/settings`를 연다
- **THEN** provider, 모델, 마스킹된 키(`********1234` 형태)가 보인다
- **AND** 키 원문은 어디에도 보이지 않는다

#### Scenario: 저장된 설정이 없음
- **GIVEN** 사용자가 설정을 저장한 적이 없다
- **WHEN** 사용자가 `/settings`를 연다
- **THEN** 서버 기본 LLM을 쓰고 있다는 안내가 보인다

#### Scenario: 설정 조회 실패
- **GIVEN** 서버에 연결할 수 없다
- **WHEN** 사용자가 `/settings`를 연다
- **THEN** 불러오지 못했다는 안내와 다시 시도 동작이 보인다
- **AND** 화면은 오류로 중단되지 않는다

### Requirement: provider의 요구에 따른 입력칸
화면은 `GET /api/v1/llm/providers`가 돌려준 provider 목록으로 선택지를 만들어야 한다(MUST). 화면에 provider의 이름이나 요구를 코드로 고정해서는 안 되며(MUST NOT), 각 provider의 `api_key`와 `base_url` 요구에 따라 입력칸을 그려야 한다(MUST). 키 요구가 `none`이면 키 입력칸을 숨기고, `optional`이면 비워도 된다고 안내하며, `required`이면 필수로 표시해야 한다(SHALL). 주소 요구가 `required`이면 주소 입력칸과 서버가 준 안내(`base_url_hint`)를 보이고, `fixed`와 `none`이면 주소 입력칸을 숨겨야 한다(SHALL). 키 입력칸은 입력값을 가려야 한다(MUST).

#### Scenario: 키와 주소가 모두 필요한 provider가 아님
- **WHEN** 사용자가 `openai`를 고른다
- **THEN** 필수 키 입력칸이 보이고 주소 입력칸은 보이지 않는다

#### Scenario: 사설 호환 서버
- **WHEN** 사용자가 `custom`을 고른다
- **THEN** 주소 입력칸과 주소 안내 문구가 보인다
- **AND** 키 입력칸은 비워도 된다는 안내와 함께 보인다
- **AND** 안내에 서버의 `localhost`와 사용자 PC의 `localhost`가 다르다는 설명이 포함된다

#### Scenario: 키가 필요 없는 provider
- **WHEN** 사용자가 `fake`를 고른다
- **THEN** 키와 주소 입력칸이 모두 보이지 않는다

#### Scenario: 서버가 새 provider를 추가함
- **GIVEN** 서버의 provider 목록에 화면이 모르는 provider가 추가되었다
- **WHEN** 사용자가 설정 화면을 연다
- **THEN** 그 provider가 선택지에 나타나고 서버가 알려 준 요구에 맞는 입력칸이 그려진다

### Requirement: 모델 선택
사용자는 키와 주소를 입력한 뒤 "모델 불러오기"로 `POST /api/v1/llm/models`를 호출해 모델 목록을 받고 그중에서 고를 수 있어야 한다(SHALL). 기존 저장된 키를 쓰는 경우(키 입력칸을 비운 경우)에는 요청에서 키를 생략해야 한다(MUST). 응답의 출처가 정적 목록(`static`)이거나 원격 조회가 실패(`remote_error`)했으면 그 사실을 알려야 한다(SHALL). 키가 거부되었으면(`auth_failed`) 키를 확인하라는 안내를 보여야 한다(SHALL). 목록이 비어 있거나 조회가 불가능하면 모델 이름을 직접 입력할 수 있어야 하며(MUST), 목록이 있어도 목록에 없는 이름을 직접 입력할 수 있어야 한다(SHALL). 모델 목록이 많으면 입력으로 걸러 고를 수 있어야 한다(SHOULD).

#### Scenario: 원격 목록을 받음
- **GIVEN** 사용자가 `custom`과 사내 Ollama 주소를 입력했다
- **WHEN** 사용자가 모델 불러오기를 선택한다
- **THEN** 서버가 돌려준 설치된 모델들이 선택지로 보인다

#### Scenario: 사설 서버에 연결할 수 없음
- **GIVEN** `custom`의 서버가 꺼져 있어 서버가 빈 목록과 `remote_error`를 돌려준다
- **WHEN** 사용자가 모델 불러오기를 선택한다
- **THEN** 목록을 가져오지 못했다는 안내와 함께 모델 이름을 직접 입력하는 칸이 보인다

#### Scenario: 정적 목록으로 대체됨
- **GIVEN** 서버가 정적 목록과 `source`가 `static`인 응답을 돌려준다
- **WHEN** 사용자가 모델 불러오기를 선택한다
- **THEN** 목록이 보이고 실제 서버에서 가져온 목록이 아니라는 안내가 보인다

#### Scenario: 키가 거부됨
- **GIVEN** 서버가 `auth_failed`가 참인 응답을 돌려준다
- **WHEN** 사용자가 모델 불러오기를 선택한다
- **THEN** 키를 확인하라는 안내가 보인다

#### Scenario: 목록에 없는 모델을 직접 입력
- **GIVEN** 모델 목록이 보인다
- **WHEN** 사용자가 목록에 없는 모델 이름을 직접 입력한다
- **THEN** 그 이름으로 저장할 수 있다

#### Scenario: 저장된 키로 모델 조회
- **GIVEN** 사용자가 같은 provider로 키를 저장해 둔 상태에서 설정 화면을 열었다
- **WHEN** 키 입력칸을 비운 채 모델 불러오기를 선택한다
- **THEN** 요청에 `api_key`가 포함되지 않는다

### Requirement: 설정 저장
사용자는 "저장"으로 `PUT /api/v1/llm/settings`를 호출해 설정을 저장할 수 있어야 한다(SHALL). provider나 모델이 비어 있거나 provider의 요구가 충족되지 않으면(필수 키나 주소가 없음) 요청을 보내지 않고 무엇이 필요한지 안내해야 한다(MUST). 키 입력칸을 비우고 저장하면 요청에서 `api_key`를 생략해야 한다(MUST). 같은 provider와 주소의 기존 키를 유지하려는 경우에는 키 입력칸이 비어 있어도 저장할 수 있어야 한다(SHALL). provider나 주소를 바꾸면서 키를 비우면 서버가 `422`로 거부하므로, 화면은 키를 다시 입력하라는 안내를 보여야 한다(SHALL). 서버가 `422`로 거부하면 서버가 준 사유를 보여야 하고(SHALL), 저장에 성공하면 화면의 키 입력칸을 비우고 마스킹된 현재 설정을 갱신해야 한다(MUST).

#### Scenario: 저장 성공
- **WHEN** 사용자가 올바른 provider, 키, 모델로 저장한다
- **THEN** 저장되었다는 안내가 보인다
- **AND** 키 입력칸이 비워지고 마스킹된 키가 보인다

#### Scenario: 필수 키 누락
- **GIVEN** 사용자가 `openai`를 골랐고 저장된 키가 없다
- **WHEN** 키를 비우고 저장한다
- **THEN** 서버로 요청이 가지 않고 키가 필요하다는 안내가 보인다

#### Scenario: 기존 키 유지
- **GIVEN** 사용자가 `openai`와 키를 저장해 두었다
- **WHEN** 키 입력칸을 비운 채 모델만 바꿔 저장한다
- **THEN** 요청에 `api_key`가 포함되지 않고 저장이 성공한다

#### Scenario: provider를 바꾸면서 키를 비움
- **GIVEN** 사용자가 `openai`와 키를 저장해 두었다
- **WHEN** `openrouter`로 바꾸고 키를 비운 채 저장하려 한다
- **THEN** 키를 다시 입력하라는 안내가 보인다
- **AND** 기존 설정은 그대로 남아 있다

#### Scenario: 위험한 주소
- **WHEN** 사용자가 `custom`에 `http://169.254.169.254/`를 입력하고 저장한다
- **THEN** 서버가 거부한 사유가 보인다
- **AND** 입력한 주소 전체가 오류 안내에 되풀이되지 않는다

### Requirement: 설정 삭제
사용자는 "설정 삭제"로 `DELETE /api/v1/llm/settings`를 호출해 자기 설정을 지울 수 있어야 한다(SHALL). 삭제 전에 확인을 받아야 하고(MUST), 삭제하면 서버 기본 LLM을 쓰게 된다는 사실을 안내해야 한다(SHALL).

#### Scenario: 삭제 확인
- **WHEN** 사용자가 설정 삭제를 선택한다
- **THEN** 삭제할지 묻는 확인이 보이고 확인하기 전에는 요청이 가지 않는다

#### Scenario: 삭제 성공
- **WHEN** 사용자가 삭제를 확인한다
- **THEN** 설정 없음 상태가 보이고 서버 기본 LLM을 쓴다는 안내가 보인다

### Requirement: 설정 화면의 키 비노출
화면은 사용자가 입력한 키를 입력칸 밖에 노출해서는 안 된다(MUST NOT). 키는 컴포넌트 상태에서 저장이나 조회 요청이 끝나면 지워져야 한다(MUST). 키는 URL, 브라우저 저장소(`localStorage`, `sessionStorage`), 콘솔 로그, 오류 안내에 나타나서는 안 된다(MUST NOT). 서버가 돌려준 값은 HTML로 해석해 렌더링해서는 안 된다(MUST NOT). 키 입력칸은 브라우저 자동 완성이 키를 저장하지 않도록 해야 한다(SHOULD).

#### Scenario: 저장 후 키가 화면에 남지 않음
- **WHEN** 사용자가 키를 입력해 저장한다
- **THEN** 입력칸은 비워지고 화면 어디에도 키 원문이 없다

#### Scenario: 오류 안내에 키가 없음
- **WHEN** 저장이나 모델 조회가 실패한다
- **THEN** 안내 문구에 입력한 키가 포함되지 않는다

#### Scenario: 서버가 준 문자열에 마크업이 있음
- **GIVEN** 서버가 돌려준 모델 이름에 `<img src=x>` 같은 마크업이 들어 있다
- **WHEN** 화면이 그 모델 이름을 보여 준다
- **THEN** 마크업은 해석되지 않고 문자 그대로 표시된다
