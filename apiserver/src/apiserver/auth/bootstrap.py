import logging
import time

from apiserver.auth.container import AuthContainer
from apiserver.auth.passwords import MIN_PASSWORD_LENGTH, PasswordPolicyError, validate_password_policy
from apiserver.core.config import Settings

logger = logging.getLogger(__name__)


def bootstrap_admin(settings: Settings, auth: AuthContainer) -> None:
    """관리자가 하나도 없을 때만 환경변수로 첫 관리자를 만든다.

    관리자가 한 명이라도 있으면(비활성 포함) 환경변수는 무시한다. 그렇지 않으면
    `.env` 의 비밀번호가 영원히 유효한 뒷문이 된다. 잘못된 값이면 기동을 중단한다.
    """
    if auth.users.count_admins() > 0:
        return

    username = settings.admin_username
    password = settings.admin_password.get_secret_value() if settings.admin_password else None

    missing = [
        name
        for name, value in (("ADMIN_USERNAME", username), ("ADMIN_PASSWORD", password))
        if not value
    ]
    if missing:
        raise ValueError(
            "관리자 계정이 없습니다. 첫 관리자를 만들려면 "
            f"{', '.join(missing)} 환경변수가 필요합니다. "
            f"(ADMIN_USERNAME 과 ADMIN_PASSWORD 를 모두 설정하세요. 비밀번호는 {MIN_PASSWORD_LENGTH}자 이상)"
        )

    assert username is not None and password is not None
    try:
        validate_password_policy(password)
    except PasswordPolicyError:
        # 비밀번호 값은 오류 메시지에 넣지 않는다.
        raise ValueError(
            f"ADMIN_PASSWORD 는 {MIN_PASSWORD_LENGTH}자 이상이어야 합니다."
        ) from None

    auth.users.create(
        username,
        auth.passwords.hash(password),
        "admin",
        must_change_password=True,
        now=int(time.time()),
    )
    logger.info("첫 관리자 계정을 만들었습니다: %s (첫 로그인 때 비밀번호를 바꿔야 합니다)", username)
