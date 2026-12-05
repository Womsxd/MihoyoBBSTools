from cryptography.fernet import Fernet
import pytest

from mhy_web.security import SecretBox, SecretBoxError, is_encrypted, redact_text


def test_secret_box_round_trip_and_envelope():
    key = Fernet.generate_key().decode()
    box = SecretBox.from_keys([key])
    cipher = box.encrypt_secret("cookie_token_v2=secret")
    assert cipher is not None
    assert is_encrypted(cipher)
    assert "secret" not in cipher
    assert box.decrypt_secret(cipher) == "cookie_token_v2=secret"


def test_secret_box_rejects_wrong_key():
    key1 = Fernet.generate_key().decode()
    key2 = Fernet.generate_key().decode()
    cipher = SecretBox.from_keys([key1]).encrypt_secret("secret")
    with pytest.raises(SecretBoxError):
        SecretBox.from_keys([key2]).decrypt_secret(cipher)


def test_secret_box_key_ring_decrypts_old_key():
    old_key = Fernet.generate_key().decode()
    new_key = Fernet.generate_key().decode()
    cipher = SecretBox.from_keys([old_key]).encrypt_secret("secret")
    rotated = SecretBox.from_keys([new_key, old_key])
    assert rotated.decrypt_secret(cipher) == "secret"


def test_redact_text_replaces_exact_secret_values():
    text = "cookie=abc123 token=zzz999"
    assert redact_text(text, ["abc123", "zzz999"]) == "cookie=***REDACTED*** token=***REDACTED***"
