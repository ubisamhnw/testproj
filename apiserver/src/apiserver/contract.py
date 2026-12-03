import json
from pathlib import Path

from fastapi import FastAPI

from apiserver.core.config import Settings

# apiserver/src/apiserver/contract.py -> 저장소 루트는 3단계 위
CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contracts" / "openapi.json"

EXPORT_COMMAND = "cd apiserver && uv run python scripts/export_openapi.py"


def build_contract_app() -> FastAPI:
    """계약 생성용 앱. 사용자 환경변수와 .env 에 영향받지 않도록 설정을 고정한다."""
    # 순환 import 를 피하기 위해 함수 안에서 import 한다.
    from apiserver.main import create_app

    settings = Settings(
        _env_file=None,
        llm_provider="fake",
        # 계약에 들어가지 않는 고정 더미 키. 실제 마스터 키가 아니다.
        settings_encryption_key="ZHVtbXktY29udHJhY3Qta2V5LW5vdC1mb3ItdXNlISE=",
        database_path=":memory:",
        admin_username=None,
        admin_password=None,
    )
    # 계약 생성 앱은 요청을 처리하지 않으므로 계정이 필요 없다. DB 파일을 만들지도 않는다.
    app = create_app(settings=settings, bootstrap_admin=False)
    app.state.auth.db.close()
    return app


def render_openapi(app: FastAPI) -> bytes:
    """OpenAPI 스펙을 결정적인 UTF-8(LF) JSON 바이트로 렌더링한다."""
    text = json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False)
    return (text + "\n").encode("utf-8")


def write_contract(app: FastAPI) -> Path:
    """계약 파일을 쓴다. write_text는 Windows에서 CRLF를 만들므로 write_bytes를 쓴다."""
    CONTRACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONTRACT_PATH.write_bytes(render_openapi(app))
    return CONTRACT_PATH
