from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr

from apiserver.auth.deps import check_origin, error_detail, require_password_changed
from apiserver.auth.service import AuthContext
from apiserver.llm.models import ModelLister
from apiserver.llm.registry import list_providers
from apiserver.llm.service import LLMSettingsService, SettingsValidationError

router = APIRouter(
    prefix="/llm",
    tags=["llm"],
    dependencies=[Depends(check_origin)],
    responses={
        401: {"description": "로그인이 필요하거나 세션이 만료됨"},
        403: {"description": "비밀번호 변경이 필요함"},
    },
)

MAX_FIELD_LENGTH = 2048


class ProviderInfo(BaseModel):
    id: str
    display_name: str
    api_key: Literal["required", "optional", "none"] = Field(description="API 키 요구")
    base_url: Literal["required", "fixed", "none"] = Field(description="주소 요구")
    base_url_hint: str | None = Field(description="주소 입력 안내(`custom` 만)")


class SaveSettingsRequest(BaseModel):
    provider: str = Field(max_length=64)
    model: str = Field(max_length=256, description="모델 이름. 목록으로 제한하지 않는다.")
    api_key: SecretStr | None = Field(
        default=None,
        max_length=MAX_FIELD_LENGTH,
        json_schema_extra={"writeOnly": True},
        description="API 키. 생략하면 같은 provider 와 주소로 저장된 키를 유지한다.",
    )
    base_url: str | None = Field(default=None, max_length=MAX_FIELD_LENGTH)


class SettingsResponse(BaseModel):
    configured: bool
    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key_set: bool = False
    api_key_masked: str | None = None
    updated_at: int | None = None


class ListModelsRequest(BaseModel):
    provider: str = Field(max_length=64)
    api_key: SecretStr | None = Field(
        default=None,
        max_length=MAX_FIELD_LENGTH,
        json_schema_extra={"writeOnly": True},
        description="생략하면 같은 provider 와 주소로 저장된 내 키를 쓴다. 저장하지 않는다.",
    )
    base_url: str | None = Field(default=None, max_length=MAX_FIELD_LENGTH)


class ListModelsResponse(BaseModel):
    models: list[str]
    source: Literal["remote", "static"]
    remote_error: bool
    auth_failed: bool


def get_llm_settings_service(request: Request) -> LLMSettingsService:
    return request.app.state.llm_settings


def get_model_lister(request: Request) -> ModelLister:
    return request.app.state.model_lister


ContextDep = Annotated[AuthContext, Depends(require_password_changed)]
SettingsDep = Annotated[LLMSettingsService, Depends(get_llm_settings_service)]
ListerDep = Annotated[ModelLister, Depends(get_model_lister)]


def _unprocessable(exc: SettingsValidationError) -> HTTPException:
    # 메시지는 입력한 키와 주소를 되풀이하지 않는 고정 문구다.
    return HTTPException(
        status_code=422, detail=error_detail("invalid_llm_settings", str(exc))
    )


def _secret(value: SecretStr | None) -> str | None:
    return value.get_secret_value() if value is not None else None


@router.get(
    "/providers",
    operation_id="list_llm_providers",
    summary="사용할 수 있는 provider 와 각 요구(키, 주소)",
)
def list_llm_providers(context: ContextDep) -> list[ProviderInfo]:
    return [
        ProviderInfo(
            id=spec.id,
            display_name=spec.display_name,
            api_key=spec.key.value,
            base_url=spec.url.value,
            base_url_hint=spec.url_hint,
        )
        for spec in list_providers()
    ]


@router.get(
    "/settings",
    operation_id="get_llm_settings",
    summary="내 LLM 설정(키는 마스킹)",
)
def get_llm_settings(service: SettingsDep, context: ContextDep) -> SettingsResponse:
    view = service.get(context.user.id)
    return SettingsResponse(**view.__dict__)


@router.put(
    "/settings",
    operation_id="save_llm_settings",
    summary="내 LLM 설정 저장(덮어쓰기)",
    responses={422: {"description": "provider 의 요구나 주소 정책에 맞지 않음"}},
)
def save_llm_settings(
    body: SaveSettingsRequest, service: SettingsDep, context: ContextDep
) -> SettingsResponse:
    try:
        view = service.save(
            context.user.id,
            provider=body.provider,
            model=body.model,
            api_key=_secret(body.api_key),
            base_url=body.base_url,
        )
    except SettingsValidationError as exc:
        raise _unprocessable(exc) from None
    return SettingsResponse(**view.__dict__)


@router.delete(
    "/settings",
    operation_id="delete_llm_settings",
    summary="내 LLM 설정 삭제",
    status_code=204,
)
def delete_llm_settings(service: SettingsDep, context: ContextDep) -> Response:
    service.delete(context.user.id)
    return Response(status_code=204)


@router.post(
    "/models",
    operation_id="list_llm_models",
    summary="provider 의 모델 목록 조회(원격 먼저, 실패하면 정적 목록)",
    responses={422: {"description": "provider 의 요구나 주소 정책에 맞지 않음"}},
)
async def list_llm_models(
    body: ListModelsRequest, lister: ListerDep, context: ContextDep
) -> ListModelsResponse:
    try:
        result = await lister.list_models(
            context.user.id,
            provider=body.provider,
            api_key=_secret(body.api_key),
            base_url=body.base_url,
        )
    except SettingsValidationError as exc:
        raise _unprocessable(exc) from None
    return ListModelsResponse(
        models=result.models,
        source=result.source,
        remote_error=result.remote_error,
        auth_failed=result.auth_failed,
    )
