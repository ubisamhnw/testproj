import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 2

_SCHEMA_V1 = """
CREATE TABLE users (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    username             TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password_hash        TEXT    NOT NULL,
    role                 TEXT    NOT NULL CHECK (role IN ('admin', 'user')),
    is_active            INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    failed_attempts      INTEGER NOT NULL DEFAULT 0,
    locked_until         INTEGER,
    created_at           INTEGER NOT NULL
);

CREATE TABLE sessions (
    token_hash   TEXT    PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at   INTEGER NOT NULL,
    last_seen_at INTEGER NOT NULL
);

CREATE INDEX idx_sessions_user_id ON sessions(user_id);
"""

_SCHEMA_V2 = """
CREATE TABLE user_llm_settings (
    user_id       INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    provider      TEXT    NOT NULL,
    model         TEXT    NOT NULL,
    api_key_enc   BLOB,
    api_key_last4 TEXT,
    base_url      TEXT,
    updated_at    INTEGER NOT NULL
);
"""

# 버전별 마이그레이션 스크립트. 새 DB 는 모두 순서대로 실행하고, 기존 DB 는 현재 버전 다음부터 실행한다.
_MIGRATIONS = {1: _SCHEMA_V1, 2: _SCHEMA_V2}


class Database:
    """sqlite3 연결과 스키마만 아는 계층. SQL 문은 repository.py 에 둔다.

    연결 하나를 잠금으로 보호해 여러 스레드(FastAPI 스레드풀)에서 안전하게 쓴다.
    ``:memory:`` DB 는 연결마다 따로 만들어지므로 연결 하나를 공유해야 한다.
    """

    def __init__(self, path: str) -> None:
        self._path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self._connection = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        # 삭제한 행(암호화된 API 키 등)의 바이트를 파일에 남기지 않고 0으로 덮어쓴다.
        self._connection.execute("PRAGMA secure_delete = ON")
        if path != ":memory:":
            self._connection.execute("PRAGMA journal_mode = WAL")
        self._migrate()

    def _migrate(self) -> None:
        with self._lock:
            version = self.schema_version()
            if version >= SCHEMA_VERSION:
                return
            pending = "\n".join(_MIGRATIONS[v] for v in range(version + 1, SCHEMA_VERSION + 1))
            # executescript 는 암묵적으로 COMMIT 하므로 스키마와 버전을 한 트랜잭션으로 실행한다.
            # 중간에 실패하면 ROLLBACK 해 DB 가 어정쩡한 상태로 남지 않게 한다.
            try:
                self._connection.executescript(
                    f"BEGIN;\n{pending}\nPRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
                )
            except BaseException:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise

    def schema_version(self) -> int:
        with self._lock:
            return int(self._connection.execute("PRAGMA user_version").fetchone()[0])

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
            else:
                self._connection.execute("COMMIT")

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._connection.execute(sql, params)

    def query_one(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._connection.execute(sql, params).fetchone()

    def query_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._connection.execute(sql, params).fetchall()

    def close(self) -> None:
        with self._lock:
            self._connection.close()
