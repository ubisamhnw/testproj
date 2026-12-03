from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_PASSWORD_LENGTH = 8


class PasswordPolicyError(ValueError):
    """비밀번호가 정책(길이)을 만족하지 않을 때."""


def validate_password_policy(password: str) -> None:
    """정책은 길이 8자 이상뿐이다. 문자 종류나 흔한 비밀번호 여부는 보지 않는다."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordPolicyError(f"비밀번호는 {MIN_PASSWORD_LENGTH}자 이상이어야 합니다.")


class PasswordService:
    """argon2id 해시. 솔트는 라이브러리가 해시 문자열에 포함해 매번 새로 만든다."""

    def __init__(self, time_cost: int | None = None, memory_kib: int | None = None) -> None:
        kwargs: dict[str, int] = {}
        if time_cost is not None:
            kwargs["time_cost"] = time_cost
        if memory_kib is not None:
            kwargs["memory_cost"] = memory_kib
        self._hasher = PasswordHasher(**kwargs)
        # 존재하지 않는 계정으로 로그인할 때도 같은 비용의 검증을 해서 응답 시간 차이를 줄인다.
        self._dummy_hash = self._hasher.hash("dummy-password-for-timing")

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, hashed: str, password: str) -> bool:
        try:
            return self._hasher.verify(hashed, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, hashed: str) -> bool:
        return self._hasher.check_needs_rehash(hashed)

    def verify_dummy(self, password: str) -> bool:
        self.verify(self._dummy_hash, password)
        return False
