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


def login(client: TestClient) -> str:
    response = client.post("/api/auth/login", json={"username": "admin", "password": "correct-horse"})
    assert response.status_code == 200
    return response.json()["csrf_token"]


def test_accounts_require_login(client: TestClient):
    assert client.get("/api/accounts").status_code == 401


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
