# Proposal

## Why

지금 LLM은 서버 환경변수 `LLM_*` 하나로 고정되어 있어, 서버를 쓰는 모든 사용자가 같은 provider와 같은 키를 공유한다. 로그인이 생겼으니(`auth-accounts`) 이제 사용자가 자기 provider를 고르고 필요하면 자기 API 키를 넣어, 자기 모델과 대화할 수 있어야 한다. 이 서비스는 **사내 서비스**이므로 사내에 둔 Ollama, LM Studio 같은 사설 서버와 OpenAI, OpenRouter 같은 외부 서비스를 함께 쓸 수 있어야 한다. 이 change는 그 백엔드(설정 저장, 모델 조회, 요청마다 LLM 선택)를 만들고, 화면은 후속 change(`login-and-settings-ui`)에서 다룬다.

## What Changes

- provider를 코드에 박지 않고 **목록(레지스트리)** 으로 선언한다. 네 가지를 지원한다.
  - `fake`: 외부 호출 없이 결정적인 답변을 만든다. 키도 주소도 필요 없다.
  - `openai`: OpenAI. 키가 필요하고 **주소는 고정**이라 사용자가 바꿀 수 없다.
  - `openrouter`: OpenRouter. 키가 필요하고 **주소는 고정**이다.
  - `custom`: **사설 호환 서버**(Ollama, LM Studio 등 OpenAI 호환 API). **주소가 필수**이고 키는 선택이다. 키가 없는 서버에는 서버가 자리표시 값을 대신 넣는다.
- 사용자별 LLM 설정을 저장한다: provider, 모델, API 키(선택), 주소(`custom`만).
- **API 키는 암호화해서 저장**하고, 응답에는 끝 4자리만 보이는 마스킹된 값만 돌려준다. 원문 키는 어떤 API로도 다시 꺼낼 수 없다.
- 설정 API를 추가한다: provider 목록 조회, 내 설정 조회, 내 설정 저장, 내 설정 삭제.
- 입력한 설정으로 그 provider에 **모델 목록을 조회**하는 API를 추가한다. 조회에 실패하면 provider별 **정적 목록으로 대체**하고 그 사실을 응답에 표시한다. `custom`은 설치된 모델이 서버마다 달라 정적 목록이 없다.
- 채팅 요청이 **요청한 사용자의 설정으로 LLM을 만들어** 답변한다. 사용자 설정이 없으면 서버의 `LLM_*`(기본 `fake`)를 기본값으로 쓴다.
- 사설 서버는 모델을 처음 올릴 때 응답이 느리므로 채팅 호출에 **타임아웃**(`LLM_REQUEST_TIMEOUT_SECONDS`, 기본 120초)을 둔다. 시간 초과는 기존 `llm_error`로 알리되 메시지로 구분한다.
- 채팅 중 키가 틀리거나 만료된 경우를 일반 `llm_error`와 구분해 사용자가 고칠 수 있는 오류(`llm_auth_error`)로 알린다. 키와 원본 예외는 노출하지 않는다.
- **사설 주소를 기본으로 허용**한다. 사내 서비스에서는 `10.x`, `192.168.x`, `localhost`가 정상 사용이기 때문이다. 대신 쓸 이유가 없는 위험한 주소(링크 로컬과 클라우드 메타데이터 `169.254.x.x`, 미지정, 멀티캐스트, 예약)와 `http`/`https` 이외의 스킴은 거부한다. 서버 소유자가 환경변수로 **허용 호스트 목록**을 지정해 더 좁힐 수 있고, 공인 주소만 허용하도록 강화할 수도 있다.
- 서버 기본 LLM(`LLM_PROVIDER`)도 같은 레지스트리를 쓰며 4개 provider를 모두 허용한다. `custom`이면 `LLM_BASE_URL`이 필수다. 서버 소유자가 정한 값이므로 주소 정책 검사는 받지 않는다.
- 새 환경변수 `SETTINGS_ENCRYPTION_KEY`를 도입한다. 사용자 키를 암호화하는 마스터 키다.
- **BREAKING**
  - `LLM_PROVIDER=openai`에서 `LLM_BASE_URL`로 다른 서버를 가리키던 사용은 더 이상 되지 않는다. 사설 서버나 호환 서버는 `LLM_PROVIDER=custom`을 쓴다.
  - 서버가 기동하려면 `SETTINGS_ENCRYPTION_KEY`가 필요하다.
  - `ChatService`가 기동 시점에 고정된 LLM을 받는 구조에서 요청마다 LLM을 받는 구조로 바뀐다. 내부 구조 변경이라 HTTP 계약은 그대로지만 `ChatService`를 직접 쓰는 코드와 테스트는 고쳐야 한다.
  - 채팅 SSE `error` 이벤트의 `code`에 `llm_auth_error`가 추가된다.

### 범위 밖 (Out of Scope)

- 설정, 로그인, 관리자 화면 (후속 change `login-and-settings-ui`). 이 change는 백엔드만 다룬다.
- OpenAI 호환이 아닌 provider(Anthropic, Google 등)의 전용 어댑터. 레지스트리에 항목을 추가하는 방식으로 후속에서 확장한다.
- 서버 소유자의 `LLM_API_KEY`를 사용자별 한도나 비용 제한으로 보호하는 기능.
- 마스터 키 교체(회전) 절차와 도구. 키를 잃으면 저장된 사용자 키를 복구할 수 없다는 점만 문서화한다.
- 대화 중 모델 변경 시 이력 이관 정책. 이력은 그대로 이어지고 모델만 바뀐다.
- 대화 이력의 영속화.
- 사용자 PC에서 돌아가는 Ollama나 LM Studio에 서버가 접속할 수 있도록 하는 네트워크와 방화벽 구성. 환경 조건이며 문서로만 안내한다.
- 서버 네트워크 수준의 접근 차단(방화벽, 프록시). 이 change의 주소 정책은 애플리케이션 계층의 보조 수단이다.

## Capabilities

### New Capabilities

- `user-llm-settings`: 사용자별 provider, 모델, API 키, 주소 설정의 저장과 조회, 키 암호화와 마스킹, provider 목록과 모델 목록 조회, 설정이 없을 때의 기본값, 사설 서버 주소 정책.

### Modified Capabilities

- `llm-config`: 환경변수 `LLM_*`가 "유일한 설정"에서 "사용자 설정이 없을 때의 서버 기본값"으로 역할이 바뀐다. "환경변수 기반 LLM 설정", "잘못된 설정은 기동 시점에 거부", "비밀값 비노출" 요구사항이 바뀌고 새 요구사항(마스터 키)이 추가된다.
- `rag-chat`: 채팅 답변이 요청한 사용자의 설정으로 생성되고, 키 오류와 시간 초과를 구분해 알린다. "답변은 검색된 문서를 근거로 생성"과 "스트림 중 오류 처리" 요구사항이 바뀐다.
- `api-contract`: 새 엔드포인트의 계약 기록과, 요청에서 API 키 필드가 계약에 값 없이 쓰기 전용으로만 나타나는 규칙을 추가한다.

## Impact

- **apiserver**: 신규 - `llm/`(레지스트리, provider 어댑터, 모델 조회, 주소 정책), 암호화 모듈, `user_llm_settings` 테이블(스키마 버전 2), 설정 저장소와 서비스, `/api/v1/llm/*` 라우터. 수정 - `rag/llm.py`(어댑터 분리), `rag/service.py`와 `rag/graph.py`(요청마다 LLM 주입), `api/v1/chat.py`(사용자 설정으로 LLM 선택), `main.py`, `core/config.py`, `auth/db.py`(마이그레이션).
- **의존성**: 키 암호화를 위한 `cryptography` 추가. 모델 조회와 호출은 이미 설치된 `openai` 클라이언트를 쓴다(OpenRouter와 사설 서버도 같은 클라이언트).
- **DB 마이그레이션**: 기존 `app.db`(스키마 버전 1)가 기동 시 자동으로 버전 2로 올라간다. 기존 데이터는 바뀌지 않는다.
- **계약**: `contracts/openapi.json`에 `llm` 엔드포인트가 추가된다.
- **테스트**: 기존 채팅 테스트는 `ChatService` 구성 변경에 맞춰 고친다. 암호화, 마스킹, 키 비노출, 모델 조회 실패 대체, 사용자별 LLM 선택, 주소 정책, 타임아웃 테스트가 새로 생긴다. 외부 네트워크 차단 규칙은 그대로이며 모델 조회와 호출은 가짜 클라이언트로 검증한다.
- **testui**: 코드 변경 없음. `/chat`은 `login-and-settings-ui` 전까지 계속 동작하지 않는다.
- **문서**: 루트 `README.md`에 LLM 설정 절(마스터 키 생성과 보관, provider별 설정 예, 사설 서버 주소 안내와 `localhost` 함정, 서버 기본 LLM과의 관계)을 추가하고 `apiserver/tests/README.md`를 갱신한다.
- **운영**: `SETTINGS_ENCRYPTION_KEY`가 새 필수 비밀이다. 이 값을 잃거나 바꾸면 저장된 사용자 키를 복호화할 수 없다.
- **선행 조건**: `auth-accounts`가 archive되어 있어야 한다(완료).
