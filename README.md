# testproj

FastAPI 백엔드(`apiserver`)와 Vue 3 프론트엔드(`testui`)로 구성된 모노레포입니다.

```
testproj/
+-- apiserver/   Python 3.12 + FastAPI (uv)
+-- testui/      Vue 3 + Vite (JavaScript)
+-- contracts/   API 계약 (openapi.json)
+-- openspec/    OpenSpec 명세와 change
```

## 사전 요구사항

- [uv](https://docs.astral.sh/uv/) (Python 3.12가 없으면 uv가 내려받습니다)
- Node.js `^22.18.0` 또는 `>=24.12.0`

## apiserver

```bash
cd apiserver
uv sync            # Python 3.12 가상환경 생성 및 의존성 설치
uv run apiserver   # http://127.0.0.1:8000 에서 개발 서버 실행 (자동 리로드)
uv run pytest      # 테스트
```

- Health 확인: `GET http://localhost:8000/api/v1/health` -> `{"status": "ok"}`
- 모든 API는 `/api/v1` prefix 아래에 있습니다.
- 자동 생성 문서: http://localhost:8000/docs

## testui

```bash
cd testui
npm install
npm run dev                  # http://localhost:5173
npm run test:unit -- --run   # 테스트
npm run lint
npm run build
```

개발 서버는 `/api`로 시작하는 요청을 `http://localhost:8000`(apiserver)으로 전달합니다.
브라우저에서는 CORS 설정 없이 `/api/...` 상대 경로로 호출하면 됩니다.

## 함께 실행하기

터미널 두 개를 열어 각각 실행합니다.

| 터미널 | 명령 | 주소 |
|---|---|---|
| 1 | `cd apiserver && uv run apiserver` | http://localhost:8000 |
| 2 | `cd testui && npm run dev` | http://localhost:5173 |

http://localhost:5173 을 열면 홈 화면 상단에 백엔드 상태가 표시됩니다.
apiserver를 끄고 새로고침하면 "백엔드에 연결할 수 없습니다"가 표시됩니다.
프록시 확인: `curl http://localhost:5173/api/v1/health`

## RAG 백엔드

`apiserver`는 LangGraph로 만든 RAG 흐름으로 질문에 답합니다.

```
POST /api/v1/chat/stream
        |
    ChatService --> LangGraph:  retrieve --> generate
                                  |            |
                              Retriever       LLM
                            (인메모리)  (사용자 설정 또는 서버 기본)
```

- 답변은 SSE(`text/event-stream`)로 스트리밍됩니다. 이벤트는 `start`(대화 식별자), `sources`(참고 문서), `token`(답변 조각), 그리고 `done` 또는 `error`입니다.
- `error` 이벤트의 `code`는 `llm_error`(일반 LLM 오류, 시간 초과와 연결 실패 포함), `llm_auth_error`(provider가 API 키를 거부함), `retrieval_error`, `internal_error`입니다. `llm_error`는 시간 초과와 연결 실패를 새 코드 없이 `message`로 구분합니다.
- 같은 `conversation_id`로 질문하면 이전 대화를 이어갑니다. 생략하면 서버가 새로 만들어 `start` 이벤트로 알려 줍니다.

### 키 없이 바로 시작하기 (기본값 `fake`)

`LLM_PROVIDER`의 기본값은 `fake`입니다. 외부 호출 없이 항상 같은 답변을 만들므로 API 키 없이 개발하고 테스트할 수 있습니다.

채팅 API는 **로그인이 필요**합니다. 서버를 띄우는 방법과 로그인은 아래 "계정과 로그인" 절을 보세요.

```bash
# 로그인해서 세션 쿠키를 cookies.txt 에 저장 (-c)
curl -c cookies.txt -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "password": "<비밀번호>"}'

# 저장한 쿠키를 쓰면서(-b) 질문 (-N: 버퍼링 없이 이벤트를 도착하는 대로 출력)
curl -N -b cookies.txt -X POST http://localhost:8000/api/v1/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"question": "what is RAG"}'
```

이어서 질문하려면 `start` 이벤트로 받은 `conversation_id`를 함께 보냅니다. 대화는 만든 사용자에게 묶여 있어 다른 사용자는 이어 갈 수 없습니다("찾을 수 없음" 404).

```bash
curl -N -b cookies.txt -X POST http://localhost:8000/api/v1/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"question": "tell me more", "conversation_id": "<start 이벤트의 값>"}'
```

> **Windows에서 한글 질문을 보낼 때:** Git Bash·PowerShell·cmd는 명령줄의 한글을 UTF-8이 아닌 로케일 인코딩(CP949)으로 보내
> 서버가 `400 There was an error parsing the body`를 반환할 수 있습니다. 서버는 UTF-8 JSON만 받습니다. 한글 본문은 UTF-8로 저장한 파일을
> `--data-binary @question.json`으로 보내거나, Swagger UI(`http://localhost:8000/docs`)를 사용하세요.

### 서버 기본 LLM 연결하기

`apiserver/.env.example`을 `apiserver/.env`로 복사해 값을 채웁니다. `.env`는 버전 관리에서 제외됩니다. 실제 환경변수가 `.env`보다 우선합니다.

| 변수 | 설명 |
|---|---|
| `LLM_PROVIDER` | `fake`(기본), `openai`, `openrouter`, `custom` |
| `LLM_MODEL` | 모델 이름 (기본 `gpt-4o-mini`) |
| `LLM_API_KEY` | `openai`, `openrouter`일 때 필수. 저장소에 커밋하지 마세요 |
| `LLM_BASE_URL` | `custom`일 때 필수(사설 호환 서버 주소). `openai`, `openrouter`에서는 쓸 수 없습니다 |

- 키나 주소 요구를 지키지 않거나 지원하지 않는 제공자 이름이면 **서버가 기동 시점에 실패**하고 원인을 알려 줍니다.
- **주의: `openai`, `openrouter`를 쓰면 질문과 검색된 문서가 외부 LLM 서비스로 전송됩니다.** 민감한 데이터는 넣지 마세요.
- **주의: 서버 기본으로 `openai`나 `openrouter`를 두면 `LLM_API_KEY`의 비용을 LLM 설정이 없는 모든 사용자가 나눠 씁니다.** 기본값 `fake`에서는 비용이 없습니다.
- **변경 안내:** 예전의 `LLM_PROVIDER=openai`와 `LLM_BASE_URL` 조합(호환 서버를 가리키는 용도)은 더 이상 동작하지 않고 기동이 거부됩니다. Ollama, LM Studio 같은 사설 서버는 `LLM_PROVIDER=custom`과 `LLM_BASE_URL`을 쓰세요.

## LLM 설정

로그인한 사용자는 자기 LLM(provider, 모델, API 키, 주소)을 직접 정할 수 있습니다. 설정하지 않은 사용자는 위의 서버 기본 LLM(`LLM_*`)을 씁니다. 설정을 저장하면 서버를 재시작하지 않아도 **다음 질문부터** 적용되고, 대화 중에 모델을 바꿔도 이전 대화는 이어집니다.

### 마스터 키 (필수)

사용자의 API 키는 Fernet으로 암호화해 DB에 저장하며, 암호화 키(마스터 키)는 환경변수 `SETTINGS_ENCRYPTION_KEY`로 줍니다. **이 값이 없거나 형식이 틀리면 서버가 기동하지 않습니다.**

```bash
cd apiserver
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

출력된 값을 `apiserver/.env`의 `SETTINGS_ENCRYPTION_KEY=`에 넣거나 비밀 저장소에서 환경변수로 주입하세요. 저장소에 올리지 마세요.

> **경고: 마스터 키를 잃으면 저장된 사용자 키를 복구할 수 없습니다.** 안전한 곳에 따로 보관하세요. 잃었거나 다른 키로 바꿔 기동하면 키가 있는 설정으로 채팅할 때 `409`(`llm_settings_unusable`)가 나고, 사용자가 설정을 다시 저장해야 합니다. 키 없이 쓰는 `custom` 설정은 영향이 없습니다.

### 환경변수

| 변수 | 기본값 | 설명 |
|---|---|---|
| `SETTINGS_ENCRYPTION_KEY` | 없음(필수) | 위의 마스터 키 |
| `LLM_REQUEST_TIMEOUT_SECONDS` | `120` | 채팅 LLM 호출 타임아웃(초). 사설 서버는 모델을 처음 올릴 때 첫 응답이 수십 초 늦을 수 있어 길게 둡니다 |
| `LLM_MODELS_TIMEOUT_SECONDS` | `10` | 모델 목록 조회 타임아웃(초) |
| `LLM_ALLOWED_BASE_URL_HOSTS` | 비어 있음 | `custom` 주소로 쓸 수 있는 호스트 목록(쉼표 구분). 비어 있으면 제한 없음 |
| `LLM_RESTRICT_BASE_URL_TO_PUBLIC` | `false` | 켜면 사설 주소와 localhost도 거부하고 공인 주소만 허용 |

두 타임아웃은 0보다 커야 하며 아니면 기동이 거부됩니다.

### provider

`GET /api/v1/llm/providers`가 같은 내용을 돌려줍니다.

| id | API 키 | 주소 | 용도 |
|---|---|---|---|
| `fake` | 없음 | 없음 | 개발과 테스트 |
| `openai` | 필수 | 고정(입력 불가) | OpenAI |
| `openrouter` | 필수 | 고정(입력 불가) | OpenRouter |
| `custom` | 선택 | 필수 | 사내 Ollama, LM Studio 같은 OpenAI 호환 서버 |

### Ollama와 LM Studio 설정 예

`custom`을 고르고 서버의 OpenAI 호환 주소(`/v1`까지)를 넣습니다. 이런 서버는 보통 키가 없으므로 **키는 생략**합니다.

| 서버 | `base_url` 예 | 모델 이름 예 |
|---|---|---|
| Ollama | `http://10.1.2.3:11434/v1` | `llama3:8b` |
| LM Studio | `http://192.168.0.5:1234/v1` | LM Studio에서 불러온 모델 이름 |

> **`localhost` 함정:** 이 주소에는 **apiserver가 접속**합니다. 서버의 `localhost`와 사용자 PC의 `localhost`는 다릅니다. 사용자 PC의 LM Studio를 쓰려면 `localhost`가 아니라 **그 PC의 사내 IP**를 넣어야 하고, 그 PC에서 LM Studio가 외부 접속을 허용하며 방화벽이 열려 있어야 합니다. 연결할 수 없으면 채팅은 "서버에 연결할 수 없습니다. 설정의 주소와 서버 상태를 확인해 주세요"로 끝납니다.

### curl로 설정하기

로그인으로 받은 쿠키(`cookies.txt`)를 씁니다. 로그인 방법은 위 "키 없이 바로 시작하기"를 보세요.

```bash
# provider 목록과 각 요구(키, 주소)
curl -b cookies.txt http://localhost:8000/api/v1/llm/providers

# 모델 목록 조회. 키는 저장되지 않습니다. 원격 조회가 실패하면 정적 목록(custom은 빈 목록)과 remote_error=true가 옵니다.
curl -b cookies.txt -X POST http://localhost:8000/api/v1/llm/models \
  -H "Content-Type: application/json" \
  -d '{"provider": "custom", "base_url": "http://10.1.2.3:11434/v1"}'

# 설정 저장(덮어쓰기). custom 은 키를 생략할 수 있습니다.
curl -b cookies.txt -X PUT http://localhost:8000/api/v1/llm/settings \
  -H "Content-Type: application/json" \
  -d '{"provider": "custom", "model": "llama3:8b", "base_url": "http://10.1.2.3:11434/v1"}'

# openai 는 키가 필요합니다.
curl -b cookies.txt -X PUT http://localhost:8000/api/v1/llm/settings \
  -H "Content-Type: application/json" \
  -d '{"provider": "openai", "model": "gpt-4o-mini", "api_key": "<키>"}'

# 내 설정 확인(키는 마스킹: ********1234) 과 삭제
curl -b cookies.txt http://localhost:8000/api/v1/llm/settings
curl -b cookies.txt -X DELETE http://localhost:8000/api/v1/llm/settings

# 저장한 설정으로 질문
curl -N -b cookies.txt -X POST http://localhost:8000/api/v1/chat/stream \
  -H "Content-Type: application/json" -d '{"question": "what is RAG"}'
```

- `api_key`를 생략하면 **같은 provider와 같은 주소로 저장된** 키를 유지합니다. provider나 주소를 바꾸면서 키를 생략하면 `422`로 거부해 키를 다시 입력하게 합니다(키가 엉뚱한 서버로 가는 것을 막기 위함). 키가 필요 없는 `fake`로 바꾸면 이전 키는 지워집니다.
- 저장 요청은 연결을 검증하지 않습니다. 키가 맞는지는 모델 목록 조회(`auth_failed=true`)나 채팅의 `llm_auth_error`로 알 수 있습니다.

### `custom` 주소 정책

사내 서비스이므로 **사설 주소(`10.x`, `172.16.x`, `192.168.x`)와 `localhost`는 기본으로 허용**합니다. 대신 쓸 이유가 없는 위험한 주소는 **어떤 설정으로도 거부**합니다: 링크 로컬(`169.254.x.x`, 클라우드 메타데이터 포함), `0.0.0.0`, 멀티캐스트, 예약 주소, `http`와 `https` 이외의 스킴. 호출은 리다이렉트를 따르지 않으며, 주소는 저장할 때와 **호출할 때마다** 검사합니다.

- `LLM_ALLOWED_BASE_URL_HOSTS=llm.corp,10.1.2.3`처럼 주면 그 호스트만 허용합니다(대소문자와 포트는 무시).
- `LLM_RESTRICT_BASE_URL_TO_PUBLIC=true`면 사설 주소와 `localhost`도 거부합니다. 사내가 아닌 곳에 배포할 때 쓰세요.
- **남는 위험:** 사설 주소를 허용하므로 직원이 서버를 발판 삼아 사내망의 포트를 탐색하거나 서비스 존재를 확인할 수 있습니다. 응답 내용을 읽어 가기는 어렵지만 완전히 막지는 못합니다. 보안 요구가 있으면 허용 호스트 목록으로 좁히고, 서버의 **네트워크 수준에서도 차단**하세요.
- 저장 뒤 DNS가 바뀌는 경우를 완전히 막지는 못합니다. 허용 호스트에 IP를 쓰면 이 위험이 사라집니다.

### 오류 구분

- `llm_auth_error`: provider가 API 키를 거부했습니다(401, 403). 설정에서 키를 확인하세요.
- `llm_error`(메시지로 구분): 응답 시간 초과, 서버 연결 실패, 그 밖의 provider 오류.
- `409 llm_settings_unusable`(스트림 시작 전 JSON): 저장된 설정을 지금은 쓸 수 없습니다(마스터 키 불일치, 저장 뒤 주소가 정책에 맞지 않게 됨). 설정을 다시 확인해 저장하세요.

### 현재 한계

- 검색은 코드에 포함된 시드 문서 몇 건을 단어 겹침으로 찾는 **임시 구현**입니다. 문서 수집, 임베딩, 벡터 검색은 아직 없습니다.
- **한국어 조사를 처리하지 않습니다.** 공백으로 나눈 단어가 정확히 같아야 매칭하므로 `RAG가 뭐야?`는 `RAG`와 다른 단어(`rag가`)로 보여 참고 문서가 비어 나옵니다(오류는 아니며 스트림은 정상 종료). `RAG 검색 증강 생성이 뭐야`처럼 조사가 붙지 않은 단어가 들어가면 문서를 찾습니다. 형태소 분석이나 임베딩 기반 검색을 도입하는 후속 change에서 해결합니다.
- 대화 이력은 서버 **메모리에만** 있어서 서버를 재시작하면 사라집니다. 대화의 소유 정보도 같이 사라집니다.
- 사용자별 LLM 설정은 `testui`의 `/settings` 화면에서 바꿀 수 있습니다(아래 "챗봇 화면의 LLM 설정" 참고). `curl`로도 설정할 수 있습니다.
- 모델 목록은 provider가 돌려주는 대로 보여 줍니다. 채팅이 아닌 모델(임베딩 등)도 섞일 수 있습니다.

## 계정과 로그인

채팅을 비롯한 API는 로그인해야 쓸 수 있습니다(`GET /api/v1/health`와 로그인만 예외). 계정은 **관리자만** 만들 수 있고 공개 회원가입은 없습니다.

`testui`에는 로그인 화면(`/login`)이 있어 브라우저에서 로그인하고 채팅을 쓸 수 있습니다. 화면 사용법은 아래 "챗봇 화면"을 보세요. `curl`로도 같은 일을 할 수 있습니다.

### 환경변수

`apiserver/.env`에 적거나 실제 환경변수로 설정합니다(환경변수가 우선). 항목만 담은 예시는 `apiserver/.env.example`에 있습니다.

| 변수 | 기본값 | 설명 |
|---|---|---|
| `ADMIN_USERNAME` | 없음 | 첫 관리자 아이디 |
| `ADMIN_PASSWORD` | 없음 | 첫 관리자 비밀번호(8자 이상). 저장소에 커밋하지 마세요 |
| `DATABASE_PATH` | `apiserver/data/app.db` | SQLite 파일 경로 (`data/`는 버전 관리에서 제외됨) |
| `SESSION_IDLE_MINUTES` | `480` | 마지막 요청 후 이 시간(분)이 지나면 세션 만료 |
| `SESSION_COOKIE_NAME` | `session` | 세션 쿠키 이름 |
| `SESSION_COOKIE_SECURE` | `false` | HTTPS 배포에서는 `true` |
| `LOGIN_MAX_ATTEMPTS` | `5` | 이 횟수만큼 연속 실패하면 계정을 잠금 |
| `LOGIN_LOCK_MINUTES` | `15` | 잠금 시간(분) |
| `ALLOWED_ORIGINS` | `["http://localhost:5173"]` | 브라우저에서 오는 상태 변경 요청의 `Origin` 허용 목록(JSON 배열) |

### 첫 관리자 등록

관리자 계정이 하나도 없을 때만, 서버가 기동할 때 환경변수로 첫 관리자를 만듭니다.

1. `ADMIN_USERNAME`, `ADMIN_PASSWORD`를 설정하고 서버를 기동합니다.
2. 그 계정으로 로그인합니다. **처음에는 비밀번호를 바꾸기 전까지 다른 API를 쓸 수 없습니다.**
3. 비밀번호를 바꿉니다.
4. **`ADMIN_PASSWORD`를 `.env`와 환경에서 지우세요.** 이후에는 어차피 무시되지만, 비밀번호가 파일과 셸 기록에 남아 있을 이유가 없습니다.

- 관리자가 이미 있으면(비활성 포함) 환경변수는 무시되고, 기존 계정의 비밀번호를 덮어쓰지 않습니다. 재시작해도 바꾼 비밀번호가 유지됩니다.
- 관리자가 없는데 두 변수가 비어 있거나 비밀번호가 8자 미만이면 **서버가 기동하지 않고** 원인을 알려 줍니다. 코드에 기본 관리자나 기본 비밀번호는 없습니다.
- **권장:** 관리자 계정은 권한이 크므로 환경변수에는 길고 무작위인 비밀번호를 쓰세요. 정책은 길이 8자 이상만 강제하므로 `password123` 같은 약한 값도 통과합니다.

```bash
cd apiserver
ADMIN_USERNAME=root ADMIN_PASSWORD='<8자 이상>' uv run apiserver
```

### 관리자 API로 계정 만들기

관리자만 `/api/v1/admin/*`를 쓸 수 있습니다(일반 사용자는 `403`, 로그인하지 않으면 `401`). `-c`는 쿠키를 저장하고 `-b`는 저장한 쿠키를 보냅니다.

```bash
# 1) 관리자로 로그인하고 비밀번호를 바꿉니다(처음 한 번).
curl -c admin.txt -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "root", "password": "<ADMIN_PASSWORD>"}'
curl -b admin.txt -X POST http://localhost:8000/api/v1/auth/password \
  -H "Content-Type: application/json" \
  -d '{"current_password": "<ADMIN_PASSWORD>", "new_password": "<새 비밀번호>"}'

# 2) 계정을 만듭니다. 임시 비밀번호는 사용자가 첫 로그인 때 바꿔야 합니다.
curl -b admin.txt -X POST http://localhost:8000/api/v1/admin/users \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "password": "<임시 비밀번호>", "role": "user"}'

# 3) 목록, 비활성화, 비밀번호 초기화
curl -b admin.txt http://localhost:8000/api/v1/admin/users
curl -b admin.txt -X POST http://localhost:8000/api/v1/admin/users/2/active \
  -H "Content-Type: application/json" -d '{"active": false}'
curl -b admin.txt -X POST http://localhost:8000/api/v1/admin/users/2/password \
  -H "Content-Type: application/json" -d '{"password": "<새 임시 비밀번호>"}'
```

- 비활성화하면 그 사용자의 기존 세션이 **즉시** 무효가 되고 로그인도 막힙니다. 계정 삭제 기능은 없습니다. 자기 자신과 마지막 활성 관리자는 비활성화할 수 없습니다(`409`).
- 비밀번호를 초기화하면 그 계정의 세션이 모두 끝나고 로그인 실패 잠금도 풀립니다. 비밀번호를 잊은 사용자는 이 방법으로 해결합니다.

### 비밀번호와 로그인 실패 잠금

- 비밀번호 정책은 **8자 이상**입니다. 문자 종류, 특수문자, 흔한 비밀번호 검사 같은 다른 제한은 없습니다. 비밀번호는 argon2id 해시로만 저장되고 로그와 응답에 나오지 않습니다.
- 같은 계정에서 **5회 연속 로그인에 실패하면 15분간 잠깁니다**(`429`와 `Retry-After`). 잠긴 동안에는 올바른 비밀번호로도 로그인할 수 없습니다. 성공하면 실패 횟수가 0으로 돌아갑니다.
- 누군가 일부러 틀려서 다른 사용자를 잠글 수 있다는 점이 알려진 한계입니다. 관리자가 비밀번호를 초기화하면 바로 풀립니다.

### 한계

- 세션은 서버 한 개를 전제로 합니다(SQLite). 여러 인스턴스로 늘리려면 DB와 세션 저장소를 바꿔야 합니다.
- 대화 이력은 여전히 메모리에만 있습니다.
- HTTPS를 쓰지 않으면 비밀번호와 세션 쿠키가 평문으로 오갑니다. 로컬 개발에서는 괜찮지만 배포할 때는 HTTPS와 `SESSION_COOKIE_SECURE=true`를 쓰세요.

## 챗봇 화면

`testui`에서 로그인하고 `/chat`에서 RAG 백엔드와 대화할 수 있습니다. 백엔드 환경변수와 서버 기본 LLM은 위 "RAG 백엔드"와 "LLM 설정" 절을 참조하세요.

### 실행 순서

1. `apiserver/.env`에 `SETTINGS_ENCRYPTION_KEY`(위 "마스터 키")와 처음 관리자(`ADMIN_USERNAME`, `ADMIN_PASSWORD`)를 넣습니다.
2. 터미널 1: `cd apiserver && uv run apiserver`
3. 터미널 2: `cd testui && npm run dev`
4. 브라우저에서 http://localhost:5173 을 열고 상단의 "로그인"을 누릅니다. 처음 관리자는 로그인 직후 비밀번호 변경 화면으로 이동합니다. 바꾼 뒤 "챗봇"이 열립니다.

### 화면 목록과 접근 규칙

| 경로 | 화면 | 접근 |
|---|---|---|
| `/` | 홈(백엔드 상태) | 누구나 |
| `/login` | 로그인 | 로그인하지 않은 사용자(로그인했으면 `/chat`으로 이동) |
| `/password` | 비밀번호 변경 | 로그인한 사용자. 임시 비밀번호 계정은 여기서 바꾸기 전에는 다른 화면으로 못 감 |
| `/chat` | 챗봇 | 로그인한 사용자 |
| `/settings` | LLM 설정 | 로그인한 사용자 |
| `/admin` | 계정 관리 | 관리자만 |

> **화면의 접근 통제는 편의일 뿐이고 보안 경계가 아닙니다.** 모든 API는 서버가 인증과 권한(`401`/`403`)을 다시 검사하므로 화면 가드를 우회해도 데이터가 노출되지 않습니다.

로그인 상태는 서버가 주는 `HttpOnly` 세션 쿠키로 유지되며(새로고침해도 유지), 비밀번호와 세션 식별자는 브라우저 저장소에 저장하지 않습니다. 세션이 만료되면 로그인 화면으로 이동하고 만료 안내를 보여 줍니다.

### 사용법

| 동작 | 방법 |
|---|---|
| 질문 전송 | 입력창에 쓰고 `Enter` 또는 "전송" 버튼 |
| 줄바꿈 | `Shift+Enter` (전송되지 않음) |
| 생성 중단 | 답변이 생성되는 동안 "중단" 버튼. 그때까지 받은 텍스트는 남습니다 |
| 새 대화 | 상단의 "새 대화" 버튼. 목록과 `conversation_id`를 비웁니다 |
| 다시 시도 | 오류가 난 답변의 "다시 시도" 버튼. 같은 질문을 다시 보냅니다 |
| 로그아웃 | 상단 내비게이션의 "로그아웃". 대화 내용도 화면에서 지워집니다 |

채팅 중 오류는 원인에 맞게 안내합니다: LLM 키가 거부되면(`llm_auth_error`) "설정에서 키를 확인하라"는 안내와 `/settings` 링크, 저장된 설정을 쓸 수 없으면(`409`) 설정을 다시 저장하라는 안내와 링크, 사설 서버의 시간 초과와 연결 실패는 서버가 준 문구를 그대로 보여 줍니다.

### 챗봇 화면의 LLM 설정 (`/settings`)

위에서 설명한 "LLM 설정"을 화면에서 합니다. 세 단계를 위에서 아래로 진행합니다.

1. **제공자 선택:** 서버가 알려 주는 provider 목록이 나옵니다. 입력칸은 제공자의 요구에 따라 달라집니다(키만 / 주소와 선택 키 / 둘 다 없음). 화면에 provider 이름을 고정해 두지 않아, 서버에 provider를 추가하면 화면에 그대로 나타납니다.
2. **키와 주소:** 사설 서버(Ollama, LM Studio)는 주소를 입력하고 키는 비워 둡니다. **`localhost`는 서버의 `localhost`입니다**(위 "Ollama와 LM Studio 설정 예" 참고). 키는 가려서 입력되고 저장이나 조회가 끝나면 화면에서 지워집니다.
3. **모델:** "모델 불러오기"로 목록을 받아 고르거나 직접 입력합니다. 사설 서버가 꺼져 있어 목록을 못 받으면 직접 입력 안내가 나옵니다.

저장한 키는 키 칸을 비워 두면 유지됩니다(같은 provider와 주소일 때만). provider나 주소를 바꾸면 키를 다시 입력해야 합니다. "설정 삭제"는 확인을 거친 뒤 서버 기본 LLM으로 돌아갑니다.

### 관리자 화면 (`/admin`)

관리자에게만 "계정 관리"가 보입니다. 계정 목록(아이디, 역할, 활성 여부, 비밀번호 변경 필요 여부), 계정 만들기(임시 비밀번호 8자 이상), 비활성화와 재활성화(비활성화는 확인 단계), 비밀번호 초기화를 할 수 있습니다. 자기 자신과 마지막 관리자는 비활성화할 수 없고, 계정을 삭제하는 기능은 없습니다.

답변은 토큰이 도착하는 대로 이어서 표시되고, 답변 아래에 참고 문서의 제목과 발췌문이 나타납니다. 답변은 텍스트로만 표시되며 마크다운과 HTML은 해석하지 않습니다.

### UI 구성

```
testui/src/
+-- api/           client.js (request, ApiError, 401 핸들러), auth.js, admin.js, llm.js, chat.js, sse.js, health.js
+-- stores/        auth.js  로그인 상태(Pinia, 메모리만)
+-- router/        index.js  라우트, 접근 가드, 안전한 redirect 검사
+-- lib/           providers.js  provider 요구로 입력칸 결정
+-- composables/   useChat.js  대화 상태와 스트림 소비, 오류 안내
+-- components/chat/   ChatInput, ChatMessage, ChatSources  (표시 전용)
+-- views/         LoginView, PasswordView, ChatView, SettingsView, AdminView, HomeView
```

`api/` -> `stores`, `composables` -> `components`, `views` 순으로 의존합니다. `api/`는 스토어와 라우터를 import하지 않고, 401 처리는 `setUnauthorizedHandler`로 바깥에서 등록합니다. 모든 HTTP 호출은 `src/api/` 안에서만 이루어지며, 브라우저 `EventSource`는 POST 본문을 보낼 수 없어 `fetch`와 `ReadableStream`으로 SSE를 직접 파싱합니다.

### 한계

- 대화는 `/chat` 화면 안에서만 유지됩니다. 다른 화면으로 이동하면 진행 중인 응답은 중단되고 대화 목록도 사라집니다. 새로고침해도 마찬가지입니다.
- 대화 목록과 저장/복원은 없습니다.
- 비밀번호 찾기와 계정 삭제 화면은 없습니다(비밀번호를 잊으면 관리자가 초기화합니다).
- 브라우저 자동 테스트(E2E)는 없고 단위 테스트와 수동 확인으로 검증합니다.

## API 계약

`contracts/openapi.json`은 apiserver가 제공하는 API의 OpenAPI 스펙이며, apiserver와 testui가 공유하는 유일한 계약입니다.
직접 편집하지 말고 항상 코드에서 생성합니다. 서버를 띄우지 않아도 됩니다.

```bash
cd apiserver
uv run python scripts/export_openapi.py   # contracts/openapi.json 갱신
```

- **API를 바꾸면** 엔드포인트, 요청/응답 모델을 변경한 뒤 위 명령을 실행하고, `contracts/openapi.json`의 diff를 검토해 **코드와 함께 커벋**합니다.
- **`uv run pytest`의 `test_contract_file_matches_app`이 실패하면** 커밋된 계약이 코드와 다르다는 뜻입니다. 위 명령을 실행해 파일을 갱신하세요.
- **모든 operation에는 `operation_id`를 명시합니다** (`<동사>_<리소스>` snake_case, 예: `get_health`). 자동 생성된 이름은 경로가 바뀔 때 같이 바뀝니다.
- **testui에 새 api 함수를 추가하면** `testui/src/api/__tests__/contract.spec.js`에 그 함수가 호출하는 경로가 계약에 있는지 검증하는 항목을 추가합니다.
