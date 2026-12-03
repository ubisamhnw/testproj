from dataclasses import dataclass

from apiserver.auth.db import Database
from apiserver.auth.passwords import PasswordService
from apiserver.auth.repository import SessionRepository, UserRepository
from apiserver.auth.service import AuthService
from apiserver.core.config import Settings


@dataclass
class AuthContainer:
    """인증에 필요한 객체를 한곳에 묶는다. app.state.auth 에 둔다."""

    db: Database
    users: UserRepository
    sessions: SessionRepository
    passwords: PasswordService
    service: AuthService


def build_auth_container(settings: Settings) -> AuthContainer:
    db = Database(settings.database_path)
    users = UserRepository(db)
    sessions = SessionRepository(db)
    passwords = PasswordService(
        time_cost=settings.password_hash_time_cost,
        memory_kib=settings.password_hash_memory_kib,
    )
    service = AuthService(
        users=users,
        sessions=sessions,
        passwords=passwords,
        idle_seconds=settings.session_idle_minutes * 60,
        max_attempts=settings.login_max_attempts,
        lock_seconds=settings.login_lock_minutes * 60,
    )
    return AuthContainer(
        db=db, users=users, sessions=sessions, passwords=passwords, service=service
    )
