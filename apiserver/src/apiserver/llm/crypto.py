"""사용자 API 키의 암호화, 복호화, 마스킹.

마스터 키(`SETTINGS_ENCRYPTION_KEY`)는 Fernet 키 형식이다. 오류 메시지에는 변수 이름과
생성 방법만 쓰고 키 값은 절대 쓰지 않는다.
"""

from cryptography.fernet import Fernet, InvalidToken

MASTER_KEY_ENV = "SETTINGS_ENCRYPTION_KEY"
GENERATE_COMMAND = (
    'uv run python -c "from cryptography.fernet import Fernet; '
    'print(Fernet.generate_key().decode())"'
)
MASK_PREFIX = "*" * 8
VISIBLE_TAIL = 4


class InvalidMasterKeyError(ValueError):
    """마스터 키가 없거나 Fernet 형식이 아니다."""


class KeyDecryptionError(Exception):
    """저장된 키를 복호화하지 못했다(마스터 키가 바뀌었거나 데이터가 손상됨)."""

    def __init__(self) -> None:
        super().__init__("저장된 API 키를 복호화할 수 없습니다.")


def _master_key_error(reason: str) -> InvalidMasterKeyError:
    return InvalidMasterKeyError(
        f"{MASTER_KEY_ENV} {reason} 다음 명령으로 만든 값을 {MASTER_KEY_ENV} 환경변수에 "
        f"설정하세요: {GENERATE_COMMAND} (Fernet.generate_key)"
    )


def validate_master_key(value: str | None) -> None:
    """마스터 키를 검증한다. 잘못되었으면 값을 담지 않은 `InvalidMasterKeyError` 를 던진다."""
    if value is None or not value.strip():
        raise _master_key_error("가 설정되어 있지 않습니다.")
    try:
        Fernet(value.strip().encode("ascii"))
    except (ValueError, TypeError, UnicodeEncodeError):
        # 원본 예외는 값을 포함할 수 있으므로 연결하지 않는다.
        raise _master_key_error("의 형식이 올바르지 않습니다.") from None


class KeyCipher:
    """Fernet 으로 사용자 키 하나하나를 암호화한다. 같은 평문도 매번 다른 암호문이 나온다."""

    def __init__(self, master_key: str | None) -> None:
        validate_master_key(master_key)
        self._fernet = Fernet(master_key.strip().encode("ascii"))

    def encrypt(self, plaintext: str) -> bytes:
        return self._fernet.encrypt(plaintext.encode("utf-8"))

    def decrypt(self, token: bytes) -> str:
        try:
            return self._fernet.decrypt(bytes(token)).decode("utf-8")
        except (InvalidToken, ValueError, TypeError):
            raise KeyDecryptionError() from None

    def __repr__(self) -> str:
        return "KeyCipher()"


def visible_tail(api_key: str) -> str:
    """마스킹 표시용으로 저장해 둘 끝자리. 4자 이하의 키는 끝자리도 보이지 않게 비운다."""
    if len(api_key) <= VISIBLE_TAIL:
        return ""
    return api_key[-VISIBLE_TAIL:]


def mask_api_key(api_key: str) -> str:
    """`*` 8개와 끝 4자리. 4자 이하의 키는 모두 가린다."""
    return MASK_PREFIX + visible_tail(api_key)


def mask_from_tail(tail: str | None) -> str:
    """저장된 끝자리로 마스킹 값을 만든다. 키를 복호화하지 않는다."""
    return MASK_PREFIX + (tail or "")
