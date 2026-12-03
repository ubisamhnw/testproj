"""`user_llm_settings` 테이블의 SQL. sqlite3 는 db.py, auth/repository.py, 이 파일에서만 쓴다."""

import sqlite3
from dataclasses import dataclass, field

from apiserver.auth.db import Database


@dataclass(frozen=True)
class StoredLLMSettings:
    user_id: int
    provider: str
    model: str
    # 암호문. repr 에 나오지 않게 한다.
    api_key_enc: bytes | None = field(repr=False)
    api_key_last4: str | None
    base_url: str | None
    updated_at: int


def _to_settings(row: sqlite3.Row) -> StoredLLMSettings:
    enc = row["api_key_enc"]
    return StoredLLMSettings(
        user_id=row["user_id"],
        provider=row["provider"],
        model=row["model"],
        api_key_enc=bytes(enc) if enc is not None else None,
        api_key_last4=row["api_key_last4"],
        base_url=row["base_url"],
        updated_at=row["updated_at"],
    )


class LLMSettingsRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, user_id: int) -> StoredLLMSettings | None:
        row = self._db.query_one("SELECT * FROM user_llm_settings WHERE user_id = ?", (user_id,))
        return _to_settings(row) if row else None

    def save(
        self,
        user_id: int,
        *,
        provider: str,
        model: str,
        api_key_enc: bytes | None,
        api_key_last4: str | None,
        base_url: str | None,
        now: int,
    ) -> None:
        """사용자당 한 행. 같은 사용자의 저장은 덮어쓴다."""
        self._db.execute(
            "INSERT INTO user_llm_settings"
            " (user_id, provider, model, api_key_enc, api_key_last4, base_url, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET"
            " provider = excluded.provider, model = excluded.model,"
            " api_key_enc = excluded.api_key_enc, api_key_last4 = excluded.api_key_last4,"
            " base_url = excluded.base_url, updated_at = excluded.updated_at",
            (user_id, provider, model, api_key_enc, api_key_last4, base_url, now),
        )

    def delete(self, user_id: int) -> bool:
        cursor = self._db.execute("DELETE FROM user_llm_settings WHERE user_id = ?", (user_id,))
        return cursor.rowcount > 0
