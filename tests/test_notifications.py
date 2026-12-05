from cryptography.fernet import Fernet

from mhy_web.db import connect, init_db
from mhy_web.notifier import event_from_account_row, route_event_notification
from mhy_web.repository import (
    create_account,
    get_account_row,
    get_notification_settings_row,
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
