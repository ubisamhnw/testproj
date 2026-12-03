import time
from collections.abc import Callable

from apiserver.auth.models import ROLES, User
from apiserver.auth.passwords import PasswordService, validate_password_policy
from apiserver.auth.repository import DuplicateUsernameError, SessionRepository, UserRepository


class UserNotFoundError(Exception):
    pass


class CannotDeactivateError(Exception):
    """자기 자신이거나 마지막 활성 관리자라서 비활성화할 수 없다."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class AdminService:
    """관리자의 계정 생성, 비활성화, 비밀번호 초기화 규칙."""

    def __init__(
        self,
        users: UserRepository,
        sessions: SessionRepository,
        passwords: PasswordService,
        clock: Callable[[], int] | None = None,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._passwords = passwords
        self._clock = clock or (lambda: int(time.time()))

    def list_users(self) -> list[User]:
        return self._users.list_all()

    def create_user(self, username: str, password: str, role: str) -> User:
        if role not in ROLES:
            raise ValueError(f"알 수 없는 역할: {role}")
        validate_password_policy(password)
        # DuplicateUsernameError 는 호출한 쪽이 409 로 바꾼다.
        return self._users.create(
            username.strip(),
            self._passwords.hash(password),
            role,
            must_change_password=True,
            now=self._clock(),
        )

    def set_active(self, actor_id: int, user_id: int, active: bool) -> User:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise UserNotFoundError(user_id)

        if not active:
            if user.id == actor_id:
                raise CannotDeactivateError("자기 자신은 비활성화할 수 없습니다.")
            if (
                user.role == "admin"
                and user.is_active
                and self._users.count_active_admins() <= 1
            ):
                raise CannotDeactivateError("마지막 활성 관리자는 비활성화할 수 없습니다.")

        self._users.set_active(user.id, active)
        if not active:
            self._sessions.delete_for_user(user.id)
        updated = self._users.get_by_id(user.id)
        assert updated is not None
        return updated

    def reset_password(self, user_id: int, new_password: str) -> User:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise UserNotFoundError(user_id)

        validate_password_policy(new_password)
        # set_password 가 실패 잠금도 함께 푼다.
        self._users.set_password(user.id, self._passwords.hash(new_password), must_change=True)
        self._sessions.delete_for_user(user.id)
        updated = self._users.get_by_id(user.id)
        assert updated is not None
        return updated


__all__ = [
    "AdminService",
    "CannotDeactivateError",
    "DuplicateUsernameError",
    "UserNotFoundError",
]
