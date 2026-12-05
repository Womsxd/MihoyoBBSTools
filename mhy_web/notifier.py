"""Email notification routing for per-account and optional admin alerts."""

from __future__ import annotations

import smtplib
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from .db import utcnow
from .security import SecretBox, mask_identifier


@dataclass(frozen=True)
class NotificationEvent:
    account_id: int | None
    display_name: str
    masked_uid: str
    event_type: str
    module: str
    message: str
    suggested_action: str = "请登录签到平台查看详情。"


def _event_enabled_on_account(account: sqlite3.Row, event_type: str) -> bool:
    mapping = {
        "failure": "notify_on_failure",
        "captcha": "notify_on_captcha",
        "credential_expired": "notify_on_credential_expired",
        "success": "notify_on_success",
    }
    return bool(account["notify_email_enabled"] and account["notify_email"] and account[mapping.get(event_type, "notify_on_failure")])


def _event_enabled_for_admin(settings: sqlite3.Row, event_type: str) -> bool:
    mapping = {
        "failure": "admin_notify_on_failure",
        "captcha": "admin_notify_on_captcha",
        "credential_expired": "admin_notify_on_credential_expired",
    }
    return bool(
        settings["admin_notify_enabled"]
        and settings["admin_notify_email"]
        and settings[mapping.get(event_type, "admin_notify_on_failure")]
    )


def _recently_sent(conn: sqlite3.Connection, account_id: int | None, event_type: str, recipient: str, minutes: int) -> bool:
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
    row = conn.execute(
        """
        SELECT id FROM notification_events
        WHERE account_id IS ? AND event_type = ? AND recipient = ? AND status = 'sent' AND created_at >= ?
        LIMIT 1
        """,
        (account_id, event_type, recipient, cutoff),
    ).fetchone()
    return row is not None


def _record_notification(
    conn: sqlite3.Connection,
    account_id: int | None,
    event_type: str,
    recipient: str,
    status: str,
    error: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO notification_events(account_id, event_type, recipient, status, error_message_safe, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (account_id, event_type, recipient, status, error, utcnow()),
    )


def smtp_password_for_settings(box: SecretBox, settings: sqlite3.Row, env_password: str | None = None) -> str:
    if settings["smtp_password_enc"]:
        return box.decrypt_secret(settings["smtp_password_enc"]) or ""
    return env_password or ""


def send_email(
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    use_tls: bool,
    sender: str,
    recipient: str,
    subject: str,
    body: str,
    timeout: int = 20,
) -> None:
    if not host or not sender or not recipient:
        raise ValueError("SMTP host、发件人或收件人未配置")
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=timeout) as smtp:
            if username:
                smtp.login(username, password)
            smtp.send_message(message)
    else:
        with smtplib.SMTP(host, port, timeout=timeout) as smtp:
            if use_tls:
                smtp.starttls()
            if username:
                smtp.login(username, password)
            smtp.send_message(message)


def build_event_message(event: NotificationEvent, *, for_admin: bool = False) -> tuple[str, str]:
    prefix = "管理员同步提醒" if for_admin else "签到提醒"
    subject = f"{prefix}：{event.display_name} {event.event_type}"
    body = (
        f"{event.display_name} 的自动签到状态需要关注。\n\n"
        f"账号：{event.display_name}（{event.masked_uid or '未绑定 UID'}）\n"
        f"事件类型：{event.event_type}\n"
        f"模块：{event.module}\n"
        f"说明：{event.message}\n\n"
        f"建议操作：{event.suggested_action}\n\n"
        "本邮件不包含 Cookie、SToken、Token 或完整请求头。"
    )
    return subject, body


def route_event_notification(
    conn: sqlite3.Connection,
    box: SecretBox,
    *,
    account: sqlite3.Row | None,
    settings: sqlite3.Row,
    event: NotificationEvent,
    env_smtp_password: str | None = None,
) -> dict[str, str]:
    """Send account/admin notifications and record delivery attempts.

    Returns recipient -> status. Missing configuration is reported as skipped rather
    than raising so sign-in execution is never hidden by notification failure.
    """
    recipients: list[tuple[str, bool]] = []
    if account is not None and _event_enabled_on_account(account, event.event_type):
        recipients.append((account["notify_email"], False))
    if _event_enabled_for_admin(settings, event.event_type):
        recipients.append((settings["admin_notify_email"], True))

    if not recipients:
        return {}
    if not settings["smtp_host"] or not settings["smtp_from"]:
        for recipient, _ in recipients:
            _record_notification(conn, event.account_id, event.event_type, recipient, "skipped", "SMTP 未配置")
        return {recipient: "skipped" for recipient, _ in recipients}

    password = smtp_password_for_settings(box, settings, env_smtp_password)
    results: dict[str, str] = {}
    for recipient, for_admin in recipients:
        if _recently_sent(conn, event.account_id, event.event_type, recipient, int(settings["rate_limit_minutes"])):
            results[recipient] = "rate_limited"
            continue
        subject, body = build_event_message(event, for_admin=for_admin)
        try:
            send_email(
                host=settings["smtp_host"],
                port=int(settings["smtp_port"]),
                username=settings["smtp_username"],
                password=password,
                use_tls=bool(settings["smtp_use_tls"]),
                sender=settings["smtp_from"],
                recipient=recipient,
                subject=subject,
                body=body,
            )
        except Exception as exc:
            safe_error = exc.__class__.__name__
            _record_notification(conn, event.account_id, event.event_type, recipient, "failed", safe_error)
            results[recipient] = "failed"
        else:
            _record_notification(conn, event.account_id, event.event_type, recipient, "sent")
            results[recipient] = "sent"
    return results


def event_from_account_row(account: sqlite3.Row, *, event_type: str, module: str, message: str) -> NotificationEvent:
    return NotificationEvent(
        account_id=account["id"],
        display_name=account["display_name"],
        masked_uid=mask_identifier(account["uid"] or account["stuid"]),
        event_type=event_type,
        module=module,
        message=message,
    )
