"""Session auth, role checks, and CSRF helpers."""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request, status

from .security import generate_csrf_token

CSRF_HEADER = "x-csrf-token"


def establish_session(request: Request, actor: str, role: str) -> str:
    token = generate_csrf_token()
    request.session["authenticated"] = True
    request.session["actor"] = actor
    request.session["role"] = role
    request.session["csrf_token"] = token
    return token


def clear_session(request: Request) -> None:
    request.session.clear()


def require_auth(request: Request) -> str:
    if not request.session.get("authenticated") or request.session.get("role") not in {"admin", "user"}:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录")
    return str(request.session.get("actor") or "unknown")


def require_admin(request: Request) -> str:
    actor = require_auth(request)
    if request.session.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
    return actor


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
