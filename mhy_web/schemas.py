"""Pydantic API schemas. Sensitive values are accepted as input but never echoed back."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


def default_task_config() -> dict[str, Any]:
    return {
        "mihoyobbs": {"enable": True, "checkin": True, "checkin_list": [5, 2]},
        "games": {
            "cn": {
                "enable": True,
                "genshin": {"checkin": True},
                "honkai2": {"checkin": False},
                "honkai3rd": {"checkin": False},
                "tears_of_themis": {"checkin": False},
                "honkai_sr": {"checkin": False},
                "zzz": {"checkin": False},
                "planet": {"checkin": False},
            },
            "os": {
                "enable": False,
                "genshin": {"checkin": False},
                "honkai3rd": {"checkin": False},
                "tears_of_themis": {"checkin": False},
                "honkai_sr": {"checkin": False},
                "zzz": {"checkin": False},
                "planet": {"checkin": False},
            },
        },
        "cloud_games": {
            "cn": {
                "enable": False,
                "genshin": {"enable": False},
                "zzz": {"enable": False},
            },
            "os": {"enable": False, "genshin": {"enable": False}},
        },
        "web_activity": {"enable": False, "activities": []},
    }


def default_device_config() -> dict[str, Any]:
    return {"name": "Xiaomi MI 6", "model": "Mi 6", "id": "", "fp": ""}


class LoginIn(BaseModel):
    username: str
    password: str


class LoginOut(BaseModel):
    ok: bool
    csrf_token: str | None = None
    role: Literal["admin", "user"] | None = None
    username: str | None = None


class WebUserCreateIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=256)
    role: Literal["admin", "user"] = "user"


class WebUserPatchIn(BaseModel):
    password: str | None = Field(default=None, min_length=8, max_length=256)
    role: Literal["admin", "user"] | None = None
    enabled: bool | None = None


class WebUserOut(BaseModel):
    id: int
    username: str
    role: Literal["admin", "user"]
    enabled: bool
    created_at: str
    updated_at: str
    last_login_at: str | None


class CredentialsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cn_cookie: str | None = None
    stoken: str | None = None
    os_cookie: str | None = None
    uid: str | None = None
    stuid: str | None = None
    mid: str | None = None
    cloud_genshin_cn_token: str | None = None
    cloud_zzz_cn_token: str | None = None
    cloud_genshin_os_token: str | None = None


class AccountCreateIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    credentials: CredentialsIn | None = None
    device: dict[str, Any] = Field(default_factory=default_device_config)
    task_config: dict[str, Any] = Field(default_factory=default_task_config)
    notify_email_enabled: bool = False
    notify_email: EmailStr | None = None
    notify_on_failure: bool = True
    notify_on_captcha: bool = True
    notify_on_credential_expired: bool = True
    notify_on_success: bool = False


class AccountPatchIn(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    enabled: bool | None = None
    credentials: CredentialsIn | None = None
    credentials_confirmed: bool = False
    device: dict[str, Any] | None = None
    task_config: dict[str, Any] | None = None
    notify_email_enabled: bool | None = None
    notify_email: EmailStr | None = None
    notify_on_failure: bool | None = None
    notify_on_captcha: bool | None = None
    notify_on_credential_expired: bool | None = None
    notify_on_success: bool | None = None


class AccountOut(BaseModel):
    id: int
    display_name: str
    created_by: str
    enabled: bool
    uid_masked: str
    stuid_masked: str
    mid_masked: str
    has_cn_cookie: bool
    has_stoken: bool
    has_os_cookie: bool
    cloud_token_status: dict[str, bool]
    device: dict[str, Any]
    task_config: dict[str, Any]
    notify_email_enabled: bool
    notify_email: str | None
    notify_on_failure: bool
    notify_on_captcha: bool
    notify_on_credential_expired: bool
    notify_on_success: bool
    created_at: str
    updated_at: str
    last_run_at: str | None
    last_status: str | None
    last_error_type: str | None


class CredentialValidationOut(BaseModel):
    ok: bool
    checks: dict[str, str]


class NotificationSettingsIn(BaseModel):
    smtp_host: str | None = None
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool | None = None
    smtp_from: str | None = None
    admin_notify_enabled: bool | None = None
    admin_notify_email: EmailStr | None = None
    admin_notify_on_failure: bool | None = None
    admin_notify_on_captcha: bool | None = None
    admin_notify_on_credential_expired: bool | None = None
    admin_notify_digest: bool | None = None
    rate_limit_minutes: int | None = Field(default=None, ge=1, le=10080)


class NotificationSettingsOut(BaseModel):
    smtp_host: str
    smtp_port: int
    smtp_username: str
    has_smtp_password: bool
    smtp_use_tls: bool
    smtp_from: str
    admin_notify_enabled: bool
    admin_notify_email: str
    admin_notify_on_failure: bool
    admin_notify_on_captcha: bool
    admin_notify_on_credential_expired: bool
    admin_notify_digest: bool
    rate_limit_minutes: int
    updated_at: str


class QrLoginCreateIn(BaseModel):
    flow: Literal["app", "app_bbs", "web"] = "app_bbs"
    display_name: str | None = Field(default=None, min_length=1, max_length=80)


class QrLoginCreateOut(BaseModel):
    session_id: int
    flow: str
    qr_url: str
    status: str


class QrLoginStatusOut(BaseModel):
    session_id: int
    status: str
    message: str = ""
    credential_keys: list[str] = Field(default_factory=list)
    uid: str = ""


class AuditLogOut(BaseModel):
    id: int
    actor: str
    action: str
    target_type: str
    target_id: str
    target_label: str
    ip: str
    detail: dict[str, Any]
    created_at: str


class NotificationEventOut(BaseModel):
    id: int
    account_id: int | None
    account_display_name: str
    event_type: str
    recipient: str
    status: str
    error_message_safe: str | None
    created_at: str


class NotificationTestIn(BaseModel):
    recipient: EmailStr


class RunOut(BaseModel):
    id: int
    account_id: int
    status: str
    summary: dict[str, Any]
    error_type: str | None
    error_message_safe: str | None
    output_tail_safe: str
    started_at: str
    finished_at: str | None
    duration_ms: int | None
    trigger_type: str
