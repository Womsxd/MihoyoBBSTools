"""Shared-password session auth and CSRF helpers."""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request, status

from .schemas import LoginIn
from .security import generate_csrf_token
from .settings import Settings

CSRF_HEADER = "x-csrf-token"


def verify_login(settings: Settings, payload: LoginIn) -> bool:
    return hmac.compare_digest(payload.username, settings.admin_username) and hmac.compare_digest(
        payload.password, settings.admin_password
    )


def establish_session(request: Request) -> str:
    token = generate_csrf_token()
    request.session["authenticated"] = True
    request.session["actor"] = "shared-admin"
    request.session["csrf_token"] = token
    return token


def clear_session(request: Request) -> None:
    request.session.clear()


def require_auth(request: Request) -> str:
    if not request.session.get("authenticated"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录")
    return str(request.session.get("actor") or "shared-admin")


def require_csrf(
    request: Request,
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> None:
    expected = request.session.get("csrf_token")
    if not expected or not x_csrf_token or not hmac.compare_digest(str(expected), x_csrf_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token 无效")


def client_ip(request: Request) -> str:
    if request.client:
        return request.client.host
    return ""
