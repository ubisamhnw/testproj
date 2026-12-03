from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, SecretStr

from apiserver.auth.admin_service import (
    AdminService,
    CannotDeactivateError,
    DuplicateUsernameError,
    UserNotFoundError,
)
from apiserver.auth.container import AuthContainer
from apiserver.auth.deps import check_origin, error_detail, get_auth, require_admin
from apiserver.auth.models import User
from apiserver.auth.passwords import PasswordPolicyError
from apiserver.auth.service import AuthContext

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(check_origin), Depends(require_admin)],
    responses={
        401: {"description": "로그인이 필요하거나 세션이 만료됨"},
        403: {"description": "관리자 권한이 없거나 비밀번호 변경이 필요함"},
    },
)


class UserResponse(BaseModel):
    id: int
    username: str
    role: Literal["admin", "user"]
    is_active: bool
    must_change_password: bool

    @classmethod
    def from_user(cls, user: User) -> "UserResponse":
        return cls(
            id=user.id,
            username=user.username,
            role=user.role,
            is_active=user.is_active,
            must_change_password=user.must_change_password,
        )


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64, description="아이디(대소문자 구분 없이 유일)")
    password: SecretStr = Field(max_length=1024, description="임시 비밀번호(8자 이상)")
    role: Literal["admin", "user"]


class SetActiveRequest(BaseModel):
    active: bool


class ResetPasswordRequest(BaseModel):
    password: SecretStr = Field(max_length=1024, description="새 임시 비밀번호(8자 이상)")


def get_admin_service(auth: Annotated[AuthContainer, Depends(get_auth)]) -> AdminService:
    return AdminService(auth.users, auth.sessions, auth.passwords)


AdminDep = Annotated[AdminService, Depends(get_admin_service)]
ActorDep = Annotated[AuthContext, Depends(require_admin)]


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=404, detail=error_detail("user_not_found", "계정을 찾을 수 없습니다.")
    )


@router.get(
    "/users",
    operation_id="list_users",
    response_model=list[UserResponse],
    summary="모든 계정을 조회한다",
)
def list_users(service: AdminDep) -> list[UserResponse]:
    return [UserResponse.from_user(user) for user in service.list_users()]


@router.post(
    "/users",
    operation_id="create_user",
    response_model=UserResponse,
    status_code=201,
    summary="계정을 만든다 (비밀번호 변경이 필요한 상태로 생성됨)",
    responses={
        409: {"description": "이미 있는 아이디"},
        422: {"description": "입력이 올바르지 않음(비밀번호 8자 미만, 알 수 없는 역할 등)"},
    },
)
def create_user(body: CreateUserRequest, service: AdminDep) -> UserResponse:
    try:
        user = service.create_user(body.username, body.password.get_secret_value(), body.role)
    except DuplicateUsernameError:
        raise HTTPException(
            status_code=409,
            detail=error_detail("username_taken", "이미 사용 중인 아이디입니다."),
        ) from None
    except PasswordPolicyError as exc:
        raise HTTPException(
            status_code=422, detail=error_detail("password_policy", str(exc))
        ) from None
    return UserResponse.from_user(user)


@router.post(
    "/users/{user_id}/active",
    operation_id="set_user_active",
    response_model=UserResponse,
    summary="계정을 비활성화하거나 다시 활성화한다",
    responses={
        404: {"description": "계정이 없음"},
        409: {"description": "자기 자신 또는 마지막 활성 관리자는 비활성화할 수 없음"},
    },
)
def set_user_active(
    user_id: int, body: SetActiveRequest, service: AdminDep, actor: ActorDep
) -> UserResponse:
    try:
        user = service.set_active(actor.user.id, user_id, body.active)
    except UserNotFoundError:
        raise _not_found() from None
    except CannotDeactivateError as exc:
        raise HTTPException(
            status_code=409, detail=error_detail("cannot_deactivate", exc.reason)
        ) from None
    return UserResponse.from_user(user)


@router.post(
    "/users/{user_id}/password",
    operation_id="reset_user_password",
    response_model=UserResponse,
    summary="비밀번호를 임시 비밀번호로 초기화한다",
    responses={
        404: {"description": "계정이 없음"},
        422: {"description": "새 비밀번호가 정책(8자 이상)을 만족하지 않음"},
    },
)
def reset_user_password(
    user_id: int, body: ResetPasswordRequest, service: AdminDep
) -> UserResponse:
    try:
        user = service.reset_password(user_id, body.password.get_secret_value())
    except UserNotFoundError:
        raise _not_found() from None
    except PasswordPolicyError as exc:
        raise HTTPException(
            status_code=422, detail=error_detail("password_policy", str(exc))
        ) from None
    return UserResponse.from_user(user)
