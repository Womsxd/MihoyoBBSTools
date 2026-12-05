"""Secret encryption and redaction helpers.

Database fields must use the ``enc:v1:`` envelope produced here. Plaintext is
only decrypted in memory immediately before credential validation or sign-in
execution.
"""

from __future__ import annotations

import secrets as secrets_module
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

ENCRYPTION_PREFIX = "enc:v1:"
REDACTED = "***REDACTED***"


class SecretBoxError(RuntimeError):
    """Raised when encrypted secret material cannot be processed."""


@dataclass(frozen=True)
class SecretBox:
    _fernet: MultiFernet
    ephemeral: bool = False

    @classmethod
    def from_keys(cls, keys: list[str] | tuple[str, ...], *, allow_ephemeral: bool = False) -> "SecretBox":
        clean_keys = [key.strip() for key in keys if key and key.strip()]
        if not clean_keys:
            if not allow_ephemeral:
                raise SecretBoxError("未配置 MHY_SECRET_KEY，无法处理敏感信息")
            clean_keys = [Fernet.generate_key().decode("ascii")]
            return cls(MultiFernet([Fernet(key.encode("ascii")) for key in clean_keys]), ephemeral=True)
        try:
            fernets = [Fernet(key.encode("ascii")) for key in clean_keys]
        except Exception as exc:  # cryptography raises ValueError/TypeError depending on input shape
            raise SecretBoxError("MHY_SECRET_KEY 不是有效的 Fernet key") from exc
        return cls(MultiFernet(fernets), ephemeral=False)

    def encrypt_secret(self, plain: str | None) -> str | None:
        if plain is None or plain == "":
            return plain
        token = self._fernet.encrypt(plain.encode("utf-8")).decode("ascii")
        return ENCRYPTION_PREFIX + token

    def decrypt_secret(self, cipher: str | None) -> str | None:
        if cipher is None or cipher == "":
            return cipher
        if not is_encrypted(cipher):
            raise SecretBoxError("敏感字段缺少 enc:v1 加密信封")
        token = cipher[len(ENCRYPTION_PREFIX):].encode("ascii")
        try:
            return self._fernet.decrypt(token).decode("utf-8")
        except InvalidToken as exc:
            raise SecretBoxError("敏感字段解密失败：密钥不匹配或密文损坏") from exc

    def rotate_secret(self, cipher: str | None) -> str | None:
        """Re-encrypt with the first key in the key ring when rotation support is available."""
        if cipher is None or cipher == "":
            return cipher
        plain = self.decrypt_secret(cipher)
        return self.encrypt_secret(plain)


def is_encrypted(value: str | None) -> bool:
    return bool(value) and value.startswith(ENCRYPTION_PREFIX)


def redact_text(text: str | None, secret_values: list[str | None] | tuple[str | None, ...]) -> str:
    if not text:
        return ""
    redacted = text
    values = sorted({value for value in secret_values if value}, key=len, reverse=True)
    for value in values:
        redacted = redacted.replace(value, REDACTED)
    return redacted


def mask_identifier(value: str | None, *, visible: int = 4) -> str:
    if not value:
        return ""
    if len(value) <= visible:
        return "*" * len(value)
    return "*" * (len(value) - visible) + value[-visible:]


def generate_csrf_token() -> str:
    return secrets_module.token_urlsafe(32)
