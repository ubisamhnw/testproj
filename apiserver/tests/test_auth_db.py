import sqlite3

import pytest

from apiserver.auth.db import SCHEMA_VERSION, Database
from apiserver.auth.repository import (
    DuplicateUsernameError,
    SessionRepository,
    UserRepository,
)


@pytest.fixture
def db():
    database = Database(":memory:")
    yield database
    database.close()


def test_schema_is_created_and_version_is_set(db):
    assert db.schema_version() == SCHEMA_VERSION == 2


def test_opening_an_existing_database_does_not_recreate_the_schema(tmp_path):
    path = str(tmp_path / "app.db")

    first = Database(path)
    users = UserRepository(first)
    users.create("alice", "hash", "user", must_change_password=False, now=1)
    first.close()

    second = Database(path)
    try:
        assert second.schema_version() == SCHEMA_VERSION
        assert UserRepository(second).get_by_username("alice") is not None
    finally:
        second.close()


def test_username_is_unique_ignoring_case(db):
    users = UserRepository(db)
    users.create("alice", "hash", "user", must_change_password=False, now=1)

    with pytest.raises(DuplicateUsernameError):
        users.create("Alice", "hash", "user", must_change_password=False, now=2)


def test_lookup_ignores_case(db):
    users = UserRepository(db)
    users.create("Alice", "hash", "user", must_change_password=False, now=1)

    found = users.get_by_username("aLiCe")

    assert found is not None
    assert found.username == "Alice"


def test_role_must_be_admin_or_user(db):
    users = UserRepository(db)

    with pytest.raises((ValueError, sqlite3.IntegrityError)):
        users.create("bob", "hash", "superuser", must_change_password=False, now=1)


def test_deleting_a_user_removes_the_sessions(db):
    users = UserRepository(db)
    sessions = SessionRepository(db)
    user = users.create("alice", "hash", "user", must_change_password=False, now=1)
    sessions.create("token-hash", user.id, now=1)

    db.execute("DELETE FROM users WHERE id = ?", (user.id,))

    assert sessions.get("token-hash") is None


def test_session_is_stored_by_token_hash_only(db):
    users = UserRepository(db)
    sessions = SessionRepository(db)
    user = users.create("alice", "hash", "user", must_change_password=False, now=1)
    sessions.create("hashed-token-value", user.id, now=1)

    rows = db.query_all("SELECT * FROM sessions")

    assert len(rows) == 1
    assert rows[0]["token_hash"] == "hashed-token-value"
    assert set(rows[0].keys()) == {"token_hash", "user_id", "created_at", "last_seen_at"}


def test_file_database_keeps_data_after_reopening(tmp_path):
    path = str(tmp_path / "persist.db")

    first = Database(path)
    UserRepository(first).create("alice", "hash", "admin", must_change_password=True, now=5)
    first.close()

    second = Database(path)
    try:
        user = UserRepository(second).get_by_username("alice")
        assert user is not None
        assert user.role == "admin"
        assert user.must_change_password is True
    finally:
        second.close()


def test_parent_directory_is_created_for_a_file_database(tmp_path):
    path = tmp_path / "nested" / "dir" / "app.db"

    database = Database(str(path))
    database.close()

    assert path.exists()


def test_count_admins_counts_inactive_admins_too(db):
    users = UserRepository(db)
    admin = users.create("root", "hash", "admin", must_change_password=False, now=1)
    users.set_active(admin.id, False)

    assert users.count_admins() == 1
    assert users.count_active_admins() == 0
