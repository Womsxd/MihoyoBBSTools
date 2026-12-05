"""Environment-backed settings for the community web service."""

from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    env: str
    secret_key: str | None
    secret_key_ring: tuple[str, ...]
    admin_username: str
    admin_password: str
    session_secret: str
    database_path: Path
    web_host: str
    web_port: int
    smtp_password: str | None

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"


def _split_key_ring(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _derive_session_secret(secret_key: str | None) -> str:
    if not secret_key:
        secret_key = "development-only-insecure-key"
    digest = hashlib.sha256(("mhy-session:" + secret_key).encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii")


def get_settings() -> Settings:
    env = os.getenv("MHY_ENV", "development").strip() or "development"
    secret_key = os.getenv("MHY_SECRET_KEY") or None
    key_ring = _split_key_ring(os.getenv("MHY_SECRET_KEY_RING"))
    if secret_key and secret_key not in key_ring:
        key_ring = (secret_key, *key_ring)

    admin_username = os.getenv("MHY_ADMIN_USERNAME", "admin")
    admin_password = os.getenv("MHY_ADMIN_PASSWORD", "dev-change-me")
    session_secret = os.getenv("MHY_SESSION_SECRET") or _derive_session_secret(secret_key)

    if env.lower() == "production":
        missing = []
        if not secret_key:
            missing.append("MHY_SECRET_KEY")
        if admin_password == "dev-change-me":
            missing.append("MHY_ADMIN_PASSWORD")
        if missing:
            raise RuntimeError("生产环境缺少必要配置: " + ", ".join(missing))

    return Settings(
        env=env,
        secret_key=secret_key,
        secret_key_ring=key_ring,
        admin_username=admin_username,
        admin_password=admin_password,
        session_secret=session_secret,
        database_path=Path(os.getenv("MHY_DATABASE_PATH", "./data/mhy.db")),
        web_host=os.getenv("MHY_WEB_HOST", "127.0.0.1"),
        web_port=int(os.getenv("MHY_WEB_PORT", "8000")),
        smtp_password=os.getenv("MHY_SMTP_PASSWORD") or None,
    )
