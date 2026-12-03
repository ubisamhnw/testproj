import sqlite3
from typing import cast

from apiserver.auth.db import Database
from apiserver.auth.models import ROLES, Role, Session, User


class DuplicateUsernameError(Exception):
    """같은 username(대소문자 무시)이 이미 있다."""


def _to_user(row: sqlite3.Row) -> User:
    return User(
        id=row["id"],
        username=row["username"],
        password_hash=row["password_hash"],
        role=cast(Role, row["role"]),
        is_active=bool(row["is_active"]),
        must_change_password=bool(row["must_change_password"]),
        failed_attempts=row["failed_attempts"],
        locked_until=row["locked_until"],
        created_at=row["created_at"],
    )


class UserRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def create(
        self,
        username: str,
        password_hash: str,
        role: str,
        *,
        must_change_password: bool,
        now: int,
    ) -> User:
        if role not in ROLES:
            raise ValueError(f"알 수 없는 역할: {role}")
        try:
            cursor = self._db.execute(
                "INSERT INTO users (username, password_hash, role, must_change_password, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (username, password_hash, role, int(must_change_password), now),
            )
        except sqlite3.IntegrityError as exc:
            if "username" in str(exc).lower():
                raise DuplicateUsernameError(username) from exc
            raise
        user = self.get_by_id(cursor.lastrowid)
        assert user is not None
        return user

    def get_by_id(self, user_id: int) -> User | None:
        row = self._db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
        return _to_user(row) if row else None

    def get_by_username(self, username: str) -> User | None:
        row = self._db.query_one("SELECT * FROM users WHERE username = ?", (username,))
        return _to_user(row) if row else None

    def list_all(self) -> list[User]:
        rows = self._db.query_all("SELECT * FROM users ORDER BY id")
        return [_to_user(row) for row in rows]

    def count_admins(self) -> int:
        row = self._db.query_one("SELECT COUNT(*) AS n FROM users WHERE role = 'admin'")
        return int(row["n"])

    def count_active_admins(self) -> int:
        row = self._db.query_one(
            "SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND is_active = 1"
        )
        return int(row["n"])

    def set_active(self, user_id: int, active: bool) -> None:
        self._db.execute("UPDATE users SET is_active = ? WHERE id = ?", (int(active), user_id))

    def set_password(self, user_id: int, password_hash: str, *, must_change: bool) -> None:
        self._db.execute(
            "UPDATE users SET password_hash = ?, must_change_password = ?,"
            " failed_attempts = 0, locked_until = NULL WHERE id = ?",
            (password_hash, int(must_change), user_id),
        )

    def update_password_hash(self, user_id: int, password_hash: str) -> None:
        """재해시처럼 비밀번호 값은 그대로이고 해시 파라미터만 바뀔 때."""
        self._db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id)
        )

    def record_failure(self, user_id: int, *, locked_until: int | None) -> None:
        self._db.execute(
            "UPDATE users SET failed_attempts = failed_attempts + 1,"
            " locked_until = COALESCE(?, locked_until) WHERE id = ?",
            (locked_until, user_id),
        )

    def reset_failures(self, user_id: int) -> None:
        self._db.execute(
            "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?", (user_id,)
        )


class SessionRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self, token_hash: str, user_id: int, *, now: int) -> None:
        self._db.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, last_seen_at)"
            " VALUES (?, ?, ?, ?)",
            (token_hash, user_id, now, now),
        )

    def get(self, token_hash: str) -> Session | None:
        row = self._db.query_one("SELECT * FROM sessions WHERE token_hash = ?", (token_hash,))
        if row is None:
            return None
        return Session(
            token_hash=row["token_hash"],
            user_id=row["user_id"],
            created_at=row["created_at"],
            last_seen_at=row["last_seen_at"],
        )

    def touch(self, token_hash: str, *, now: int) -> None:
        self._db.execute(
            "UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?", (now, token_hash)
        )

    def delete(self, token_hash: str) -> None:
        self._db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def delete_for_user(self, user_id: int, *, except_token_hash: str | None = None) -> None:
        if except_token_hash is None:
            self._db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        else:
            self._db.execute(
                "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                (user_id, except_token_hash),
            )
