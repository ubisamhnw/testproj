# Design

## Context

동기와 범위는 `proposal.md`를, 요구사항은 `specs/user-llm-settings`와 수정되는 `specs/llm-config`, `specs/rag-chat`, `specs/api-contract`를 참고한다. 이 change는 `auth-accounts`가 archive된 뒤 시작한다(완료).

현재 상태 (코드에서 확인한 사실):

- `create_app`이 `build_llm(settings)`를 **한 번** 호출해 LLM을 만들고, `ChatService(retriever, llm)`가 이를 받아 `build_graph(retriever, llm)`으로 LangGraph 그래프를 만든다. 그래프의 `generate` 노드는 클로저로 `llm`을 잡고 있다. 즉 LLM이 앱 수명 동안 고정되어 있다.
- `ChatService.stream(question, conversation_id, user_id)`가 이미 `user_id`를 받는다(`auth-accounts`). 대화 이력은 LangGraph `InMemorySaver`가 `thread_id = "{user_id}:{conversation_id}"`로 보관한다.
- LLM 경계는 `LLM` 프로토콜(`astream(messages) -> AsyncIterator[str]`)이다. `FakeLLM`과 `OpenAILLM`(LangChain `ChatOpenAI` 래퍼)이 구현한다. LangChain 타입은 `OpenAILLM` 안에만 있다.
- `Settings`의 `llm_provider`는 `fake`, `openai`만 허용하고, `openai`는 `LLM_API_KEY`가 없으면 기동이 실패한다. 지금 `LLM_BASE_URL`은 `openai`에서 호환 서버를 가리키는 데 쓰일 수 있다.
- 이 서비스는 **사내 서비스**이고 Ollama와 LM Studio 같은 사설 호환 서버가 사용된다. 이들은 사설 주소(`10.x`, `192.168.x`, `localhost`)에 있고 **API 키가 없다.**
- DB는 `auth/db.py`의 `Database`(`sqlite3`, 스키마 버전 `PRAGMA user_version = 1`)이고 SQL은 `auth/repository.py`에만 있다. 테이블은 `users`, `sessions`다.
- `openai` 패키지(3.60.0)와 `httpx`가 이미 설치되어 있다. `openai.AsyncOpenAI(...).models.list()`로 모델 목록을 얻을 수 있다. **`cryptography`는 설치되어 있지 않다.**
- 테스트는 외부 네트워크를 차단한다(`conftest.py`의 `block_network`). 모델 조회와 채팅 LLM은 가짜로 대체해 검증한다.

## Goals / Non-Goals

**Goals:**

- 사용자별 provider, 모델, API 키, 주소 설정을 저장하고, 채팅이 요청한 사용자의 설정으로 LLM을 만들게 한다.
- 외부 서비스(OpenAI, OpenRouter)와 사내 사설 서버(Ollama, LM Studio)를 모두 쓸 수 있게 한다.
- 키를 암호화해 저장하고 어떤 경로로도 원문을 다시 내보내지 않는다.
- provider를 레지스트리로 선언해, 새 provider 추가가 "항목 하나 추가"에 가깝도록 한다.
- 서버 기본 LLM(`LLM_*`, 기본 `fake`)과 기존 테스트 흐름을 유지한다.

**Non-Goals:**

- 화면. 이 change는 백엔드만 다룬다.
- OpenAI 호환이 아닌 provider의 전용 어댑터.
- 마스터 키 회전 도구, 사용자별 사용량 제한.
- 대화 이력의 영속화와, 모델을 바꿨을 때의 이력 이관 정책(이력은 그대로, 모델만 바뀐다).

## Decisions

### 1. 요청마다 LLM을 만들기 위해 LLM을 "그래프 입력"으로 옮긴다

현재는 LLM이 그래프를 만들 때 클로저에 박힌다. 요청마다 LLM이 달라져야 하므로 두 가지를 비교했다.

| 안 | 방식 | 평가 |
|---|---|---|
| ① 그래프 입력(state/config)으로 LLM을 전달 | 그래프는 한 번만 만들고, `generate` 노드가 실행 시점의 LLM을 `config`에서 꺼낸다 | 그래프와 체크포인터(대화 이력)를 공유하므로 **모델을 바꿔도 이력이 이어진다.** 요청마다 그래프를 컴파일하는 비용이 없다 |
| ② 요청마다 `ChatService`/그래프를 새로 만듦 | 단순하지만 `InMemorySaver`를 서비스마다 새로 만들면 이력이 사라진다. 체크포인터를 공유해야 하고 컴파일 비용이 요청마다 든다 | 비채택 |

**①을 채택한다.**

- `build_graph(retriever, checkpointer)`에서 `llm` 인자를 없앤다. `generate` 노드는 `config["configurable"]["llm"]`에서 LLM을 읽는다.
- LLM 객체는 상태(`RagState`)에 넣지 않는다. 상태는 체크포인터에 직렬화되어 저장되므로, 키를 가진 객체가 체크포인트에 들어가면 안 된다. `config`의 `configurable`은 체크포인트에 저장되지 않는 실행 시점 값이다. (구현 시 `configurable`에 넣은 값이 체크포인트 메타데이터에 남지 않는지 테스트로 확인한다. 남는다면 `contextvars`나 호출 단위 레지스트리로 바꾼다. 이 판단은 3.x 구현 중 테스트 결과로 한다.)
- `ChatService.stream(question, conversation_id, user_id, llm)`이 호출마다 `llm`을 받는다. 서비스 생성자에서는 `llm`을 뺀다.
- 대안: 기본 LLM을 생성자에 두고 호출 시 덮어쓰기. 호출부가 항상 LLM을 정해 주는 편이 단순하고 실수가 적어 비채택했다.

### 2. provider 레지스트리: 선언과 팩토리를 한 곳에 둔다

```
apiserver/src/apiserver/llm/
+-- registry.py     ProviderSpec 선언 + 조회 (id -> spec)
+-- providers.py    FakeLLM, OpenAICompatibleLLM (기존 rag/llm.py에서 이동)
+-- models.py       모델 목록 조회 (원격 + 정적 대체)
+-- crypto.py       마스터 키 검증, 암호화/복호화, 마스킹
+-- url_policy.py   custom 의 base_url 검증 (위험 주소 차단, 허용 호스트)
+-- repository.py   user_llm_settings SQL (sqlite3는 여기에만)
+-- service.py      설정 저장/조회/삭제, 사용자별 LLM 만들기
```

네 가지 provider를 선언한다. **어댑터는 하나**(`OpenAICompatibleLLM`)이고, provider 사이의 차이는 선언의 값이다. OpenRouter와 Ollama, LM Studio 모두 OpenAI 호환 API를 쓰기 때문이다.

| id | 표시 이름 | 키 | 주소 | 고정 주소 | 정적 모델 |
|---|---|---|---|---|---|
| `fake` | Fake | `none` | `none` | - | `fake` |
| `openai` | OpenAI | `required` | `fixed` | `https://api.openai.com/v1` | 흔한 챗 모델 몇 개 |
| `openrouter` | OpenRouter | `required` | `fixed` | `https://openrouter.ai/api/v1` | 몇 개 |
| `custom` | 사설 호환 서버 | `optional` | `required` | 없음 | 없음 |

```python
class KeyRequirement(StrEnum):   NONE = "none"; OPTIONAL = "optional"; REQUIRED = "required"
class UrlRequirement(StrEnum):   NONE = "none"; FIXED = "fixed"; REQUIRED = "required"

@dataclass(frozen=True)
class ProviderSpec:
    id: str
    display_name: str
    key: KeyRequirement
    url: UrlRequirement
    fixed_base_url: str | None
    url_hint: str | None                     # custom 의 예시 주소 안내
    static_models: tuple[str, ...]
    build: Callable[[ResolvedLLMConfig], LLM]
    supports_remote_models: bool
```

- **`openai`의 주소를 고정한다.** 이전 안은 `openai`가 호환 서버 주소를 받을 수 있었지만, 사설 서버는 `custom`이 맡으므로 역할이 겹친다. 겹치면 "openai인데 Ollama 주소를 넣는" 혼란이 생기고, 사용자가 키를 엉뚱한 서버로 보내는 길이 열린다. 공인 서비스는 주소를 고정하고, 주소를 자유롭게 정하는 것은 `custom` 한 곳에만 둔다.
- **주소 정책(결정 6)이 `custom`에만 걸린다.** 고정 주소 provider는 사용자가 주소를 넣지 못하므로 SSRF 표면이 아예 없다.
- 선언 목록이 **유일한 provider 목록**이다. `GET /llm/providers`, 입력 검증, 서버 기본 `LLM_PROVIDER`의 허용값이 모두 여기서 나온다. 현재 `config.py`의 `SUPPORTED_PROVIDERS`도 레지스트리에서 가져와 중복을 없앤다.
- 새 provider 추가(예: Groq, Together 같은 호환 서비스)는 `ProviderSpec` 하나를 더하는 일이다. 호환이 아닌 provider(Anthropic 등)는 어댑터까지 새로 만들어야 하며 범위 밖이다.
- 기존 `rag/llm.py`의 `FakeLLM`, `OpenAILLM`, `LLM` 프로토콜은 `llm/providers.py`로 옮기고(`OpenAILLM`은 `OpenAICompatibleLLM`으로 이름을 바꾸되 호환용 별칭을 둔다), `rag/llm.py`는 기존 import가 깨지지 않도록 같은 이름을 다시 내보내는 얇은 모듈로 남긴다.

### 3. 사용자 설정 저장: 새 테이블, 스키마 버전 2

```
user_llm_settings
  user_id        INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE
  provider       TEXT    NOT NULL
  model          TEXT    NOT NULL
  api_key_enc    BLOB                 (암호문. 키가 없으면 NULL: fake, 키 없는 custom)
  api_key_last4  TEXT                 (마스킹 표시용 끝 4자리. 키가 없으면 NULL)
  base_url       TEXT                 (custom 만. 고정 주소 provider 는 NULL)
  updated_at     INTEGER NOT NULL
```

- 사용자마다 한 행(`user_id`가 기본키)이고 사용자가 지워지면 함께 지워진다(외래 키 `ON DELETE CASCADE`).
- 끝 4자리를 **별도 컬럼에 저장**한다. 마스킹된 값을 보여 주려고 매번 복호화하면 조회 API가 키 원문을 메모리에 올리게 되고, 마스터 키가 바뀌었을 때 조회마저 실패한다. 끝 4자리는 키 전체를 복구하는 데 쓸 수 없다(4자리 미만의 키는 가려서 저장한다).
- 마이그레이션: `Database._migrate`가 `user_version`을 보고 1이면 `user_llm_settings`를 만들고 2로 올린다. 새 DB는 처음부터 2로 만든다. 기존 `users`, `sessions` 데이터는 건드리지 않는다. 마이그레이션은 한 트랜잭션에서 수행한다.
- SQL은 `llm/repository.py`에만 둔다(기존 원칙).

### 4. 키 암호화: Fernet(`cryptography`), 마스터 키는 환경변수

- `cryptography`의 `Fernet`(AES-128-CBC + HMAC-SHA256, 인증된 암호화)을 쓴다. 사용자 키 하나하나를 암호화하며, 같은 평문도 매번 다른 암호문이 나온다(스펙의 "같은 키를 저장한 두 사용자의 저장된 값은 서로 다르다").
- 마스터 키는 `SETTINGS_ENCRYPTION_KEY`(Fernet 키 형식, URL-safe base64 32바이트)다. `SecretStr`로 받는다. 키 생성 명령을 README와 기동 오류 메시지에 안내한다: `uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
- **기동 시점 검증:** `create_app`에서 마스터 키가 비었거나 Fernet 형식이 아니면 `ValueError`로 기동을 거부한다. 오류 메시지에는 변수 이름과 생성 방법만 쓰고 값은 쓰지 않는다. 계약 생성(`build_contract_app`)과 테스트는 테스트용 고정 키를 `Settings`에 직접 넘긴다.
- 복호화에 실패(`InvalidToken`)하면 `KeyDecryptionError`를 내고, 채팅에서는 "설정을 다시 저장하라"는 안내로 바꾼다.
- **마스터 키를 잃으면 저장된 모든 사용자 키를 복구할 수 없다.** 운영 문서에 적고, 이 경우 사용자가 키를 다시 입력하게 된다(설정 삭제 후 재저장).
- 대안: DB 전체 암호화(SQLCipher). 의존성과 배포 부담이 커서 비채택. 대안: 환경변수 키로 단순 XOR/자체 구현. 직접 만든 암호는 위험해서 비채택.
- 대안: 사용자 비밀번호에서 키를 유도해 암호화. 서버가 대화 중에 사용자 키를 써야 하는데 비밀번호는 로그인 때만 있어 맞지 않아 비채택.

### 5. 키 비노출: 객체 수명을 짧게, 문자열화를 막는다

- 복호화된 키는 `SecretStr`로 감싸고, 채팅 요청 하나 동안만 존재하는 `ResolvedLLMConfig`에 둔다. `__repr__`와 로그에 키가 나오지 않게 `SecretStr`를 쓰고 키를 포함하는 로그 문장을 만들지 않는다.
- LLM 호출 예외는 기존 `ChatService`처럼 **고정된 문구**로만 클라이언트에 전달하고, 원본 예외 문자열은 로그에도 키가 섞이지 않게 처리한다. OpenAI SDK의 인증 오류 메시지에는 키의 일부(`sk-...abcd`)가 들어갈 수 있다. 그래서 로그에 예외를 남길 때 메시지 대신 **예외 클래스 이름과 상태 코드만** 기록한다. 이 점을 `llm_error`와 `llm_auth_error` 두 경로 모두의 테스트로 고정한다(예외 메시지에 가짜 키를 넣어 로그에 나타나지 않는지 확인).
- 설정 저장 요청의 로그: 요청 본문을 로깅하지 않는다. FastAPI/uvicorn의 접근 로그는 본문을 남기지 않는다. 유효성 오류(422)의 `detail`에 입력값이 되풀이되지 않도록(`input` 필드에 키가 담김) `api_key`에 대한 검증 오류 응답은 값을 제거한다 — pydantic의 오류 응답은 기본으로 `input`을 포함하므로, 설정 저장과 모델 조회 요청에서는 422 응답 본문에서 `input`을 제거하는 예외 핸들러를 둔다.
- 계약에서는 `api_key`를 `SecretStr`(`writeOnly`, `format: password`)로 선언한다.

### 6. `base_url` 정책: 사설 주소는 허용하고, 위험한 주소만 막는다 (`custom` 한정)

사내 서비스이므로 Ollama(`http://10.1.2.3:11434/v1`), LM Studio(`http://192.168.0.5:1234/v1`), 서버와 같은 머신의 `http://localhost:11434/v1` 모두 **정상 사용**이다. 이전 초안은 "공인 주소만 허용하고 사설 주소는 서버 설정으로 해제"였으나, 사내에서는 그 기본값이 정상 사용을 막고, 해제하는 순간 보호 장치가 통째로 사라진다. 그래서 방향을 뒤집어 **사설은 허용하고 쓸 이유가 없는 위험한 주소만 거부**한다.

**적용 대상:** `custom`의 `base_url`만이다. `openai`와 `openrouter`는 주소가 고정이라 사용자 입력이 없다.

| 주소 종류 | 판정 | 이유 |
|---|---|---|
| 사설 `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `fc00::/7` | **허용** | 사내 LLM 서버 |
| 루프백 `127.0.0.0/8`, `::1`, `localhost` | **허용** | 서버와 같은 머신의 Ollama |
| 링크 로컬 `169.254.0.0/16`, `fe80::/10` | **항상 거부** | 클라우드 메타데이터(`169.254.169.254`)로 자격 증명이 탈취되는 경로. 사내라도 LLM 서버가 있을 이유가 없다 |
| 미지정 `0.0.0.0`, `::` | **항상 거부** | 정상 주소가 아니고 "자기 자신" 우회에 쓰인다 |
| 멀티캐스트, 예약, 브로드캐스트 | **항상 거부** | 정상 서버 주소가 아니다 |
| `http`, `https` 이외의 스킴 | **항상 거부** | `file://` 등 |

- 호스트가 이름이면 `socket.getaddrinfo`로 해석한 **모든 주소**를 위 표로 판정하고 **하나라도 "거부"면 거부**한다. IP 리터럴은 그대로 판정한다. IPv4-mapped IPv6(`::ffff:169.254.169.254`)는 IPv4로 풀어 판정한다.
- **"항상 거부"는 어떤 설정으로도 풀 수 없다.** 허용 호스트 목록에 `169.254.169.254`를 넣어도 거부한다.
- 판정은 저장 시점과 **LLM, 모델 조회를 호출하는 시점마다** 다시 한다. 저장 뒤 DNS가 바뀌는 경우를 줄이려는 것이다. 호출 시점의 거부는 스트림 시작 전에 `409`로 알린다(결정 8).
- 호출은 리다이렉트를 따르지 않는다(`follow_redirects=False`). 허용된 주소가 위험한 주소로 리다이렉트하는 우회를 막는다.

**서버 소유자의 추가 제한 (선택, 모두 환경변수):**

| 변수 | 기본값 | 효과 |
|---|---|---|
| `LLM_ALLOWED_BASE_URL_HOSTS` | 비어 있음 | 쉼표 구분 호스트 목록. 비어 있으면 위 표만 적용. 있으면 **목록에 있는 호스트만** 허용 |
| `LLM_RESTRICT_BASE_URL_TO_PUBLIC` | false | 켜면 사설과 루프백도 거부하고 공인 주소만 허용. 사내가 아닌 곳에 배포할 때의 안전망 |

- 호스트 목록 비교는 대소문자를 구분하지 않고 포트는 보지 않는다. 사용자가 입력한 호스트 이름 그대로 비교하며, 이름이 허용 목록에 있어도 해석된 주소가 "항상 거부"면 거부한다.
- 사내 서비스이지만 **직원이 서버를 발판으로 사내망을 훑을 수 있다**는 점이 남는 위험이다. 사설 주소를 허용하는 이상 사용자가 사내 아무 HTTP 서비스(예: 내부 관리 페이지)로 요청을 보내게 만들 수 있다. 응답 본문은 모델 목록 파서나 채팅 스트림을 거치므로 임의 내용을 읽어 가기는 어렵지만 **포트 스캔과 존재 확인**은 가능하다. 보안 요구가 있으면 허용 호스트 목록으로 좁히고, 서버 네트워크 수준에서도 차단한다. 이 한계를 README에 적는다.
- 대안: 사설 주소를 기본 거부하고 설정으로 해제. 사내 서비스에서는 정상 사용을 막아 비채택. 대안: 검사 없음. 클라우드 메타데이터 탈취가 가능해 비채택. 대안: 허용 목록만 허용(필수). 가장 안전하지만 호스트가 바뀔 때마다 서버 설정 변경이 필요해 기본으로는 비채택, 선택 기능으로 제공.

### 7. 모델 목록 조회: 원격 먼저, 실패하면 정적 목록

```
POST /llm/models {provider, api_key?, base_url?}
   |
   v
 키 결정: 요청의 api_key  ->  없으면 저장된 내 키 (복호화)
   |
   v
 supports_remote_models 인가? --아니오(fake)--> 정적 목록 (source=static)
   | 예
   v
 (custom 이면) base_url 정책 검사
   |
   v
 openai.AsyncOpenAI(..., timeout 짧게, max_retries=0, follow_redirects=False).models.list()
   |-- 성공 --> source=remote
   |-- 인증 실패(401/403) --> 200, auth_failed=true, 정적 목록  (키 오류를 구분해 알림)
   |-- 그 외 실패(연결, 타임아웃, 404 등) --> 200, remote_error=true, 정적 목록(없으면 빈 목록)
```

- 응답: `{"models": [{"id": "..."}], "source": "remote|static", "remote_error": bool, "auth_failed": bool}`. 원본 오류 문자열은 담지 않는다.
- 타임아웃은 짧게(`LLM_MODELS_TIMEOUT_SECONDS`, 기본 10초), 재시도 없음. 외부 서비스가 느려도 요청 스레드를 오래 잡지 않는다. 사설 서버가 꺼져 있을 때 연결 실패는 빠르게 돌아온다.
- 이 요청의 키는 저장하지 않는다. 키를 보낸 요청은 로그에 본문이 남지 않는다.
- OpenAI의 `models.list()`는 챗이 아닌 모델(임베딩, 이미지 등)도 포함한다. 이번에는 걸러내지 않고 응답 그대로 정렬해 돌려준다. 사용자가 고르는 일은 화면의 몫이고, 필터링 규칙은 provider마다 달라 이번 범위 밖이다.
- 정적 목록은 `ProviderSpec.static_models`에 둔다. `openai`와 `openrouter`는 흔한 챗 모델 몇 개, `fake`는 `["fake"]`다. 구체적인 값은 코드 선언이며 스펙은 "정적 목록이 있다"만 요구한다.
- **`custom`은 정적 목록이 없다.** Ollama와 LM Studio는 사용자가 설치한 모델이 서버마다 달라서 미리 정한 목록이 의미 없다. 대신 둘 다 `/v1/models`를 지원하므로 원격 조회가 성공하면 **설치된 실제 모델**이 나온다. 조회가 실패하면 빈 목록과 `remote_error=true`만 돌려주고, 사용자는 모델 이름을 직접 입력해야 한다(`PUT /llm/settings`는 모델 이름을 목록으로 제한하지 않는다).
- `fake`는 외부 호출이 없으므로 항상 `static`이다.
- `api_key`를 생략하면 **같은 provider와 같은 주소로 저장된** 내 키를 쓴다. provider나 주소가 다르면 저장된 키를 쓰지 않는다(키가 엉뚱한 서버로 가는 것을 막는다).

### 8. 채팅 흐름: 사용자 설정 -> LLM 만들기 -> 스트림

```
POST /chat/stream
  |
  v
 require_password_changed -> user
  |
  v
 conversation 소유권 검사 (기존)
  |
  v
 LLMResolver.resolve(user_id):
    설정 있음  --> 복호화 --> (custom 이면) base_url 정책 재검사 --> ProviderSpec.build(config)
    설정 없음  --> 서버 기본 LLM (앱 기동 시 만든 것, 재사용)
  |
  v
 service.stream(question, conversation_id, user_id, llm)
```

- 서버 기본 LLM은 기동 시 한 번 만들어 `app.state.default_llm`에 둔다(기존 `build_llm(settings)` 재사용). 사용자 설정이 없으면 이것을 쓴다. 서버 소유자가 정한 값이므로 **주소 정책을 적용하지 않는다.**
- 사용자 LLM은 **요청마다 만든다.** `OpenAICompatibleLLM` 생성(`ChatOpenAI`)은 가볍고, 캐시하면 키가 메모리에 오래 남고 설정 변경 반영이 복잡해진다. 설정을 저장하면 다음 요청부터 바로 적용된다(재시작 불필요).
- **해석 실패는 스트림을 시작하기 전에 처리한다.** 복호화 실패와 `base_url` 재검사 실패는 `409`와 고정 코드(`llm_settings_unusable`)의 JSON 오류로 돌려주고 설정을 다시 저장하거나 확인하라고 안내한다. 응답에는 저장된 주소 전체를 되풀이하지 않는다. 스트림 중에 발생하는 provider 호출 오류만 `error` 이벤트로 보낸다.
- **키 없는 `custom`:** 호출 라이브러리는 키가 비면 오류를 내므로, 키가 없으면 서버가 자리표시 값(`"not-needed"`)을 대신 넣는다. 이 값은 실제 키가 아니고 저장도 응답도 하지 않는다. 사설 서버는 이 값을 무시한다.
- **타임아웃:** `LLM_REQUEST_TIMEOUT_SECONDS`(기본 120초)를 어댑터의 클라이언트에 적용한다. Ollama는 모델을 처음 메모리에 올릴 때 응답이 수십 초 늦을 수 있어 모델 조회(10초)보다 훨씬 길게 둔다. 시간이 초과되면 어댑터가 `LLMTimeoutError`를 던지고 `ChatService`가 `code=llm_error`에 시간 초과를 알리는 메시지로 내보낸다. 새 이벤트 코드를 만들지 않는 이유: 사용자가 할 수 있는 조치(나중에 다시 시도, 설정 확인)가 `llm_error`와 같아 `testui`가 처리할 경우의 수를 늘리지 않기 위함이다.
- **연결 실패 구분:** 사설 서버가 꺼져 있을 때는 시간 초과가 아니라 연결 거부다. 어댑터가 `LLMConnectionError`로 바꾸고 `ChatService`가 `llm_error`에 "서버에 연결할 수 없으니 설정을 확인하라"는 메시지를 쓴다. 두 메시지 모두 서버 주소와 원본 예외 문자열을 담지 않는다.
- 키 거부(`llm_auth_error`) 판정: `openai` SDK의 `AuthenticationError`(401), `PermissionDeniedError`(403)를 `LLMAuthError`로 바꿔 던지고, `ChatService`가 이를 `llm_auth_error`로 분류한다. 그 외 예외는 기존대로 `llm_error`다. 이 분류는 어댑터 안에서 하고, `ChatService`는 provider SDK 예외 타입을 모른다. 키 없이 쓰는 `custom`이 401을 돌려주는 경우(서버가 인증을 요구하도록 설정됨)도 같은 `llm_auth_error`로 알린다.
- `ErrorEvent.code`의 `Literal`에 `llm_auth_error`를 추가한다. 계약이 이벤트 스키마를 문서화하지는 않지만(`text/event-stream`은 문자열 스키마), `testui` 쪽 파서와 후속 UI가 코드를 알아야 하므로 README의 이벤트 설명에 적는다.

### 9. API 설계

| 메서드와 경로 | operationId | 설명 |
|---|---|---|
| `GET /llm/providers` | `list_llm_providers` | provider 목록과 각 요구(키, 주소) |
| `GET /llm/settings` | `get_llm_settings` | 내 설정(마스킹). 없으면 `configured: false` |
| `PUT /llm/settings` | `save_llm_settings` | 내 설정 저장(덮어쓰기). `api_key` 생략 시 같은 provider와 주소의 기존 키 유지 |
| `DELETE /llm/settings` | `delete_llm_settings` | 내 설정 삭제 |
| `POST /llm/models` | `list_llm_models` | 모델 목록 조회 |

- 모두 `require_password_changed`와 `Origin` 검사(상태 변경)를 거치고, 계약에 쿠키 인증과 `401`을 기록한다.
- `GET /llm/providers` 응답 항목: `{"id", "display_name", "api_key": "required|optional|none", "base_url": "fixed|required|none", "base_url_hint": str | null}`. 고정 주소 자체는 노출해도 되지만 화면이 필요로 하지 않으므로 담지 않는다.
- `GET /llm/settings` 응답: `{"configured": bool, "provider", "model", "base_url", "api_key_set": bool, "api_key_masked": "********1234" | null, "updated_at"}`. 마스킹은 ASCII `*` 8개와 끝 4자리다(표시 폭 문제를 피하기 위해 ASCII만 쓴다).
- **`PUT` 검증은 provider의 선언을 따른다.**
  - `api_key`가 `required`면 비어 있으면 422(단 아래 "유지" 규칙에 해당하면 예외).
  - `base_url`이 `required`(`custom`)면 비어 있으면 422. `fixed` 또는 `none`인 provider에 `base_url`이 오면 422. 고정 주소를 바꾸는 우회로를 막는다.
  - 모델 이름이 비어 있으면 422. 모델 이름은 목록으로 제한하지 않는다.
- **키 유지 규칙(키를 엉뚱한 서버로 보내지 않기 위함):** `api_key`를 생략하면 저장된 키를 **같은 provider와 같은 `base_url`일 때만** 유지한다. `provider`나 `base_url`이 바뀌었는데 키를 생략하면 새 대상이 키를 요구하든 아니든 **기존 키를 버리지 않고 422**로 거부해 키를 다시 입력하게 한다. 단 키가 필요 없는 provider(`fake`)로 바꾸는 경우는 이전 키를 지우고 저장한다. `custom`에서 키 없이 쓰는 것은 키를 일부러 비운 것으로 보고 저장된 키가 없어야 한다.
- 설정 저장 시 연결 검증(실제로 키가 유효한지 호출)은 하지 않는다. 키 검증은 `POST /llm/models`가 담당한다. 저장은 형식과 주소 정책만 검사한다.

### 10. 환경변수

| 변수 | 기본값 | 설명 |
|---|---|---|
| `SETTINGS_ENCRYPTION_KEY` | 없음(필수) | Fernet 마스터 키. 없거나 형식이 틀리면 기동 거부 |
| `LLM_REQUEST_TIMEOUT_SECONDS` | 120 | 채팅 LLM 호출 타임아웃. 사설 서버의 모델 로딩 지연을 고려해 길게 둠 |
| `LLM_MODELS_TIMEOUT_SECONDS` | 10 | 모델 목록 원격 조회 타임아웃 |
| `LLM_ALLOWED_BASE_URL_HOSTS` | 비어 있음 | `custom` 주소로 쓸 수 있는 호스트 목록(쉼표 구분). 비어 있으면 제한 없음(위험 주소는 항상 거부) |
| `LLM_RESTRICT_BASE_URL_TO_PUBLIC` | false | 켜면 사설과 루프백도 거부하고 공인 주소만 허용 |

- 두 타임아웃은 양수여야 하며 아니면 기동을 거부한다.
- `LLM_ALLOWED_BASE_URL_HOSTS`는 쉼표로 나눠 앞뒤 공백을 지우고 빈 항목은 버린다. 소문자로 비교한다.
- `SETTINGS_ENCRYPTION_KEY`는 `SecretStr`다. `.env.example`에 항목만 넣고 값은 비운다.
- 필수로 만드는 이유: 키 저장 기능이 이 값 없이는 안전하지 않다. 선택으로 두고 기능만 끄는 방식도 가능하지만, "있는 것처럼 보이는데 저장이 실패하는" 상태가 생겨 사용자에게 혼란스럽다. 기동 시점에 분명히 알리는 편을 택했다(`llm-config`의 "잘못된 설정은 기동 시점에 거부" 원칙과 일치).
- 서버 기본 LLM의 기동 검증은 레지스트리의 선언으로 일반화한다: 키가 `required`인 provider에 `LLM_API_KEY`가 없으면 거부, `custom`에 `LLM_BASE_URL`이 없으면 거부, 주소가 `fixed`인 provider(`openai`, `openrouter`)에 `LLM_BASE_URL`이 있으면 `custom`을 쓰라는 안내와 함께 거부.
- **BREAKING:** (1) 기존 개발 환경은 `.env`에 `SETTINGS_ENCRYPTION_KEY`를 추가해야 서버가 뜬다. (2) `LLM_PROVIDER=openai`와 `LLM_BASE_URL`로 호환 서버를 가리키던 구성은 기동이 거부되므로 `LLM_PROVIDER=custom`으로 바꿔야 한다. README와 기동 오류 메시지에 방법을 적는다.

## Risks / Trade-offs

- **[마스터 키 분실 = 모든 사용자 키 복구 불가]** → 문서화한다. 사용자는 키를 다시 입력하면 된다(채팅은 "설정을 다시 저장하라"는 명확한 안내를 받는다). 키 회전 도구는 범위 밖. 키 없이 쓰는 `custom` 설정은 암호문이 없어 영향이 없다.
- **[SDK 예외 메시지에 키의 일부가 섞임]** → 예외 메시지를 기록하지 않고 클래스 이름과 상태 코드만 기록한다. 가짜 키를 넣은 예외로 테스트한다.
- **[422 응답이 `input`으로 키를 되돌려줌]** → 해당 라우트의 검증 오류 응답에서 `input`을 제거한다. 테스트로 확인한다.
- **[사설 주소 허용으로 직원이 서버를 발판 삼아 사내망을 탐색]** → 사설과 루프백을 허용하는 이상 남는 위험이다. 클라우드 메타데이터 등 위험 주소는 항상 거부하고, 리다이렉트를 따르지 않으며, 모델 목록과 채팅 스트림 파서를 거치므로 임의 응답 내용을 읽어 가기 어렵다. 포트 스캔과 존재 확인은 가능하다. 완화: `LLM_ALLOWED_BASE_URL_HOSTS`로 호스트를 좁힌다. README에 한계를 적고 서버 네트워크 수준 차단도 권한다.
- **[검사 시점과 연결 시점 사이의 DNS 변경(리바인딩)]** → 호출 시점마다 재검사하지만 완전한 방어는 아니다. 허용 호스트 목록에 IP를 쓰면 이 위험이 사라진다.
- **[사용자 PC의 `localhost`와 서버의 `localhost`는 다름]** → 사용자가 자기 PC의 LM Studio를 쓰려고 `http://localhost:1234/v1`을 넣으면 서버는 **서버 자신의 localhost**에 접속하려다 실패한다. 사용자 PC의 사내 IP를 넣어야 하고, 그 PC에서 LM Studio가 외부 접속을 허용하고 방화벽이 열려 있어야 한다. 코드로 해결할 수 없는 환경 조건이라 README에 명시하고, 연결 실패 메시지가 "서버에 연결할 수 없으니 주소와 서버 상태를 확인하라"고 안내한다. `custom`의 예시 안내(`base_url_hint`)에도 이 점을 넣는다.
- **[Ollama의 첫 응답이 느림]** → 채팅 타임아웃을 120초로 길게 두고 설정으로 조정할 수 있게 한다. 너무 길면 연결이 매달리므로 기본값을 무한이 아닌 유한으로 둔다.
- **[서버 기본 `LLM_API_KEY`가 설정 없는 모든 사용자에게 공유되어 비용이 서버 소유자에게 감]** → 기본이 `fake`라 기본 설정에서는 비용이 없다. `openai`나 `openrouter`를 서버 기본으로 둘 때 비용이 공유된다는 점을 README에 경고로 적는다. 사용자별 한도는 범위 밖.
- **[`configurable`에 담은 LLM이 체크포인트에 저장될 가능성]** → 구현 중 테스트로 확인하고, 저장된다면 다른 전달 방식으로 바꾼다(결정 1에 기록).
- **[호환 서버가 `models.list()`를 지원하지 않음]** → 공인 provider는 정적 목록으로 대체하고, `custom`은 빈 목록과 실패 표시를 주어 사용자가 모델 이름을 직접 입력하게 한다.
- **[`models.list()`가 챗이 아닌 모델도 돌려줌]** → 이번에는 거르지 않는다. 화면 단계에서 다룬다. OpenRouter는 수백 개 모델을 돌려줄 수 있어 화면에서 검색이 필요할 수 있다.
- **[`openai`에서 `LLM_BASE_URL`을 쓰던 기존 구성이 기동 거부됨]** → 의도된 BREAKING이다. 오류 메시지가 `custom`을 쓰라고 안내한다.
- **[스키마 마이그레이션 실패 시 DB가 어정쩡한 상태]** → 한 트랜잭션으로 실행하고, 마이그레이션 테스트로 버전 1 DB가 2로 올라가는 것과 기존 데이터가 보존되는 것을 확인한다.
- **[`ChatService` 시그니처 변경으로 기존 테스트가 깨짐]** → 테스트 헬퍼를 한 곳(`conftest`/`make_service`)에서 고친다. 검증 내용은 바꾸지 않는다.
- **[`cryptography` 추가]** → 설치와 휠 빌드가 플랫폼마다 문제될 수 있으나 Windows와 Linux용 휠이 제공된다.

## Migration Plan

- 기존 개발 환경: `apiserver/.env`에 `SETTINGS_ENCRYPTION_KEY`를 추가하고 서버를 기동한다. 첫 기동에서 `app.db`가 스키마 버전 2로 올라간다. 새 DB는 처음부터 2로 만든다. `.env`에 `LLM_PROVIDER=openai`와 `LLM_BASE_URL`이 함께 있으면 `LLM_PROVIDER=custom`으로 바꾼다.
- 배포 순서: ① 마스터 키를 만들어 비밀 저장소에 보관 ② `SETTINGS_ENCRYPTION_KEY`를 환경변수로 주입 ③ 필요하면 `LLM_ALLOWED_BASE_URL_HOSTS`로 사내 LLM 서버 호스트를 지정 ④ 서버 기동(마이그레이션 자동) ⑤ 사용자가 설정 API로 provider를 저장.
- 롤백: 코드를 되돌리면 `user_llm_settings` 테이블은 남지만 이전 코드는 이를 읽지 않아 무해하다. 단 `user_version`이 2인 DB를 이전 코드가 열면 스키마가 더 새롭다는 사실을 모른 채 동작한다(이전 코드는 버전 1 이상이면 마이그레이션을 건너뛴다). 필요하면 `DROP TABLE user_llm_settings` 후 `PRAGMA user_version = 1`로 되돌린다.

## Open Questions

- 정적 모델 목록의 구체적인 값(`openai`, `openrouter`). 코드 선언이며 구현 때 정한다. 스펙은 "정적 목록이 있다"만 요구한다.
- OpenRouter의 `models.list()` 응답 형식이 OpenAI와 완전히 같은지. 호환 클라이언트로 읽히는 필드(`id`)만 쓰므로 구현에 지장이 없고, 읽지 못하면 정적 목록으로 대체되어 스펙이 바뀌지 않는다.
