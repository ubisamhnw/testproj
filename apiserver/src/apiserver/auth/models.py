from dataclasses import dataclass
from typing import Literal

Role = Literal["admin", "user"]
ROLES: tuple[str, ...] = ("admin", "user")


@dataclass(frozen=True)
class User:
    id: int
    username: str
    password_hash: str
    role: Role
    is_active: bool
    must_change_password: bool
    failed_attempts: int
    locked_until: int | None
    created_at: int


@dataclass(frozen=True)
class Session:
    token_hash: str
    user_id: int
    created_at: int
    last_seen_at: int
