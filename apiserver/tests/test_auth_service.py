import pytest

from apiserver.auth.db import Database
from apiserver.auth.passwords import PasswordPolicyError, PasswordService
from apiserver.auth.repository import SessionRepository, UserRepository
from apiserver.auth.service import (
    AccountLockedError,
    AuthService,
    InvalidCredentialsError,
    InvalidSessionError,
)

PASSWORD = "correct-password"


class FakeClock:
    def __init__(self, now: int = 1_000_000) -> None:
        self.now = now

    def __call__(self) -> int:
        return self.now

    def advance(self, seconds: int) -> None:
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def parts(clock):
    db = Database(":memory:")
    passwords = PasswordService(time_cost=1, memory_kib=32)
    users = UserRepository(db)
    sessions = SessionRepository(db)
    service = AuthService(
        users=users,
        sessions=sessions,
        passwords=passwords,
        clock=clock,
        idle_seconds=8 * 3600,
        max_attempts=5,
        lock_seconds=15 * 60,
    )
    yield service, users, sessions, passwords, db
    db.close()


def make_user(parts, username="alice", role="user", must_change=False, active=True):
    service, users, _, passwords, _ = parts
    user = users.create(
        username, passwords.hash(PASSWORD), role, must_change_password=must_change, now=1
    )
    if not active:
        users.set_active(user.id, False)
    return user


def test_login_creates_a_session_and_stores_only_the_token_hash(parts):
    service, _, _, _, db = parts
    make_user(parts)

    result = service.login("alice", PASSWORD)

    assert result.token
    stored = [row["token_hash"] for row in db.query_all("SELECT token_hash FROM sessions")]
    assert len(stored) == 1
    assert result.token not in stored
    assert result.user.username == "alice"


def test_wrong_password_and_unknown_user_raise_the_same_error(parts):
    service = parts[0]
    make_user(parts)

    with pytest.raises(InvalidCredentialsError) as wrong_password:
        service.login("alice", "wrong-password")
    with pytest.raises(InvalidCredentialsError) as unknown_user:
        service.login("nobody", PASSWORD)

    assert str(wrong_password.value) == str(unknown_user.value)


def test_five_consecutive_failures_lock_the_account_even_for_the_right_password(parts):
    service = parts[0]
    make_user(parts)

    for _ in range(5):
        with pytest.raises(InvalidCredentialsError):
            service.login("alice", "wrong-password")

    with pytest.raises(AccountLockedError) as locked:
        service.login("alice", PASSWORD)

    assert locked.value.retry_after_seconds > 0


def test_a_success_resets_the_failure_counter(parts):
    service = parts[0]
    make_user(parts)

    for _ in range(4):
        with pytest.raises(InvalidCredentialsError):
            service.login("alice", "wrong-password")
    service.login("alice", PASSWORD)
    for _ in range(4):
        with pytest.raises(InvalidCredentialsError):
            service.login("alice", "wrong-password")

    # 4번 실패했으므로 아직 잠기지 않아 올바른 비밀번호로 로그인된다.
    assert service.login("alice", PASSWORD).token


def test_lock_expires_after_the_lock_time(parts, clock):
    service = parts[0]
    make_user(parts)
    for _ in range(5):
        with pytest.raises(InvalidCredentialsError):
            service.login("alice", "wrong-password")

    clock.advance(15 * 60 + 1)

    assert service.login("alice", PASSWORD).token


def test_a_locked_account_does_not_verify_the_password(parts):
    service = parts[0]
    make_user(parts)
    for _ in range(5):
        with pytest.raises(InvalidCredentialsError):
            service.login("alice", "wrong-password")

    with pytest.raises(AccountLockedError):
        service.login("alice", "wrong-password")


def test_session_expires_after_the_idle_time_and_activity_extends_it(parts, clock):
    service = parts[0]
    make_user(parts)
    token = service.login("alice", PASSWORD).token

    clock.advance(7 * 3600)
    assert service.authenticate(token).user.username == "alice"

    clock.advance(7 * 3600)  # 마지막 활동으로부터 7시간이므로 아직 유효
    assert service.authenticate(token).user.username == "alice"

    clock.advance(8 * 3600 + 1)
    with pytest.raises(InvalidSessionError):
        service.authenticate(token)


def test_logout_removes_the_session(parts):
    service = parts[0]
    make_user(parts)
    token = service.login("alice", PASSWORD).token

    service.logout(token)

    with pytest.raises(InvalidSessionError):
        service.authenticate(token)


def test_unknown_token_is_rejected(parts):
    service = parts[0]

    with pytest.raises(InvalidSessionError):
        service.authenticate("forged-token")


def test_inactive_user_cannot_log_in(parts):
    service = parts[0]
    make_user(parts, active=False)

    with pytest.raises(InvalidCredentialsError):
        service.login("alice", PASSWORD)


def test_deactivating_a_user_invalidates_existing_sessions_on_next_request(parts):
    service, users, _, _, _ = parts
    user = make_user(parts)
    token = service.login("alice", PASSWORD).token

    users.set_active(user.id, False)

    with pytest.raises(InvalidSessionError):
        service.authenticate(token)


def test_change_password_verifies_the_current_one_and_revokes_other_sessions(parts):
    service = parts[0]
    make_user(parts)
    token_a = service.login("alice", PASSWORD).token
    token_b = service.login("alice", PASSWORD).token

    service.change_password(token_a, PASSWORD, "brand-new-password")

    assert service.authenticate(token_a).user.username == "alice"
    with pytest.raises(InvalidSessionError):
        service.authenticate(token_b)
    with pytest.raises(InvalidCredentialsError):
        service.login("alice", PASSWORD)
    assert service.login("alice", "brand-new-password").token


def test_change_password_rejects_a_wrong_current_password(parts):
    service = parts[0]
    make_user(parts)
    token = service.login("alice", PASSWORD).token

    with pytest.raises(InvalidCredentialsError):
        service.change_password(token, "wrong-current", "brand-new-password")

    assert service.login("alice", PASSWORD).token


def test_change_password_enforces_the_policy(parts):
    service = parts[0]
    make_user(parts)
    token = service.login("alice", PASSWORD).token

    with pytest.raises(PasswordPolicyError):
        service.change_password(token, PASSWORD, "short12")  # 7자


def test_change_password_clears_must_change_password(parts):
    service = parts[0]
    make_user(parts, must_change=True)
    token = service.login("alice", PASSWORD).token
    assert service.authenticate(token).user.must_change_password is True

    service.change_password(token, PASSWORD, "brand-new-password")

    assert service.authenticate(token).user.must_change_password is False


def test_login_rehashes_when_the_hash_parameters_are_outdated(parts, clock):
    service, users, sessions, _, db = parts
    user = make_user(parts)
    stronger = AuthService(
        users=users,
        sessions=sessions,
        passwords=PasswordService(time_cost=2, memory_kib=64),
        clock=clock,
        idle_seconds=3600,
        max_attempts=5,
        lock_seconds=900,
    )
    before = users.get_by_id(user.id).password_hash

    stronger.login("alice", PASSWORD)

    after = users.get_by_id(user.id).password_hash
    assert after != before
    assert stronger.login("alice", PASSWORD).token
