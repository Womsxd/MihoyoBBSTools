from cryptography.fernet import Fernet

from mhy_web.db import connect, init_db
from mhy_web.notifier import event_from_account_row, route_event_notification, send_admin_daily_digest
from mhy_web.repository import (
    create_account,
    get_account_row,
    get_notification_settings_row,
    insert_run_record,
    finish_run_record,
    update_notification_settings,
)
from mhy_web.schemas import AccountCreateIn, CredentialsIn, NotificationSettingsIn
from mhy_web.security import SecretBox


def test_failure_notification_routes_to_user_and_optionally_admin(tmp_path, monkeypatch):
    key = Fernet.generate_key().decode()
    box = SecretBox.from_keys([key])
    conn = connect(tmp_path / "notify.db")
    init_db(conn)
    account_id = create_account(
        conn,
        box,
        AccountCreateIn(
            display_name="通知用户",
            credentials=CredentialsIn(cn_cookie="cookie_token_v2=secret;"),
            notify_email_enabled=True,
            notify_email="user@example.com",
        ),
    )
    account = get_account_row(conn, account_id)
    update_notification_settings(
        conn,
        box,
        NotificationSettingsIn(
            smtp_host="smtp.example.com",
            smtp_port=465,
            smtp_username="bot@example.com",
            smtp_password="smtp-secret",
            smtp_from="bot@example.com",
            admin_notify_enabled=False,
            admin_notify_email="admin@example.com",
        ),
    )
    settings = get_notification_settings_row(conn)

    sent = []

    def fake_send_email(**kwargs):
        sent.append(kwargs)

    monkeypatch.setattr("mhy_web.notifier.send_email", fake_send_email)
    event = event_from_account_row(account, event_type="failure", module="genshin", message="签到失败")
    result = route_event_notification(conn, box, account=account, settings=settings, event=event)
    assert result == {"user@example.com": "sent"}
    assert len(sent) == 1
    assert sent[0]["recipient"] == "user@example.com"
    assert "cookie_token_v2=secret" not in sent[0]["body"]

    update_notification_settings(
        conn,
        box,
        NotificationSettingsIn(admin_notify_enabled=True, admin_notify_on_captcha=True),
    )
    settings = get_notification_settings_row(conn)
    captcha_event = event_from_account_row(account, event_type="captcha", module="bbs", message="触发验证码")
    result = route_event_notification(conn, box, account=account, settings=settings, event=captcha_event)
    assert result["user@example.com"] == "sent"
    assert result["admin@example.com"] == "sent"
    assert sorted(item["recipient"] for item in sent) == ["admin@example.com", "user@example.com", "user@example.com"]
    conn.close()



def test_credential_success_and_rate_limit_notifications(tmp_path, monkeypatch):
    key = Fernet.generate_key().decode(); box = SecretBox.from_keys([key])
    conn = connect(tmp_path / "notify2.db"); init_db(conn)
    account_id = create_account(conn, box, AccountCreateIn(display_name="通知用户", notify_email_enabled=True, notify_email="user@example.com", notify_on_success=True))
    account = get_account_row(conn, account_id)
    update_notification_settings(conn, box, NotificationSettingsIn(smtp_host="smtp.example.com", smtp_from="bot@example.com", admin_notify_enabled=True, admin_notify_email="admin@example.com", rate_limit_minutes=360))
    settings = get_notification_settings_row(conn)
    sent=[]; monkeypatch.setattr("mhy_web.notifier.send_email", lambda **kwargs: sent.append(kwargs))
    for event_type in ("credential_expired", "success"):
        result = route_event_notification(conn, box, account=account, settings=settings, event=event_from_account_row(account, event_type=event_type, module="test", message="测试"))
        assert result["user@example.com"] == "sent"
    assert all("secret-value" not in item["body"] for item in sent)
    again = route_event_notification(conn, box, account=account, settings=settings, event=event_from_account_row(account, event_type="success", module="test", message="测试"))
    assert again["user@example.com"] == "rate_limited"
    latest = conn.execute("SELECT status, error_message_safe FROM notification_events WHERE event_type = 'success' ORDER BY id DESC LIMIT 1").fetchone()
    assert latest[0] == "rate_limited" and "限流" in latest[1]
    conn.close()



def test_admin_daily_digest_summarizes_runs_and_is_daily_limited(tmp_path, monkeypatch):
    key = Fernet.generate_key().decode(); box = SecretBox.from_keys([key])
    conn = connect(tmp_path / "digest.db"); init_db(conn)
    account_id = create_account(conn, box, AccountCreateIn(display_name="摘要账号"))
    run_id = insert_run_record(conn, account_id)
    finish_run_record(conn, run_id, status="failed", error_type="failure", error_message_safe="测试失败", duration_ms=1)
    update_notification_settings(
        conn,
        box,
        NotificationSettingsIn(
            smtp_host="smtp.example.com", smtp_from="bot@example.com",
            admin_notify_enabled=True, admin_notify_email="admin@example.com", admin_notify_digest=True,
        ),
    )
    settings = get_notification_settings_row(conn)
    sent=[]; monkeypatch.setattr("mhy_web.notifier.send_email", lambda **kwargs: sent.append(kwargs))
    assert send_admin_daily_digest(conn, box, settings=settings) == "sent"
    assert len(sent) == 1
    assert sent[0]["recipient"] == "admin@example.com"
    assert "摘要账号" in sent[0]["body"] and "测试失败" in sent[0]["body"]
    assert "cookie_token" not in sent[0]["body"].lower() or "不包含" in sent[0]["body"]
    assert send_admin_daily_digest(conn, box, settings=settings) == "rate_limited"
    assert len(sent) == 1
    conn.close()


def test_user_email_is_simple_and_admin_email_keeps_internal_context(tmp_path, monkeypatch):
    key = Fernet.generate_key().decode(); box = SecretBox.from_keys([key])
    conn = connect(tmp_path / "copy.db"); init_db(conn)
    account_id = create_account(conn, box, AccountCreateIn(display_name="分层通知", notify_email_enabled=True, notify_email="user@example.com"))
    account = get_account_row(conn, account_id)
    update_notification_settings(conn, box, NotificationSettingsIn(smtp_host="smtp.example.com", smtp_from="bot@example.com", admin_notify_enabled=True, admin_notify_email="admin@example.com", admin_notify_on_captcha=True))
    settings = get_notification_settings_row(conn)
    sent=[]; monkeypatch.setattr("mhy_web.notifier.send_email", lambda **kwargs: sent.append(kwargs))
    event = event_from_account_row(account, event_type="captcha", module="legacy_signin/bbs", message="internal retcode=-100 stack-detail")
    result = route_event_notification(conn, box, account=account, settings=settings, event=event)
    assert result == {"user@example.com": "sent", "admin@example.com": "sent"}
    user_mail = next(item for item in sent if item["recipient"] == "user@example.com")
    admin_mail = next(item for item in sent if item["recipient"] == "admin@example.com")
    assert "需要完成验证码" in user_mail["subject"]
    assert "legacy_signin" not in user_mail["body"] and "retcode" not in user_mail["body"] and "事件类型" not in user_mail["body"]
    assert "模块" in admin_mail["body"] and "内部说明" in admin_mail["body"] and "legacy_signin/bbs" in admin_mail["body"] and "retcode=-100" in admin_mail["body"]
    conn.close()
