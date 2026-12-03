import pytest
from cryptography.fernet import Fernet

from apiserver.llm.crypto import (
    InvalidMasterKeyError,
    KeyCipher,
    KeyDecryptionError,
    mask_api_key,
    validate_master_key,
)

API_KEY = "sk-test-0123456789abcdef"


def new_master_key() -> str:
    return Fernet.generate_key().decode()


def test_encrypt_then_decrypt_returns_plaintext():
    cipher = KeyCipher(new_master_key())

    assert cipher.decrypt(cipher.encrypt(API_KEY)) == API_KEY


def test_same_plaintext_gives_different_ciphertexts():
    cipher = KeyCipher(new_master_key())

    assert cipher.encrypt(API_KEY) != cipher.encrypt(API_KEY)


def test_ciphertext_does_not_contain_plaintext():
    cipher = KeyCipher(new_master_key())

    token = cipher.encrypt(API_KEY)

    assert isinstance(token, bytes)
    assert API_KEY.encode() not in token


def test_decrypting_with_another_master_key_fails():
    token = KeyCipher(new_master_key()).encrypt(API_KEY)

    with pytest.raises(KeyDecryptionError):
        KeyCipher(new_master_key()).decrypt(token)


def test_tampered_ciphertext_fails():
    cipher = KeyCipher(new_master_key())
    token = bytearray(cipher.encrypt(API_KEY))
    token[-5] = (token[-5] + 1) % 256

    with pytest.raises(KeyDecryptionError):
        cipher.decrypt(bytes(token))


def test_garbage_ciphertext_fails():
    with pytest.raises(KeyDecryptionError):
        KeyCipher(new_master_key()).decrypt(b"not-a-token")


@pytest.mark.parametrize("bad", [None, "", "   ", "too-short", "!" * 44])
def test_invalid_master_key_is_rejected(bad):
    with pytest.raises(InvalidMasterKeyError) as exc_info:
        validate_master_key(bad)

    message = str(exc_info.value)
    assert "SETTINGS_ENCRYPTION_KEY" in message
    assert "Fernet.generate_key" in message
    if bad and bad.strip():
        assert bad not in message


def test_invalid_master_key_error_does_not_leak_value_from_cipher():
    secret = "super-secret-but-malformed"

    with pytest.raises(InvalidMasterKeyError) as exc_info:
        KeyCipher(secret)

    assert secret not in str(exc_info.value)
    assert secret not in repr(exc_info.value)


def test_valid_master_key_is_accepted():
    validate_master_key(new_master_key())


def test_mask_shows_eight_stars_and_last_four():
    assert mask_api_key("sk-abcdefgh1234") == "********1234"


@pytest.mark.parametrize("short", ["abcd", "abc", "a"])
def test_mask_hides_short_keys_entirely(short):
    masked = mask_api_key(short)

    assert masked == "*" * 8
    assert short not in masked


def test_key_decryption_error_and_mask_do_not_contain_the_key():
    cipher = KeyCipher(new_master_key())
    token = KeyCipher(new_master_key()).encrypt(API_KEY)

    with pytest.raises(KeyDecryptionError) as exc_info:
        cipher.decrypt(token)

    assert API_KEY not in str(exc_info.value)
    assert API_KEY not in repr(exc_info.value)
    assert API_KEY not in mask_api_key(API_KEY)
    assert API_KEY not in repr(cipher)
