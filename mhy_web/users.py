"""Web user accounts and role helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3

from .db import utcnow
from .schemas import WebUserCreateIn, WebUserOut, WebUserPatchIn

PBKDF2_ITERATIONS = 210_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations_raw, salt_hex, expected_hex = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations_raw),
        )
        return hmac.compare_digest(digest.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def user_to_out(row: sqlite3.Row) -> WebUserOut:
    return WebUserOut(
        id=int(row["id"]),
        username=row["username"],
        role=row["role"],
        enabled=bool(row["enabled"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        last_login_at=row["last_login_at"],
    )


def ensure_bootstrap_admin(conn: sqlite3.Connection, username: str, password: str) -> None:
    admin_count = conn.execute("SELECT COUNT(*) FROM web_users WHERE role = 'admin'").fetchone()[0]
    if admin_count:
        return
    now = utcnow()
    conn.execute(
        """
        INSERT INTO web_users(username, password_hash, role, enabled, created_at, updated_at)
        VALUES(?, ?, 'admin', 1, ?, ?)
        ON CONFLICT(username) DO UPDATE SET
            password_hash = excluded.password_hash,
            role = 'admin',
            enabled = 1,
            updated_at = excluded.updated_at
        """,
        (username, hash_password(password), now, now),
    )


def authenticate_user(conn: sqlite3.Connection, username: str, password: str) -> sqlite3.Row | None:
    row = conn.execute("SELECT * FROM web_users WHERE username = ?", (username,)).fetchone()
    if not row or not row["enabled"] or not verify_password(password, row["password_hash"]):
        return None
    conn.execute("UPDATE web_users SET last_login_at = ? WHERE id = ?", (utcnow(), row["id"]))
    return row


def list_users(conn: sqlite3.Connection) -> list[WebUserOut]:
    rows = conn.execute("SELECT * FROM web_users ORDER BY id ASC").fetchall()
    return [user_to_out(row) for row in rows]


def create_user(conn: sqlite3.Connection, payload: WebUserCreateIn) -> WebUserOut:
    now = utcnow()
    try:
        cur = conn.execute(
            """
            INSERT INTO web_users(username, password_hash, role, enabled, created_at, updated_at)
            VALUES(?, ?, ?, 1, ?, ?)
            """,
            (payload.username, hash_password(payload.password), payload.role, now, now),
        )
    except sqlite3.IntegrityError as exc:
        raise ValueError("用户名已存在") from exc
    row = conn.execute("SELECT * FROM web_users WHERE id = ?", (cur.lastrowid,)).fetchone()
    return user_to_out(row)


def _enabled_admin_count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM web_users WHERE role = 'admin' AND enabled = 1").fetchone()[0])


def update_user(conn: sqlite3.Connection, user_id: int, payload: WebUserPatchIn) -> WebUserOut | None:
    row = conn.execute("SELECT * FROM web_users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        return None

    target_role = payload.role or row["role"]
    target_enabled = row["enabled"] if payload.enabled is None else int(payload.enabled)
    removing_enabled_admin = row["role"] == "admin" and row["enabled"] and (target_role != "admin" or not target_enabled)
    if removing_enabled_admin and _enabled_admin_count(conn) <= 1:
        raise PermissionError("不能禁用或降级最后一个启用的管理员")

    updates: dict[str, object] = {}
    if payload.role is not None:
        updates["role"] = payload.role
    if payload.enabled is not None:
        updates["enabled"] = int(payload.enabled)
    if payload.password:
        updates["password_hash"] = hash_password(payload.password)
    if updates:
        updates["updated_at"] = utcnow()
        assignments = ", ".join(f"{key} = ?" for key in updates)
        conn.execute(f"UPDATE web_users SET {assignments} WHERE id = ?", (*updates.values(), user_id))
    row = conn.execute("SELECT * FROM web_users WHERE id = ?", (user_id,)).fetchone()
    return user_to_out(row)
