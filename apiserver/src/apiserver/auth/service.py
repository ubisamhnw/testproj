import hashlib
import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

from apiserver.auth.models import User
from apiserver.auth.passwords import PasswordService, validate_password_policy
from apiserver.auth.repository import SessionRepository, UserRepository

logger = logging.getLogger(__name__)

# 같은 세션을 이 시간(초) 안에 다시 확인할 때는 last_seen_at 갱신을 건너뛰어 쓰기를 줄인다.
TOUCH_INTERVAL_SECONDS = 60


class InvalidCredentialsError(Exception):
    """아이디나 비밀번호가 틀림. 어느 쪽이 틀렸는지 구분하지 않는다."""

    def __init__(self) -> None:
        super().__init__("아이디 또는 비밀번호가 올바르지 않습니다.")


class AccountLockedError(Exception):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("로그인 시도가 너무 많아 계정이 잠겼습니다.")
        self.retry_after_seconds = retry_after_seconds


class InvalidSessionError(Exception):
    """세션이 없거나, 만료됐거나, 사용자가 비활성이다."""


@dataclass(frozen=True)
class LoginResult:
    token: str
    user: User


@dataclass(frozen=True)
class AuthContext:
    user: User
    token_hash: str


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AuthService:
    """로그인, 잠금, 세션, 비밀번호 변경 규칙. 시간은 주입받아 테스트에서 고정할 수 있다."""

    def __init__(
        self,
        users: UserRepository,
        sessions: SessionRepository,
        passwords: PasswordService,
        *,
        clock: Callable[[], int] | None = None,
        idle_seconds: int,
        max_attempts: int,
        lock_seconds: int,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._passwords = passwords
        self._clock = clock or (lambda: int(time.time()))
        self._idle_seconds = idle_seconds
        self._max_attempts = max_attempts
        self._lock_seconds = lock_seconds

    @property
    def passwords(self) -> PasswordService:
        return self._passwords

    def login(self, username: str, password: str) -> LoginResult:
        now = self._clock()
        user = self._users.get_by_username(username.strip())

        if user is None or not user.is_active:
            # 계정이 없거나 비활성이어도 같은 비용의 검증을 해서 응답 시간 차이를 줄인다.
            self._passwords.verify_dummy(password)
            logger.info("login failed (username=%s)", username)
            raise InvalidCredentialsError()

        if user.locked_until is not None and user.locked_until > now:
            # 잠겨 있는 동안에는 비밀번호를 검증하지 않는다.
            raise AccountLockedError(user.locked_until - now)

        if not self._passwords.verify(user.password_hash, password):
            self._record_failure(user, now)
            logger.info("login failed (username=%s)", user.username)
            raise InvalidCredentialsError()

        self._users.reset_failures(user.id)
        if self._passwords.needs_rehash(user.password_hash):
            self._users.update_password_hash(user.id, self._passwords.hash(password))

        token = secrets.token_urlsafe(32)
        self._sessions.create(hash_token(token), user.id, now=now)
        fresh = self._users.get_by_id(user.id)
        assert fresh is not None
        return LoginResult(token=token, user=fresh)

    def _record_failure(self, user: User, now: int) -> None:
        locked_until = None
        if user.failed_attempts + 1 >= self._max_attempts:
            locked_until = now + self._lock_seconds
        self._users.record_failure(user.id, locked_until=locked_until)

    def authenticate(self, token: str) -> AuthContext:
        now = self._clock()
        token_hash = hash_token(token)
        session = self._sessions.get(token_hash)
        if session is None:
            raise InvalidSessionError()

        if now - session.last_seen_at > self._idle_seconds:
            self._sessions.delete(token_hash)
            raise InvalidSessionError()

        user = self._users.get_by_id(session.user_id)
        if user is None or not user.is_active:
            self._sessions.delete(token_hash)
            raise InvalidSessionError()

        if now - session.last_seen_at >= TOUCH_INTERVAL_SECONDS:
            self._sessions.touch(token_hash, now=now)
        return AuthContext(user=user, token_hash=token_hash)

    def logout(self, token: str) -> None:
        self._sessions.delete(hash_token(token))

    def change_password(self, token: str, current_password: str, new_password: str) -> None:
        context = self.authenticate(token)
        if not self._passwords.verify(context.user.password_hash, current_password):
            raise InvalidCredentialsError()

        validate_password_policy(new_password)
        self._users.set_password(
            context.user.id, self._passwords.hash(new_password), must_change=False
        )
        self._sessions.delete_for_user(context.user.id, except_token_hash=context.token_hash)

    def revoke_sessions(self, user_id: int) -> None:
        self._sessions.delete_for_user(user_id)
