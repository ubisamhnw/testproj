import pytest

from apiserver.auth.passwords import (
    MIN_PASSWORD_LENGTH,
    PasswordPolicyError,
    PasswordService,
    validate_password_policy,
)


@pytest.fixture
def passwords() -> PasswordService:
    # 테스트에서는 해시 비용을 낮춰 빠르게 돌린다.
    return PasswordService(time_cost=1, memory_kib=32)


def test_minimum_length_is_eight():
    assert MIN_PASSWORD_LENGTH == 8


def test_seven_characters_are_rejected():
    with pytest.raises(PasswordPolicyError):
        validate_password_policy("1234567")


def test_eight_characters_are_accepted():
    validate_password_policy("12345678")


@pytest.mark.parametrize("password", ["12345678", "        ", "aaaaaaaa", "한글비밀번호여덟자", "!@#$%^&*"])
def test_policy_only_checks_length(password):
    validate_password_policy(password)


def test_empty_password_is_rejected():
    with pytest.raises(PasswordPolicyError):
        validate_password_policy("")


def test_hash_does_not_contain_the_plain_password(passwords):
    hashed = passwords.hash("my-secret-password")

    assert "my-secret-password" not in hashed
    assert hashed.startswith("$argon2id$")


def test_same_password_hashes_differently_because_of_salt(passwords):
    assert passwords.hash("same-password") != passwords.hash("same-password")


def test_only_the_correct_password_verifies(passwords):
    hashed = passwords.hash("right-password")

    assert passwords.verify(hashed, "right-password") is True
    assert passwords.verify(hashed, "wrong-password") is False


def test_verify_returns_false_for_a_malformed_hash(passwords):
    assert passwords.verify("not-a-hash", "whatever-password") is False


def test_old_hash_with_weaker_parameters_needs_rehash():
    weak = PasswordService(time_cost=1, memory_kib=32)
    strong = PasswordService(time_cost=2, memory_kib=64)

    old_hash = weak.hash("some-password")

    assert strong.needs_rehash(old_hash) is True
    assert weak.needs_rehash(old_hash) is False


def test_dummy_verify_never_succeeds_and_does_not_raise(passwords):
    assert passwords.verify_dummy("any-password") is False
