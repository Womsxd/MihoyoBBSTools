import sqlite3
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from mhy_web.main import create_app
from mhy_web.settings import Settings


@pytest.fixture()
def key() -> str:
    return Fernet.generate_key().decode()


@pytest.fixture()
def client(tmp_path: Path, key: str) -> TestClient:
    db_path = tmp_path / "test.db"
    settings = Settings(
        env="test",
        secret_key=key,
        secret_key_ring=(key,),
        admin_username="admin",
        admin_password="correct-horse",
        session_secret="test-session-secret",
        database_path=db_path,
        web_host="127.0.0.1",
        web_port=8000,
        smtp_password=None,
    )
    return TestClient(create_app(settings=settings, database_path=db_path))


def login(client: TestClient, username: str = "admin", password: str = "correct-horse") -> str:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()["csrf_token"]


def logout(client: TestClient, csrf: str):
    response = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200


def create_user(client: TestClient, admin_csrf: str, username: str = "friend", password: str = "user-password-1") -> dict:
    response = client.post(
        "/api/admin/users",
        json={"username": username, "password": password, "role": "user"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_accounts_require_login(client: TestClient):
    assert client.get("/api/accounts").status_code == 401


def test_signin_page_does_not_contain_admin_notification_markup(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert "SMTP 与管理员通知" not in response.text
    assert "notificationForm" not in response.text
    assert "userForm" not in response.text

    assert client.get("/admin").status_code == 401
    login(client)
    admin_response = client.get("/admin")
    assert admin_response.status_code == 200
    assert "SMTP 与管理员通知" in admin_response.text
    assert "notificationForm" in admin_response.text
    assert "userForm" in admin_response.text


def test_create_account_encrypts_credentials_and_never_echoes(client: TestClient, tmp_path: Path):
    csrf = login(client)
    payload = {
        "display_name": "小明",
        "credentials": {
            "cn_cookie": "cookie_token_v2=plain-secret; ltuid_v2=123;",
            "stoken": "stoken-secret",
            "stuid": "123456",
            "mid": "mid123",
            "cloud_genshin_cn_token": "cloud-secret",
        },
        "notify_email_enabled": True,
        "notify_email": "user@example.com",
    }
    response = client.post("/api/accounts/manual", json=payload, headers={"X-CSRF-Token": csrf})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["display_name"] == "小明"
    assert body["has_cn_cookie"] is True
    assert body["has_stoken"] is True
    assert body["cloud_token_status"]["cn_genshin"] is True
    serialized = response.text
    assert "plain-secret" not in serialized
    assert "stoken-secret" not in serialized
    assert "cloud-secret" not in serialized

    raw = sqlite3.connect(tmp_path / "test.db").execute("select cn_cookie_enc, stoken_enc, cloud_tokens_enc_json from accounts").fetchone()
    assert raw[0].startswith("enc:v1:")
    assert raw[1].startswith("enc:v1:")
    assert raw[2].startswith("enc:v1:")
    assert "plain-secret" not in "".join(raw)
    assert "stoken-secret" not in "".join(raw)
    assert "cloud-secret" not in "".join(raw)


def test_csrf_is_required_for_mutations(client: TestClient):
    login(client)
    response = client.post("/api/accounts/manual", json={"display_name": "无token"})
    assert response.status_code == 403


def test_notification_settings_encrypt_smtp_password(client: TestClient, tmp_path: Path):
    csrf = login(client)
    response = client.patch(
        "/api/settings/notifications",
        json={
            "smtp_host": "smtp.example.com",
            "smtp_port": 465,
            "smtp_username": "bot@example.com",
            "smtp_password": "smtp-secret",
            "smtp_from": "bot@example.com",
            "admin_notify_enabled": True,
            "admin_notify_email": "admin@example.com",
            "admin_notify_on_failure": True,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["has_smtp_password"] is True
    assert "smtp-secret" not in response.text
    raw = sqlite3.connect(tmp_path / "test.db").execute("select smtp_password_enc from notification_settings").fetchone()[0]
    assert raw.startswith("enc:v1:")
    assert "smtp-secret" not in raw


def test_login_returns_admin_role_and_session_contains_role(client: TestClient):
    csrf = login(client)
    response = client.get("/api/auth/session")
    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    assert response.json()["username"] == "admin"
    assert response.json()["csrf_token"] == csrf


def test_admin_can_manage_web_users(client: TestClient):
    admin_csrf = login(client)
    created = create_user(client, admin_csrf)
    assert created["username"] == "friend"
    assert created["role"] == "user"
    assert created["enabled"] is True
    assert "password" not in created

    users = client.get("/api/admin/users")
    assert users.status_code == 200
    assert {item["username"] for item in users.json()} == {"admin", "friend"}

    patch = client.patch(
        f"/api/admin/users/{created['id']}",
        json={"enabled": False},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert patch.status_code == 200
    assert patch.json()["enabled"] is False


def test_user_cannot_access_or_modify_notification_settings(client: TestClient):
    admin_csrf = login(client)
    create_user(client, admin_csrf)
    logout(client, admin_csrf)

    user_csrf = login(client, "friend", "user-password-1")
    assert client.get("/admin").status_code == 403
    assert client.get("/api/settings/notifications").status_code == 403
    assert client.patch(
        "/api/settings/notifications",
        json={"smtp_host": "smtp.example.com"},
        headers={"X-CSRF-Token": user_csrf},
    ).status_code == 403
    assert client.post(
        "/api/settings/notifications/test",
        json={"recipient": "user@example.com"},
        headers={"X-CSRF-Token": user_csrf},
    ).status_code == 403


def test_user_can_still_use_signin_account_api(client: TestClient):
    admin_csrf = login(client)
    create_user(client, admin_csrf)
    logout(client, admin_csrf)

    user_csrf = login(client, "friend", "user-password-1")
    response = client.post(
        "/api/accounts/manual",
        json={"display_name": "普通用户账号"},
        headers={"X-CSRF-Token": user_csrf},
    )
    assert response.status_code == 201, response.text
    assert response.json()["display_name"] == "普通用户账号"


def test_last_enabled_admin_cannot_be_demoted_or_disabled(client: TestClient):
    admin_csrf = login(client)
    users = client.get("/api/admin/users").json()
    admin_id = next(item["id"] for item in users if item["username"] == "admin")
    for payload in ({"role": "user"}, {"enabled": False}):
        response = client.patch(
            f"/api/admin/users/{admin_id}",
            json=payload,
            headers={"X-CSRF-Token": admin_csrf},
        )
        assert response.status_code == 400


def test_validate_credentials_returns_shape_checks_without_secret(client: TestClient):
    csrf = login(client)
    create = client.post(
        "/api/accounts/manual",
        json={
            "display_name": "验证用户",
            "credentials": {
                "cn_cookie": "cookie_token_v2=abc; ltuid_v2=1;",
                "stoken": "stoken-secret",
                "stuid": "1",
                "mid": "m",
            },
        },
        headers={"X-CSRF-Token": csrf},
    )
    account_id = create.json()["id"]
    response = client.post(f"/api/accounts/{account_id}/validate-credentials", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200
    assert response.json()["checks"]["cn_cookie"] == "ok"
    assert response.json()["checks"]["stoken"] == "ok"
    assert "stoken-secret" not in response.text


def test_manual_run_request_does_not_deadlock_sqlite(client: TestClient, monkeypatch):
    from mhy_web.runner import RunnerManager
    monkeypatch.setattr(RunnerManager, "_execute", lambda self, run_id, account_id: None)
    csrf = login(client)
    created = client.post(
        "/api/accounts/manual",
        json={"display_name": "运行测试", "credentials": {"cn_cookie": "cookie_token=x; ltuid=1;", "stoken": "s", "stuid": "1", "mid": "m"}},
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201, created.text
    response = client.post(f"/api/accounts/{created.json()['id']}/run", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 202, response.text


def test_edit_credential_guard_markup_and_script(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert "confirmCredentialChange" in response.text
    assert "确认更改凭据" in response.text
    assert "未勾选时，凭据字段保持当前设置" in response.text
    assert "当前 App 通道内部使用 App-BBS 产品身份" in response.text
    assert "方式一：扫码授权添加（推荐）" in response.text
    assert "方式二：手动填写凭据" in response.text
    assert "如果你不清楚如何填写 Cookie、SToken 或云游戏 Token" in response.text
    assert "如果你不清楚此处的用处，请忽略此处，无需修改" in response.text
    assert "国服游戏签到总开关" in response.text
    assert "国际服游戏签到总开关" in response.text
    assert "国服云游戏总开关" in response.text
    assert "国际服云游戏总开关" in response.text
    assert "独立网页活动模块" in response.text
    assert "task-tree" in response.text
    assert "这个配置并不是由你创建" not in response.text
    assert "不表示所有游戏都会签到" in response.text

    app_js = (Path(__file__).parents[1] / "mhy_web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "确定要编辑这个账号吗？" in app_js
    assert "credentials_confirmed = true" in app_js
    assert "这个配置并不是由你创建" in app_js


def test_patch_credentials_requires_explicit_confirmation(client: TestClient, tmp_path: Path):
    csrf = login(client)
    created = client.post(
        "/api/accounts/manual",
        json={"display_name": "防误改", "credentials": {"stoken": "original-stoken", "stuid": "1", "mid": "m"}},
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201, created.text
    account_id = created.json()["id"]

    db = sqlite3.connect(tmp_path / "test.db")
    before = db.execute("select stoken_enc, os_cookie_enc from accounts where id = ?", (account_id,)).fetchone()

    rejected = client.patch(
        f"/api/accounts/{account_id}",
        json={"credentials": {"os_cookie": "ltoken=os-secret"}},
        headers={"X-CSRF-Token": csrf},
    )
    assert rejected.status_code == 400
    assert "显式确认" in rejected.json()["detail"]
    assert db.execute("select stoken_enc, os_cookie_enc from accounts where id = ?", (account_id,)).fetchone() == before

    non_credential_patch = client.patch(
        f"/api/accounts/{account_id}",
        json={"display_name": "防误改-仅改展示名"},
        headers={"X-CSRF-Token": csrf},
    )
    assert non_credential_patch.status_code == 200, non_credential_patch.text

    confirmed = client.patch(
        f"/api/accounts/{account_id}",
        json={"credentials": {"os_cookie": "ltoken=os-secret"}, "credentials_confirmed": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["has_os_cookie"] is True
    after = db.execute("select stoken_enc, os_cookie_enc from accounts where id = ?", (account_id,)).fetchone()
    assert after[0] == before[0]
    assert after[1].startswith("enc:v1:")
    assert "os-secret" not in confirmed.text


def test_notification_events_are_admin_only(client: TestClient):
    admin_csrf = login(client)
    assert client.get("/api/admin/notification-events").status_code == 200
    create_user(client, admin_csrf)
    logout(client, admin_csrf)
    login(client, "friend", "user-password-1")
    assert client.get("/api/admin/notification-events").status_code == 403



def test_account_ownership_and_audit_logs(client: TestClient):
    csrf = login(client)
    created = client.post("/api/accounts/manual", json={"display_name": "归属测试"}, headers={"X-CSRF-Token": csrf})
    assert created.status_code == 201
    assert created.json()["created_by"] == "admin"
    audit = client.get("/api/admin/audit-logs")
    assert audit.status_code == 200
    actions = [row["action"] for row in audit.json()]
    assert "account.create" in actions and "auth.login" in actions
    assert all("password" not in str(row.get("detail", {})).lower() for row in audit.json())

    create_user(client, csrf)
    logout(client, csrf)
    login(client, "friend", "user-password-1")
    assert client.get("/api/admin/audit-logs").status_code == 403


def test_account_display_names_must_be_unique_for_manual_create_and_patch(client: TestClient):
    csrf = login(client)
    first = client.post("/api/accounts/manual", json={"display_name": "Alpha"}, headers={"X-CSRF-Token": csrf})
    assert first.status_code == 201, first.text

    duplicate = client.post("/api/accounts/manual", json={"display_name": " alpha  "}, headers={"X-CSRF-Token": csrf})
    assert duplicate.status_code == 409
    assert "展示名已存在" in duplicate.json()["detail"]

    second = client.post("/api/accounts/manual", json={"display_name": "Beta"}, headers={"X-CSRF-Token": csrf})
    assert second.status_code == 201, second.text
    patch_duplicate = client.patch(
        f"/api/accounts/{second.json()['id']}",
        json={"display_name": "ALPHA"},
        headers={"X-CSRF-Token": csrf},
    )
    assert patch_duplicate.status_code == 409
    patch_same = client.patch(
        f"/api/accounts/{second.json()['id']}",
        json={"display_name": "Beta"},
        headers={"X-CSRF-Token": csrf},
    )
    assert patch_same.status_code == 200


def test_scan_display_name_must_be_unique(client: TestClient):
    csrf = login(client)
    created = client.post("/api/accounts/manual", json={"display_name": "扫码占位"}, headers={"X-CSRF-Token": csrf})
    assert created.status_code == 201
    duplicate = client.post(
        "/api/auth/mihoyo/qr",
        json={"flow": "app_bbs", "display_name": " 扫码占位 "},
        headers={"X-CSRF-Token": csrf},
    )
    assert duplicate.status_code == 409
    assert "展示名已存在" in duplicate.json()["detail"]


def test_audit_log_target_uses_account_display_name(client: TestClient):
    csrf = login(client)
    created = client.post("/api/accounts/manual", json={"display_name": "审计显示名"}, headers={"X-CSRF-Token": csrf})
    assert created.status_code == 201
    audit = client.get("/api/admin/audit-logs")
    assert audit.status_code == 200
    create_row = next(row for row in audit.json() if row["action"] == "account.create")
    assert create_row["target_label"] == "审计显示名"
    assert "account#" not in create_row["target_label"]
