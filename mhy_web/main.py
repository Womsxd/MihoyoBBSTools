"""FastAPI application for the community sign-in management service."""

from __future__ import annotations

import io
import json
import sqlite3
import warnings

import segno
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Iterator

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .auth import clear_session, client_ip, establish_session, require_admin, require_auth, require_csrf
from .db import connect, init_db, utcnow
from .notifier import send_admin_daily_digest, send_email, smtp_password_for_settings
from .users import authenticate_user, create_user, ensure_bootstrap_admin, list_users, update_user
from .repository import (
    add_audit_log,
    canonical_display_name,
    create_account,
    delete_account,
    get_account,
    get_account_row,
    get_notification_settings_row,
    list_accounts,
    list_runs,
    notification_settings_to_out,
    update_account,
    update_notification_settings,
    validate_account_credentials,
    validate_display_name_available,
)
from .qr_login import complete_cookies, create_qr, format_cookie, new_device_id, query_qr
from .runner import RunnerManager
from .schemas import (
    AccountCreateIn,
    AccountOut,
    AccountPatchIn,
    AuditLogOut,
    CredentialValidationOut,
    LoginIn,
    LoginOut,
    NotificationEventOut,
    NotificationSettingsIn,
    NotificationSettingsOut,
    NotificationTestIn,
    QrLoginCreateIn,
    QrLoginCreateOut,
    QrLoginStatusOut,
    RunOut,
    WebUserCreateIn,
    WebUserOut,
    default_device_config,
    WebUserPatchIn,
)
from .security import SecretBox
from .settings import Settings, get_settings

PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"


def create_app(
    *,
    settings: Settings | None = None,
    database_path: str | Path | None = None,
    secret_box: SecretBox | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    db_path = Path(database_path or settings.database_path)
    box = secret_box or SecretBox.from_keys(
        settings.secret_key_ring,
        allow_ephemeral=not settings.is_production,
    )
    if box.ephemeral:
        warnings.warn(
            "MHY_SECRET_KEY 未配置，当前使用临时开发密钥；重启后已保存凭据将无法解密。",
            RuntimeWarning,
            stacklevel=2,
        )

    conn = connect(db_path)
    try:
        init_db(conn)
        ensure_bootstrap_admin(conn, settings.admin_username, settings.admin_password)
        conn.commit()
    finally:
        conn.close()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        _app.state.runner.shutdown()

    app = FastAPI(title="MihoyoBBSTools Community", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        same_site="lax",
        https_only=settings.is_production,
        max_age=60 * 60 * 12,
    )
    app.state.settings = settings
    app.state.database_path = db_path
    app.state.secret_box = box
    app.state.runner = RunnerManager(db_path, settings, box)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    def get_db() -> Iterator[sqlite3.Connection]:
        conn = connect(db_path)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/admin", include_in_schema=False)
    def admin_index(actor: str = Depends(require_admin)) -> FileResponse:
        return FileResponse(STATIC_DIR / "admin.html")

    @app.post("/api/auth/login", response_model=LoginOut)
    def login(payload: LoginIn, request: Request, conn: sqlite3.Connection = Depends(get_db)) -> LoginOut:
        user = authenticate_user(conn, payload.username, payload.password)
        if not user:
            add_audit_log(conn, actor=payload.username or "unknown", action="auth.login_failed", ip=client_ip(request))
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
        token = establish_session(request, user["username"], user["role"])
        add_audit_log(conn, actor=user["username"], action="auth.login", ip=client_ip(request), detail={"role": user["role"]})
        return LoginOut(ok=True, csrf_token=token, role=user["role"], username=user["username"])

    @app.post("/api/auth/logout", response_model=LoginOut)
    def logout(
        request: Request,
        actor: str = Depends(require_auth),
        _: None = Depends(require_csrf),
    ) -> LoginOut:
        clear_session(request)
        return LoginOut(ok=True)

    @app.get("/api/auth/session", response_model=LoginOut)
    def session_state(request: Request) -> LoginOut:
        role = request.session.get("role")
        if not request.session.get("authenticated") or role not in {"admin", "user"}:
            return LoginOut(ok=False)
        return LoginOut(ok=True, csrf_token=request.session.get("csrf_token"), role=role, username=request.session.get("actor"))

    @app.get("/api/accounts", response_model=list[AccountOut])
    def api_list_accounts(
        request: Request,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
    ) -> list[AccountOut]:
        add_audit_log(conn, actor=actor, action="account.list", ip=client_ip(request))
        return list_accounts(conn, box)

    @app.post("/api/accounts/manual", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
    def api_create_account(
        payload: AccountCreateIn,
        request: Request,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
        _: None = Depends(require_csrf),
    ) -> AccountOut:
        try:
            account_id = create_account(conn, box, payload, created_by=actor)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        add_audit_log(
            conn,
            actor=actor,
            action="account.create",
            target_type="account",
            target_id=str(account_id),
            ip=client_ip(request),
            detail={"display_name": canonical_display_name(payload.display_name)},
        )
        account = get_account(conn, box, account_id)
        assert account is not None
        return account

    @app.get("/api/accounts/{account_id}", response_model=AccountOut)
    def api_get_account(
        account_id: int,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
    ) -> AccountOut:
        account = get_account(conn, box, account_id)
        if not account:
            raise HTTPException(status_code=404, detail="账号不存在")
        add_audit_log(conn, actor=actor, action="account.view", target_type="account", target_id=str(account_id))
        return account

    @app.patch("/api/accounts/{account_id}", response_model=AccountOut)
    def api_update_account(
        account_id: int,
        payload: AccountPatchIn,
        request: Request,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
        _: None = Depends(require_csrf),
    ) -> AccountOut:
        if payload.credentials is not None and not payload.credentials_confirmed:
            raise HTTPException(status_code=400, detail="修改凭据必须显式确认；请勾选“确认更改凭据”后重试")
        existing_row = get_account_row(conn, account_id)
        if not existing_row:
            raise HTTPException(status_code=404, detail="账号不存在")
        try:
            update_account(conn, box, account_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        add_audit_log(
            conn,
            actor=actor,
            action="account.update",
            target_type="account",
            target_id=str(account_id),
            ip=client_ip(request),
            detail={"display_name": canonical_display_name(payload.display_name) if payload.display_name else existing_row["display_name"], "fields": sorted(payload.model_dump(exclude_unset=True)), "credentials_changed": payload.credentials is not None},
        )
        account = get_account(conn, box, account_id)
        assert account is not None
        return account

    @app.delete("/api/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
    def api_delete_account(
        account_id: int,
        request: Request,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
        _: None = Depends(require_csrf),
    ) -> Response:
        row = get_account_row(conn, account_id)
        if not row:
            raise HTTPException(status_code=404, detail="账号不存在")
        delete_account(conn, account_id)
        add_audit_log(
            conn,
            actor=actor,
            action="account.delete",
            target_type="account",
            target_id=str(account_id),
            ip=client_ip(request),
            detail={"display_name": row["display_name"]},
        )
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post("/api/accounts/{account_id}/validate-credentials", response_model=CredentialValidationOut)
    def api_validate_credentials(
        account_id: int,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
        _: None = Depends(require_csrf),
    ) -> CredentialValidationOut:
        row = get_account_row(conn, account_id)
        if not row:
            raise HTTPException(status_code=404, detail="账号不存在")
        checks = validate_account_credentials(box, row)
        return CredentialValidationOut(ok=checks.get("cn_cookie") == "ok" and checks.get("stoken") == "ok", checks=checks)

    @app.post("/api/accounts/{account_id}/run", response_model=RunOut, status_code=status.HTTP_202_ACCEPTED)
    def api_run_account(
        account_id: int,
        request: Request,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
        _: None = Depends(require_csrf),
    ) -> RunOut:
        row = get_account_row(conn, account_id)
        if not row:
            raise HTTPException(status_code=404, detail="账号不存在")
        run_id = app.state.runner.start(account_id, "manual")
        add_audit_log(
            conn,
            actor=actor,
            action="account.run",
            target_type="account",
            target_id=str(account_id),
            ip=client_ip(request),
            detail={"run_id": run_id, "display_name": row["display_name"]},
        )
        conn.commit()
        rows = list_runs(conn, account_id, limit=1)
        return rows[0]

    @app.get("/api/accounts/{account_id}/runs", response_model=list[RunOut])
    def api_account_runs(
        account_id: int,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
    ) -> list[RunOut]:
        if not get_account_row(conn, account_id):
            raise HTTPException(status_code=404, detail="账号不存在")
        return list_runs(conn, account_id)

    @app.get("/api/runs/{run_id}", response_model=RunOut)
    def api_get_run(
        run_id: int,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
    ) -> RunOut:
        runs = [run for run in list_runs(conn, None, limit=500) if run.id == run_id]
        if not runs:
            raise HTTPException(status_code=404, detail="运行记录不存在")
        return runs[0]


    @app.post("/api/auth/mihoyo/qr", response_model=QrLoginCreateOut, status_code=status.HTTP_201_CREATED)
    def api_create_mihoyo_qr(
        payload: QrLoginCreateIn,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
        _: None = Depends(require_csrf),
    ) -> QrLoginCreateOut:
        display_name = ""
        if payload.display_name:
            try:
                display_name = validate_display_name_available(conn, payload.display_name)
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        device_id = new_device_id()
        result = create_qr(payload.flow, device_id)
        if not result.get("ok") or not result.get("ticket") or not result.get("qr_url"):
            raise HTTPException(status_code=502, detail=result.get("message") or "二维码创建失败")
        now = utcnow()
        cur = conn.execute(
            "INSERT INTO login_sessions(flow, ticket, status, qr_url, device_id, display_name, created_by, created_at) VALUES(?, ?, 'created', ?, ?, ?, ?, ?)",
            (payload.flow, result["ticket"], result["qr_url"], device_id, display_name, actor, now),
        )
        return QrLoginCreateOut(session_id=int(cur.lastrowid), flow=payload.flow, qr_url=result["qr_url"], status="created")

    @app.get("/api/auth/mihoyo/qr/{session_id}/status", response_model=QrLoginStatusOut)
    def api_query_mihoyo_qr(
        session_id: int,
        request: Request,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_auth),
    ) -> QrLoginStatusOut:
        row = conn.execute("SELECT * FROM login_sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="扫码会话不存在")

        def persist_confirmed(payload: dict) -> tuple[int, list[str]]:
            cookies, errors = complete_cookies(payload.get("cookies", {}), payload.get("user_info", {}), row["device_id"])
            payload["cookies"] = cookies
            payload["exchange_errors"] = errors
            enc = box.encrypt_secret(json.dumps(payload, ensure_ascii=False))
            info = payload.get("user_info", {})
            aid = str(info.get("aid") or info.get("uid") or "")
            mid = str(info.get("mid") or cookies.get("ltmid_v2") or cookies.get("account_mid_v2") or "")
            credentials = {
                "uid": aid or None,
                "stuid": aid or None,
                "mid": mid or None,
                "cn_cookie": format_cookie(cookies) if cookies else None,
                "stoken": cookies.get("stoken_v2") or cookies.get("stoken") or None,
            }
            credentials = {key: value for key, value in credentials.items() if value}
            account_id = row["result_account_id"]
            device = default_device_config()
            if account_id:
                existing_account = get_account_row(conn, int(account_id))
                if existing_account:
                    device.update(json.loads(existing_account["device_json"] or "{}"))
            device["id"] = row["device_id"]
            if account_id:
                update_account(conn, box, int(account_id), AccountPatchIn(credentials=credentials, device=device))
            else:
                try:
                    account_id = create_account(conn, box, AccountCreateIn(
                        display_name=row["display_name"] or f"扫码用户{aid[-4:] if aid else ''}",
                        credentials=credentials,
                        device=device,
                    ), created_by=row["created_by"] if "created_by" in row.keys() else actor)
                except ValueError as exc:
                    raise HTTPException(status_code=409, detail=str(exc)) from exc
                conn.execute("UPDATE login_sessions SET result_account_id = ? WHERE id = ?", (account_id, session_id))
                created_row = get_account_row(conn, int(account_id))
                add_audit_log(
                    conn,
                    actor=row["created_by"] or actor,
                    action="account.create",
                    target_type="account",
                    target_id=str(account_id),
                    ip=client_ip(request),
                    detail={"display_name": created_row["display_name"] if created_row else "", "source": "qr_login"},
                )
            conn.execute("UPDATE login_sessions SET credentials_enc_json = ? WHERE id = ?", (enc, session_id))
            return int(account_id), errors

        if row["status"] == "confirmed" and row["credentials_enc_json"]:
            payload = json.loads(box.decrypt_secret(row["credentials_enc_json"]))
            cookies = payload.get("cookies", {})
            account = get_account_row(conn, int(row["result_account_id"])) if row["result_account_id"] else None
            device = json.loads(account["device_json"] or "{}") if account else {}
            identity_incomplete = account is None or not account["stuid"] or not account["mid"] or not device.get("id")
            if not (cookies.get("cookie_token") or cookies.get("cookie_token_v2")) or identity_incomplete:
                persist_confirmed(payload)
                payload = json.loads(box.decrypt_secret(conn.execute("SELECT credentials_enc_json FROM login_sessions WHERE id = ?", (session_id,)).fetchone()[0]))
            errors = payload.get("exchange_errors", [])
            message = "; ".join(errors)
            return QrLoginStatusOut(session_id=session_id, status="confirmed", message=message, credential_keys=sorted(payload.get("cookies", {})), uid=str(payload.get("user_info", {}).get("aid", "")))

        result = query_qr(row["flow"], row["device_id"], row["ticket"])
        new_status = str(result["status"])
        credential_keys = sorted(result.get("cookies", {}))
        message = str(result.get("message") or "")
        if new_status == "confirmed":
            payload = {"cookies": result.get("cookies", {}), "user_info": result.get("user_info", {})}
            _, errors = persist_confirmed(payload)
            credential_keys = sorted(payload.get("cookies", {}))
            if errors:
                message = "; ".join(errors)
        conn.execute("UPDATE login_sessions SET status = ?, error_message_safe = ? WHERE id = ?", (new_status, str(result.get("message") or ""), session_id))
        return QrLoginStatusOut(session_id=session_id, status=new_status, message=message, credential_keys=credential_keys, uid=str((result.get("user_info") or {}).get("aid", "")))

    @app.get("/api/auth/mihoyo/qr/{session_id}/image", include_in_schema=False)
    def api_mihoyo_qr_image(session_id: int, conn: sqlite3.Connection = Depends(get_db), actor: str = Depends(require_auth)) -> Response:
        row = conn.execute("SELECT qr_url FROM login_sessions WHERE id = ?", (session_id,)).fetchone()
        if not row or not row["qr_url"]:
            raise HTTPException(status_code=404, detail="二维码不存在")
        buf = io.BytesIO(); segno.make(row["qr_url"]).save(buf, kind="png", scale=6, border=2)
        return Response(content=buf.getvalue(), media_type="image/png")

    @app.get("/api/admin/notification-events", response_model=list[NotificationEventOut])
    def api_list_notification_events(
        limit: int = 50,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_admin),
    ) -> list[NotificationEventOut]:
        rows = conn.execute(
            """
            SELECT e.*, COALESCE(a.display_name, '系统/未知账号') AS account_display_name
            FROM notification_events e
            LEFT JOIN accounts a ON a.id = e.account_id
            ORDER BY e.id DESC
            LIMIT ?
            """,
            (max(1, min(limit, 200)),),
        ).fetchall()
        return [
            NotificationEventOut(
                id=row["id"], account_id=row["account_id"], account_display_name=row["account_display_name"],
                event_type=row["event_type"], recipient=row["recipient"], status=row["status"],
                error_message_safe=row["error_message_safe"], created_at=row["created_at"],
            )
            for row in rows
        ]

    @app.get("/api/admin/audit-logs", response_model=list[AuditLogOut])
    def api_list_audit_logs(
        limit: int = 100,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_admin),
    ) -> list[AuditLogOut]:
        rows = conn.execute(
            """
            SELECT l.*,
                COALESCE(
                    NULLIF(json_extract(l.detail_json_safe, '$.display_name'), ''),
                    a.display_name,
                    CASE WHEN l.target_type = 'account' THEN '账号#' || l.target_id ELSE l.target_type || '#' || l.target_id END
                ) AS target_label
            FROM audit_logs l
            LEFT JOIN accounts a ON l.target_type = 'account' AND CAST(a.id AS TEXT) = l.target_id
            ORDER BY l.id DESC
            LIMIT ?
            """,
            (max(1, min(limit, 300)),),
        ).fetchall()
        return [
            AuditLogOut(
                id=row["id"], actor=row["actor"], action=row["action"], target_type=row["target_type"],
                target_id=row["target_id"], target_label=row["target_label"], ip=row["ip"], detail=json.loads(row["detail_json_safe"] or "{}"), created_at=row["created_at"],
            )
            for row in rows
        ]

    @app.get("/api/admin/users", response_model=list[WebUserOut])
    def api_list_web_users(
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_admin),
    ) -> list[WebUserOut]:
        return list_users(conn)

    @app.post("/api/admin/users", response_model=WebUserOut, status_code=status.HTTP_201_CREATED)
    def api_create_web_user(
        payload: WebUserCreateIn,
        request: Request,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_admin),
        _: None = Depends(require_csrf),
    ) -> WebUserOut:
        try:
            user = create_user(conn, payload)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        add_audit_log(
            conn,
            actor=actor,
            action="web_user.create",
            target_type="web_user",
            target_id=str(user.id),
            ip=client_ip(request),
            detail={"username": user.username, "role": user.role},
        )
        return user

    @app.patch("/api/admin/users/{user_id}", response_model=WebUserOut)
    def api_update_web_user(
        user_id: int,
        payload: WebUserPatchIn,
        request: Request,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_admin),
        _: None = Depends(require_csrf),
    ) -> WebUserOut:
        try:
            user = update_user(conn, user_id, payload)
        except PermissionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")
        add_audit_log(
            conn,
            actor=actor,
            action="web_user.update",
            target_type="web_user",
            target_id=str(user_id),
            ip=client_ip(request),
            detail={"role": user.role, "enabled": user.enabled, "password_reset": bool(payload.password)},
        )
        return user

    @app.get("/api/settings/notifications", response_model=NotificationSettingsOut)
    def api_get_notification_settings(
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_admin),
    ) -> NotificationSettingsOut:
        return notification_settings_to_out(get_notification_settings_row(conn))

    @app.patch("/api/settings/notifications", response_model=NotificationSettingsOut)
    def api_update_notification_settings(
        payload: NotificationSettingsIn,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_admin),
        _: None = Depends(require_csrf),
    ) -> NotificationSettingsOut:
        update_notification_settings(conn, box, payload, settings.smtp_password)
        return notification_settings_to_out(get_notification_settings_row(conn))

    @app.post("/api/settings/notifications/digest")
    def api_send_notification_digest(
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_admin),
        _: None = Depends(require_csrf),
    ) -> dict[str, str]:
        row = get_notification_settings_row(conn)
        return {"status": send_admin_daily_digest(conn, box, settings=row, env_smtp_password=settings.smtp_password)}

    @app.post("/api/settings/notifications/test")
    def api_test_notification(
        payload: NotificationTestIn,
        conn: sqlite3.Connection = Depends(get_db),
        actor: str = Depends(require_admin),
        _: None = Depends(require_csrf),
    ) -> dict[str, str]:
        row = get_notification_settings_row(conn)
        try:
            send_email(
                host=row["smtp_host"],
                port=int(row["smtp_port"]),
                username=row["smtp_username"],
                password=smtp_password_for_settings(box, row, settings.smtp_password),
                use_tls=bool(row["smtp_use_tls"]),
                sender=row["smtp_from"],
                recipient=str(payload.recipient),
                subject="米游社签到平台测试邮件",
                body="这是一封测试邮件。邮件中不包含任何账号凭据。",
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"测试邮件发送失败：{exc.__class__.__name__}") from exc
        return {"status": "sent"}

    return app
