"""Repository layer for encrypted account credentials, settings and run records."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .db import utcnow
from .schemas import (
    AccountCreateIn,
    AccountOut,
    AccountPatchIn,
    CredentialsIn,
    NotificationSettingsIn,
    NotificationSettingsOut,
    RunOut,
    default_device_config,
    default_task_config,
)
from .security import SecretBox, mask_identifier

CLOUD_TOKEN_KEYS = {
    "cloud_genshin_cn_token": "cn_genshin",
    "cloud_zzz_cn_token": "cn_zzz",
    "cloud_genshin_os_token": "os_genshin",
}



def canonical_display_name(display_name: str) -> str:
    return " ".join((display_name or "").split())


def display_name_key(display_name: str) -> str:
    return canonical_display_name(display_name).casefold()


def display_name_in_use(conn: sqlite3.Connection, display_name: str, *, exclude_account_id: int | None = None) -> bool:
    wanted = display_name_key(display_name)
    if not wanted:
        return False
    for row in conn.execute("SELECT id, display_name FROM accounts").fetchall():
        if exclude_account_id is not None and int(row["id"]) == int(exclude_account_id):
            continue
        if display_name_key(row["display_name"]) == wanted:
            return True
    return False


def validate_display_name_available(conn: sqlite3.Connection, display_name: str, *, exclude_account_id: int | None = None) -> str:
    canonical = canonical_display_name(display_name)
    if not canonical:
        raise ValueError("账号展示名不能为空或仅包含空白字符")
    if display_name_in_use(conn, canonical, exclude_account_id=exclude_account_id):
        raise ValueError("账号展示名已存在，请使用不同的展示名")
    return canonical


def _json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def _cloud_tokens_decrypt(box: SecretBox, cipher: str) -> dict[str, str]:
    plain = box.decrypt_secret(cipher) if cipher else ""
    if not plain:
        return {}
    data = _json_loads(plain, {})
    return {str(k): str(v) for k, v in data.items() if isinstance(v, str) and v}


def _cloud_tokens_encrypt(box: SecretBox, tokens: dict[str, str]) -> str:
    clean = {key: value for key, value in tokens.items() if value}
    if not clean:
        return ""
    return box.encrypt_secret(json.dumps(clean, ensure_ascii=False, separators=(",", ":"))) or ""


def account_to_out(box: SecretBox, row: sqlite3.Row) -> AccountOut:
    cloud_token_keys = set((row["cloud_token_keys"] or "").split(","))
    return AccountOut(
        id=row["id"],
        display_name=row["display_name"],
        created_by=row["created_by"] if "created_by" in row.keys() else "",
        enabled=bool(row["enabled"]),
        uid_masked=mask_identifier(row["uid"]),
        stuid_masked=mask_identifier(row["stuid"]),
        mid_masked=mask_identifier(row["mid"]),
        has_cn_cookie=bool(row["cn_cookie_enc"]),
        has_stoken=bool(row["stoken_enc"]),
        has_os_cookie=bool(row["os_cookie_enc"]),
        cloud_token_status={key: key in cloud_token_keys for key in ("cn_genshin", "cn_zzz", "os_genshin")},
        device=_json_loads(row["device_json"], default_device_config()),
        task_config=_json_loads(row["task_config_json"], default_task_config()),
        notify_email_enabled=bool(row["notify_email_enabled"]),
        notify_email=row["notify_email"] or None,
        notify_on_failure=bool(row["notify_on_failure"]),
        notify_on_captcha=bool(row["notify_on_captcha"]),
        notify_on_credential_expired=bool(row["notify_on_credential_expired"]),
        notify_on_success=bool(row["notify_on_success"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        last_run_at=row["last_run_at"],
        last_status=row["last_status"],
        last_error_type=row["last_error_type"],
    )


def _credential_parts(box: SecretBox, credentials: CredentialsIn) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for field in ("cn_cookie", "stoken", "os_cookie"):
        value = getattr(credentials, field)
        if value is not None:
            result[field + "_enc"] = box.encrypt_secret(value) or ""
    for field in ("uid", "stuid", "mid"):
        value = getattr(credentials, field)
        if value is not None:
            result[field] = value
    return result


def _extract_cloud_tokens(credentials: CredentialsIn) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for field, key in CLOUD_TOKEN_KEYS.items():
        value = getattr(credentials, field)
        if value:
            tokens[key] = value
    return tokens


def create_account(conn: sqlite3.Connection, box: SecretBox, payload: AccountCreateIn, created_by: str = "") -> int:
    display_name = validate_display_name_available(conn, payload.display_name)
    now = utcnow()
    credentials = payload.credentials or CredentialsIn()
    encrypted = _credential_parts(box, credentials)
    raw_cloud_tokens = _extract_cloud_tokens(credentials)
    cloud_tokens = _cloud_tokens_encrypt(box, raw_cloud_tokens)
    cur = conn.execute(
        """
        INSERT INTO accounts(
            display_name, created_by, enabled, uid, stuid, mid,
            cn_cookie_enc, stoken_enc, os_cookie_enc, cloud_tokens_enc_json, cloud_token_keys,
            device_json, task_config_json,
            notify_email_enabled, notify_email, notify_on_failure,
            notify_on_captcha, notify_on_credential_expired, notify_on_success,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            display_name,
            created_by,
            int(payload.enabled),
            encrypted.get("uid", ""),
            encrypted.get("stuid", ""),
            encrypted.get("mid", ""),
            encrypted.get("cn_cookie_enc", ""),
            encrypted.get("stoken_enc", ""),
            encrypted.get("os_cookie_enc", ""),
            cloud_tokens,
            ",".join(sorted(raw_cloud_tokens)),
            json.dumps(payload.device, ensure_ascii=False),
            json.dumps(payload.task_config, ensure_ascii=False),
            int(payload.notify_email_enabled),
            str(payload.notify_email or ""),
            int(payload.notify_on_failure),
            int(payload.notify_on_captcha),
            int(payload.notify_on_credential_expired),
            int(payload.notify_on_success),
            now,
            now,
        ),
    )
    return int(cur.lastrowid)


def get_account_row(conn: sqlite3.Connection, account_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()


def get_account(conn: sqlite3.Connection, box: SecretBox, account_id: int) -> AccountOut | None:
    row = get_account_row(conn, account_id)
    return account_to_out(box, row) if row else None


def list_accounts(conn: sqlite3.Connection, box: SecretBox) -> list[AccountOut]:
    rows = conn.execute("SELECT * FROM accounts ORDER BY id ASC").fetchall()
    return [account_to_out(box, row) for row in rows]


def update_account(conn: sqlite3.Connection, box: SecretBox, account_id: int, payload: AccountPatchIn) -> bool:
    row = get_account_row(conn, account_id)
    if not row:
        return False

    updates: dict[str, Any] = {}
    if payload.display_name is not None:
        updates["display_name"] = validate_display_name_available(conn, payload.display_name, exclude_account_id=account_id)
    simple_fields = (
        "enabled",
        "notify_email_enabled",
        "notify_on_failure",
        "notify_on_captcha",
        "notify_on_credential_expired",
        "notify_on_success",
    )
    for field in simple_fields:
        value = getattr(payload, field)
        if value is not None:
            updates[field] = int(value) if isinstance(value, bool) else value
    if payload.notify_email is not None:
        updates["notify_email"] = str(payload.notify_email)
    if payload.device is not None:
        updates["device_json"] = json.dumps(payload.device, ensure_ascii=False)
    if payload.task_config is not None:
        updates["task_config_json"] = json.dumps(payload.task_config, ensure_ascii=False)

    if payload.credentials is not None:
        updates.update(_credential_parts(box, payload.credentials))
        existing_tokens = _cloud_tokens_decrypt(box, row["cloud_tokens_enc_json"])
        changed = False
        for field, key in CLOUD_TOKEN_KEYS.items():
            value = getattr(payload.credentials, field)
            if value is not None:
                changed = True
                if value:
                    existing_tokens[key] = value
                else:
                    existing_tokens.pop(key, None)
        if changed:
            updates["cloud_tokens_enc_json"] = _cloud_tokens_encrypt(box, existing_tokens)
            updates["cloud_token_keys"] = ",".join(sorted(existing_tokens))

    if not updates:
        return True
    updates["updated_at"] = utcnow()
    assignments = ", ".join(f"{key} = ?" for key in updates)
    conn.execute(
        f"UPDATE accounts SET {assignments} WHERE id = ?",
        (*updates.values(), account_id),
    )
    return True


def delete_account(conn: sqlite3.Connection, account_id: int) -> bool:
    cur = conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
    return cur.rowcount > 0


def decrypt_account_credentials(box: SecretBox, row: sqlite3.Row) -> dict[str, Any]:
    return {
        "cn_cookie": box.decrypt_secret(row["cn_cookie_enc"]) if row["cn_cookie_enc"] else "",
        "stoken": box.decrypt_secret(row["stoken_enc"]) if row["stoken_enc"] else "",
        "os_cookie": box.decrypt_secret(row["os_cookie_enc"]) if row["os_cookie_enc"] else "",
        "uid": row["uid"],
        "stuid": row["stuid"],
        "mid": row["mid"],
        "cloud_tokens": _cloud_tokens_decrypt(box, row["cloud_tokens_enc_json"]),
    }


def validate_account_credentials(box: SecretBox, row: sqlite3.Row) -> dict[str, str]:
    credentials = decrypt_account_credentials(box, row)
    checks: dict[str, str] = {}
    cookie = credentials["cn_cookie"]
    checks["cn_cookie"] = "ok" if cookie and ("cookie_token" in cookie or "ltoken" in cookie) else "missing_or_incomplete"
    checks["stoken"] = "ok" if credentials["stoken"] and credentials["stuid"] and credentials["mid"] else "missing_or_incomplete"
    checks["os_cookie"] = "ok" if credentials["os_cookie"] and ("ltoken" in credentials["os_cookie"] or "cookie_token" in credentials["os_cookie"]) else "not_configured"
    for key in ("cn_genshin", "cn_zzz", "os_genshin"):
        checks[key] = "ok" if credentials["cloud_tokens"].get(key) else "not_configured"
    return checks


def insert_run_record(conn: sqlite3.Connection, account_id: int, trigger_type: str = "manual") -> int:
    now = utcnow()
    cur = conn.execute(
        """
        INSERT INTO run_records(account_id, status, started_at, trigger_type)
        VALUES (?, 'running', ?, ?)
        """,
        (account_id, now, trigger_type),
    )
    return int(cur.lastrowid)


def finish_run_record(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    status: str,
    summary: dict[str, Any] | None = None,
    error_type: str | None = None,
    error_message_safe: str | None = None,
    output_tail_safe: str = "",
    duration_ms: int | None = None,
) -> None:
    conn.execute(
        """
        UPDATE run_records
        SET status = ?, summary_json = ?, error_type = ?, error_message_safe = ?,
            output_tail_safe = ?, finished_at = ?, duration_ms = ?
        WHERE id = ?
        """,
        (
            status,
            json.dumps(summary or {}, ensure_ascii=False),
            error_type,
            error_message_safe,
            output_tail_safe,
            utcnow(),
            duration_ms,
            run_id,
        ),
    )


def update_account_run_state(conn: sqlite3.Connection, account_id: int, status: str, error_type: str | None) -> None:
    conn.execute(
        "UPDATE accounts SET last_run_at = ?, last_status = ?, last_error_type = ?, updated_at = ? WHERE id = ?",
        (utcnow(), status, error_type, utcnow(), account_id),
    )


def run_to_out(row: sqlite3.Row) -> RunOut:
    return RunOut(
        id=row["id"],
        account_id=row["account_id"],
        status=row["status"],
        summary=_json_loads(row["summary_json"], {}),
        error_type=row["error_type"],
        error_message_safe=row["error_message_safe"],
        output_tail_safe=row["output_tail_safe"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        duration_ms=row["duration_ms"],
        trigger_type=row["trigger_type"],
    )


def list_runs(conn: sqlite3.Connection, account_id: int | None = None, limit: int = 50) -> list[RunOut]:
    if account_id is None:
        rows = conn.execute("SELECT * FROM run_records ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM run_records WHERE account_id = ? ORDER BY id DESC LIMIT ?",
            (account_id, limit),
        ).fetchall()
    return [run_to_out(row) for row in rows]


def get_notification_settings_row(conn: sqlite3.Connection) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM notification_settings WHERE id = 1").fetchone()
    if row is None:
        conn.execute("INSERT INTO notification_settings(id, updated_at) VALUES(1, ?)", (utcnow(),))
        row = conn.execute("SELECT * FROM notification_settings WHERE id = 1").fetchone()
    return row


def notification_settings_to_out(row: sqlite3.Row) -> NotificationSettingsOut:
    return NotificationSettingsOut(
        smtp_host=row["smtp_host"],
        smtp_port=row["smtp_port"],
        smtp_username=row["smtp_username"],
        has_smtp_password=bool(row["smtp_password_enc"]),
        smtp_use_tls=bool(row["smtp_use_tls"]),
        smtp_from=row["smtp_from"],
        admin_notify_enabled=bool(row["admin_notify_enabled"]),
        admin_notify_email=row["admin_notify_email"],
        admin_notify_on_failure=bool(row["admin_notify_on_failure"]),
        admin_notify_on_captcha=bool(row["admin_notify_on_captcha"]),
        admin_notify_on_credential_expired=bool(row["admin_notify_on_credential_expired"]),
        admin_notify_digest=bool(row["admin_notify_digest"]),
        rate_limit_minutes=row["rate_limit_minutes"],
        updated_at=row["updated_at"],
    )


def update_notification_settings(
    conn: sqlite3.Connection,
    box: SecretBox,
    payload: NotificationSettingsIn,
    env_smtp_password: str | None = None,
) -> None:
    current = get_notification_settings_row(conn)
    updates: dict[str, Any] = {}
    for field in (
        "smtp_host",
        "smtp_port",
        "smtp_username",
        "smtp_use_tls",
        "smtp_from",
        "admin_notify_enabled",
        "admin_notify_on_failure",
        "admin_notify_on_captcha",
        "admin_notify_on_credential_expired",
        "admin_notify_digest",
        "rate_limit_minutes",
    ):
        value = getattr(payload, field)
        if value is not None:
            updates[field] = int(value) if isinstance(value, bool) else value
    if payload.admin_notify_email is not None:
        updates["admin_notify_email"] = str(payload.admin_notify_email)
    if payload.smtp_password is not None:
        updates["smtp_password_enc"] = box.encrypt_secret(payload.smtp_password) or ""
    elif env_smtp_password and not current["smtp_password_enc"]:
        updates["smtp_password_enc"] = box.encrypt_secret(env_smtp_password) or ""
    if updates:
        updates["updated_at"] = utcnow()
        assignments = ", ".join(f"{key} = ?" for key in updates)
        conn.execute(f"UPDATE notification_settings SET {assignments} WHERE id = 1", tuple(updates.values()))


def add_audit_log(
    conn: sqlite3.Connection,
    *,
    actor: str,
    action: str,
    target_type: str = "",
    target_id: str = "",
    ip: str = "",
    detail: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs(actor, action, target_type, target_id, ip, created_at, detail_json_safe)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (actor, action, target_type, target_id, ip, utcnow(), json.dumps(detail or {}, ensure_ascii=False)),
    )
