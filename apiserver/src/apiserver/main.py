import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse

from apiserver.api.v1.router import api_router
from apiserver.auth.bootstrap import bootstrap_admin as register_first_admin
from apiserver.auth.container import build_auth_container
from apiserver.core.config import Settings, get_settings
from apiserver.llm.crypto import KeyCipher
from apiserver.llm.models import ModelLister
from apiserver.llm.repository import LLMSettingsRepository
from apiserver.llm.service import LLMResolver, LLMSettingsService
from apiserver.llm.url_policy import BaseUrlPolicy
from apiserver.rag.llm import build_llm
from apiserver.rag.retriever import InMemoryRetriever
from apiserver.rag.service import ChatService

API_V1_PREFIX = "/api/v1"
# 이 경로의 검증 오류 응답에는 요청 본문(`input`)을 되풀이하지 않는다(API 키가 담길 수 있다).
SECRET_BODY_PREFIX = f"{API_V1_PREFIX}/llm/"


async def _validation_error_handler(request: Request, exc: RequestValidationError):
    if not request.url.path.startswith(SECRET_BODY_PREFIX):
        return await request_validation_exception_handler(request, exc)
    errors = [
        {key: value for key, value in error.items() if key in {"type", "loc", "msg"}}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, *, bootstrap_admin: bool = True) -> FastAPI:
    """앱을 만든다. 잘못된 설정은 여기(기동 시점)에서 실패한다.

    `settings` 를 주면 환경변수를 읽지 않는다(테스트와 계약 생성에서 환경을 격리하기 위함).
    `bootstrap_admin=False` 면 첫 관리자 등록을 건너뛴다(계약 생성, 계정이 필요 없는 테스트).
    """
    settings = settings or get_settings()

    app = FastAPI(title="apiserver")
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.state.settings = settings
    app.state.auth = build_auth_container(settings)
    try:
        # 마스터 키가 없거나 형식이 틀리면 기동을 거부한다(오류에 키 값은 없다).
        app.state.key_cipher = KeyCipher(
            settings.settings_encryption_key.get_secret_value()
            if settings.settings_encryption_key
            else None
        )
        if bootstrap_admin:
            register_first_admin(settings, app.state.auth)
    except Exception:
        # 기동이 중단되므로 열어 둔 DB 연결을 닫는다.
        app.state.auth.db.close()
        raise
    app.state.chat_service = ChatService(retriever=InMemoryRetriever())

    url_policy = BaseUrlPolicy(
        allowed_hosts=settings.llm_allowed_base_url_hosts,
        restrict_to_public=settings.llm_restrict_base_url_to_public,
    )
    # 서버 기본 LLM 은 기동 시 한 번 만들어 설정이 없는 사용자가 재사용한다.
    app.state.default_llm = build_llm(settings)
    app.state.url_policy = url_policy
    app.state.llm_settings_repo = LLMSettingsRepository(app.state.auth.db)
    app.state.llm_settings = LLMSettingsService(
        repo=app.state.llm_settings_repo,
        cipher=app.state.key_cipher,
        url_policy=url_policy,
    )
    app.state.model_lister = ModelLister(
        repo=app.state.llm_settings_repo,
        cipher=app.state.key_cipher,
        url_policy=url_policy,
        timeout_seconds=settings.llm_models_timeout_seconds,
    )
    app.state.llm_resolver = LLMResolver(
        repo=app.state.llm_settings_repo,
        cipher=app.state.key_cipher,
        url_policy=url_policy,
        default_llm=app.state.default_llm,
        request_timeout_seconds=settings.llm_request_timeout_seconds,
    )
    # API 키는 출력하지 않는다.
    logger.info("LLM provider: %s (model: %s)", settings.llm_provider, settings.llm_model)

    app.include_router(api_router, prefix=API_V1_PREFIX)
    return app
