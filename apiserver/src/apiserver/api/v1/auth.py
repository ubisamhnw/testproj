from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr

from apiserver.auth.container import AuthContainer
from apiserver.auth.deps import (
    check_origin,
    error_detail,
    get_auth,
    get_current_context,
)
from apiserver.auth.passwords import PasswordPolicyError
from apiserver.auth.service import (
    AccountLockedError,
    AuthContext,
    InvalidCredentialsError,
)

# 로그인은 인증 없이 호출되지만 Origin 검사는 받는다(로그인 CSRF 방지).
public_router = APIRouter(
    prefix="/auth", tags=["auth"], dependencies=[Depends(check_origin)]
)
router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(check_origin)])

UNAUTHORIZED_RESPONSE = {401: {"description": "로그인이 필요하거나 세션이 만료됨"}}


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64, description="아이디")
    password: SecretStr = Field(min_length=1, max_length=1024, description="비밀번호")


class MeResponse(BaseModel):
    username: str
    role: str
    must_change_password: bool


class PasswordChangeRequest(BaseModel):
    current_password: SecretStr = Field(min_length=1, max_length=1024)
    new_password: SecretStr = Field(max_length=1024, description="새 비밀번호(8자 이상)")


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    settings = request.app.state.settings
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )


def _me(context: AuthContext) -> MeResponse:
    user = context.user
    return MeResponse(
        username=user.username, role=user.role, must_change_password=user.must_change_password
    )


@public_router.post(
    "/login",
    operation_id="login",
    response_model=MeResponse,
    summary="아이디와 비밀번호로 로그인한다",
    openapi_extra={"security": []},
    responses={
        401: {"description": "아이디 또는 비밀번호가 올바르지 않음"},
        429: {"description": "로그인 실패가 많아 계정이 잠김"},
    },
)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    auth: Annotated[AuthContainer, Depends(get_auth)],
) -> MeResponse:
    try:
        result = auth.service.login(body.username, body.password.get_secret_value())
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=401,
            detail=error_detail("invalid_credentials", "아이디 또는 비밀번호가 올바르지 않습니다."),
        ) from None
    except AccountLockedError as exc:
        raise HTTPException(
            status_code=429,
            detail=error_detail("account_locked", "로그인 시도가 너무 많습니다. 잠시 후 다시 시도해 주세요."),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from None

    _set_session_cookie(response, request, result.token)
    return MeResponse(
        username=result.user.username,
        role=result.user.role,
        must_change_password=result.user.must_change_password,
    )


@router.get(
    "/me",
    operation_id="get_me",
    response_model=MeResponse,
    summary="로그인한 사용자 정보를 돌려준다",
    responses=UNAUTHORIZED_RESPONSE,
)
def get_me(context: Annotated[AuthContext, Depends(get_current_context)]) -> MeResponse:
    return _me(context)


@router.post(
    "/logout",
    operation_id="logout",
    status_code=204,
    summary="현재 세션을 끝낸다",
    responses=UNAUTHORIZED_RESPONSE,
)
def logout(
    request: Request,
    response: Response,
    auth: Annotated[AuthContainer, Depends(get_auth)],
    context: Annotated[AuthContext, Depends(get_current_context)],
) -> Response:
    cookie_name = request.app.state.settings.session_cookie_name
    auth.sessions.delete(context.token_hash)
    result = Response(status_code=204)
    result.delete_cookie(cookie_name, path="/")
    return result


@router.post(
    "/password",
    operation_id="change_password",
    status_code=204,
    summary="비밀번호를 바꾼다",
    responses={
        **UNAUTHORIZED_RESPONSE,
        422: {"description": "새 비밀번호가 정책(8자 이상)을 만족하지 않음"},
    },
)
def change_password(
    body: PasswordChangeRequest,
    request: Request,
    auth: Annotated[AuthContainer, Depends(get_auth)],
    context: Annotated[AuthContext, Depends(get_current_context)],
) -> Response:
    cookie_name = request.app.state.settings.session_cookie_name
    token = request.cookies.get(cookie_name, "")
    try:
        auth.service.change_password(
            token,
            body.current_password.get_secret_value(),
            body.new_password.get_secret_value(),
        )
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=401,
            detail=error_detail("invalid_credentials", "현재 비밀번호가 올바르지 않습니다."),
        ) from None
    except PasswordPolicyError as exc:
        raise HTTPException(
            status_code=422, detail=error_detail("password_policy", str(exc))
        ) from None
    return Response(status_code=204)
