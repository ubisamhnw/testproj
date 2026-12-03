import sqlite3

import pytest

from apiserver.auth.db import SCHEMA_VERSION, Database
from apiserver.auth.repository import UserRepository
from apiserver.llm.repository import LLMSettingsRepository

CIPHERTEXT = b"gAAAAAB-unique-ciphertext-marker-0123456789"


@pytest.fixture
def db():
    database = Database(":memory:")
    yield database
    database.close()


def make_user(db, name="alice"):
    return UserRepository(db).create(name, "hash", "user", must_change_password=False, now=1)


def save(repo, user_id, **overrides):
    values = dict(
        provider="openai",
        model="gpt-test",
        api_key_enc=CIPHERTEXT,
        api_key_last4="abcd",
        base_url=None,
        now=10,
    )
    values.update(overrides)
    repo.save(user_id, **values)


def test_new_database_is_schema_version_2_with_settings_table(db):
    assert db.schema_version() == SCHEMA_VERSION == 2
    tables = {row["name"] for row in db.query_all("SELECT name FROM sqlite_master")}
    assert "user_llm_settings" in tables


def test_version_1_database_is_upgraded_and_keeps_existing_data(tmp_path):
    path = str(tmp_path / "old.db")
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('admin', 'user')),
            is_active INTEGER NOT NULL DEFAULT 1,
            must_change_password INTEGER NOT NULL DEFAULT 0,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until INTEGER,
            created_at INTEGER NOT NULL
        );
        CREATE TABLE sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at INTEGER NOT NULL,
            last_seen_at INTEGER NOT NULL
        );
        CREATE INDEX idx_sessions_user_id ON sessions(user_id);
        INSERT INTO users (username, password_hash, role, created_at)
            VALUES ('alice', 'hash', 'user', 1);
        INSERT INTO sessions VALUES ('token-hash', 1, 1, 1);
        PRAGMA user_version = 1;
        """
    )
    connection.commit()
    connection.close()

    upgraded = Database(path)
    try:
        assert upgraded.schema_version() == 2
        assert UserRepository(upgraded).get_by_username("alice") is not None
        assert upgraded.query_one("SELECT token_hash FROM sessions")["token_hash"] == "token-hash"
        assert upgraded.query_all("SELECT * FROM user_llm_settings") == []
    finally:
        upgraded.close()


def test_reopening_a_version_2_database_is_fine(tmp_path):
    path = str(tmp_path / "app.db")
    first = Database(path)
    user = make_user(first)
    save(LLMSettingsRepository(first), user.id)
    first.close()

    second = Database(path)
    try:
        assert second.schema_version() == 2
        assert LLMSettingsRepository(second).get(user.id) is not None
    finally:
        second.close()


def test_one_row_per_user_and_save_overwrites(db):
    repo = LLMSettingsRepository(db)
    user = make_user(db)

    save(repo, user.id, model="first")
    save(repo, user.id, model="second", provider="openrouter")

    stored = repo.get(user.id)
    assert stored.provider == "openrouter"
    assert stored.model == "second"
    assert db.query_one("SELECT COUNT(*) AS n FROM user_llm_settings")["n"] == 1


def test_get_returns_none_when_not_configured(db):
    user = make_user(db)

    assert LLMSettingsRepository(db).get(user.id) is None


def test_saved_values_round_trip(db):
    repo = LLMSettingsRepository(db)
    user = make_user(db)

    save(
        repo,
        user.id,
        provider="custom",
        model="llama3",
        api_key_enc=None,
        api_key_last4=None,
        base_url="http://10.1.2.3:11434/v1",
        now=77,
    )

    stored = repo.get(user.id)
    assert (stored.provider, stored.model) == ("custom", "llama3")
    assert stored.api_key_enc is None
    assert stored.api_key_last4 is None
    assert stored.base_url == "http://10.1.2.3:11434/v1"
    assert stored.updated_at == 77


def test_deleting_the_user_removes_the_settings(db):
    repo = LLMSettingsRepository(db)
    user = make_user(db)
    save(repo, user.id)

    db.execute("DELETE FROM users WHERE id = ?", (user.id,))

    assert repo.get(user.id) is None


def test_settings_are_per_user(db):
    repo = LLMSettingsRepository(db)
    alice = make_user(db, "alice")
    bob = make_user(db, "bob")

    save(repo, alice.id, model="alice-model")

    assert repo.get(bob.id) is None
    assert repo.get(alice.id).model == "alice-model"


def test_delete_removes_the_row_and_reports_whether_it_existed(db):
    repo = LLMSettingsRepository(db)
    user = make_user(db)
    save(repo, user.id)

    assert repo.delete(user.id) is True
    assert repo.get(user.id) is None
    assert repo.delete(user.id) is False


def test_delete_leaves_no_ciphertext_in_the_database_file(tmp_path):
    path = tmp_path / "app.db"
    database = Database(str(path))
    repo = LLMSettingsRepository(database)
    user = make_user(database)
    save(repo, user.id)
    assert repo.delete(user.id) is True
    database.close()

    raw = b"".join(
        candidate.read_bytes()
        for candidate in tmp_path.iterdir()
        if candidate.name.startswith("app.db")
    )
    assert CIPHERTEXT not in raw
