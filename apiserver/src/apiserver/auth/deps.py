from typing import Annotated, Any
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyCookie

from apiserver.auth.container import AuthContainer
from apiserver.auth.service import AuthContext, InvalidSessionError

STATE_CHANGING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

# OpenAPI 계약에 인증 방식(세션 쿠키)을 기록하기 위한 선언이다. 계약은 환경에 영향받지 않아야 하므로
# 이름은 고정 기본값(`session`)으로 선언한다. 실제 쿠키 읽기와 401 처리는 get_current_context 가 설정값으로 한다.
CONTRACT_COOKIE_NAME = "session"
session_cookie_scheme = APIKeyCookie(
    name=CONTRACT_COOKIE_NAME,
    scheme_name="SessionCookie",
    description="로그인으로 받은 세션 쿠키(HttpOnly)",
    auto_error=False,
)


def error_detail(code: str, message: str) -> dict[str, Any]:
    return {"code": code, "message": message}


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail=error_detail("unauthorized", "로그인이 필요합니다."),
    )


def forbidden(code: str = "forbidden", message: str = "권한이 없습니다.") -> HTTPException:
    return HTTPException(status_code=403, detail=error_detail(code, message))


def get_auth(request: Request) -> AuthContainer:
    return request.app.state.auth


def _origin_of(value: str) -> str:
    parts = urlsplit(value)
    return f"{parts.scheme}://{parts.netloc}".lower()


def check_origin(request: Request) -> None:
    """상태를 바꾸는 요청의 Origin 이 허용 목록에 있는지 본다.

    Origin 헤더가 없는 요청(curl, 테스트 클라이언트)은 브라우저의 CSRF 위협 모델에 해당하지 않아 통과시킨다.
    """
    if request.method not in STATE_CHANGING_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is None:
        return
    allowed = {_origin_of(item) for item in request.app.state.settings.allowed_origins}
    if _origin_of(origin) not in allowed:
        raise forbidden("origin_not_allowed", "허용되지 않은 출처의 요청입니다.")


def get_current_context(
    request: Request,
    auth: Annotated[AuthContainer, Depends(get_auth)],
    _declared: Annotated[str | None, Depends(session_cookie_scheme)] = None,
) -> AuthContext:
    cookie_name = request.app.state.settings.session_cookie_name
    token = request.cookies.get(cookie_name)
    if not token:
        raise unauthorized()
    try:
        return auth.service.authenticate(token)
    except InvalidSessionError:
        raise unauthorized() from None


def require_password_changed(
    context: Annotated[AuthContext, Depends(get_current_context)],
) -> AuthContext:
    if context.user.must_change_password:
        raise forbidden("password_change_required", "비밀번호를 먼저 변경해야 합니다.")
    return context


def require_admin(
    context: Annotated[AuthContext, Depends(require_password_changed)],
) -> AuthContext:
    if context.user.role != "admin":
        raise forbidden()
    return context
