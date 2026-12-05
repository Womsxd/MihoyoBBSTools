"""SQLite persistence helpers for the community web service."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 1


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(database_path: str | Path) -> sqlite3.Connection:
    path = Path(database_path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


@contextmanager
def connection(database_path: str | Path) -> Iterator[sqlite3.Connection]:
    conn = connect(database_path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS schema_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS web_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'user')),
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_login_at TEXT
        );

        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            display_name TEXT NOT NULL,
            created_by TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1,
            uid TEXT NOT NULL DEFAULT '',
            stuid TEXT NOT NULL DEFAULT '',
            mid TEXT NOT NULL DEFAULT '',
            cn_cookie_enc TEXT NOT NULL DEFAULT '',
            stoken_enc TEXT NOT NULL DEFAULT '',
            os_cookie_enc TEXT NOT NULL DEFAULT '',
            cloud_tokens_enc_json TEXT NOT NULL DEFAULT '',
            cloud_token_keys TEXT NOT NULL DEFAULT '',
            device_json TEXT NOT NULL DEFAULT '{}',
            task_config_json TEXT NOT NULL DEFAULT '{}',
            notify_email_enabled INTEGER NOT NULL DEFAULT 0,
            notify_email TEXT NOT NULL DEFAULT '',
            notify_on_failure INTEGER NOT NULL DEFAULT 1,
            notify_on_captcha INTEGER NOT NULL DEFAULT 1,
            notify_on_credential_expired INTEGER NOT NULL DEFAULT 1,
            notify_on_success INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_login_at TEXT,
            last_run_at TEXT,
            last_status TEXT,
            last_error_type TEXT
        );

        CREATE TABLE IF NOT EXISTS run_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            status TEXT NOT NULL,
            summary_json TEXT NOT NULL DEFAULT '{}',
            error_type TEXT,
            error_message_safe TEXT,
            output_tail_safe TEXT NOT NULL DEFAULT '',
            started_at TEXT NOT NULL,
            finished_at TEXT,
            duration_ms INTEGER,
            trigger_type TEXT NOT NULL DEFAULT 'manual'
        );

        CREATE TABLE IF NOT EXISTS notification_settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            smtp_host TEXT NOT NULL DEFAULT '',
            smtp_port INTEGER NOT NULL DEFAULT 465,
            smtp_username TEXT NOT NULL DEFAULT '',
            smtp_password_enc TEXT NOT NULL DEFAULT '',
            smtp_use_tls INTEGER NOT NULL DEFAULT 1,
            smtp_from TEXT NOT NULL DEFAULT '',
            admin_notify_enabled INTEGER NOT NULL DEFAULT 0,
            admin_notify_email TEXT NOT NULL DEFAULT '',
            admin_notify_on_failure INTEGER NOT NULL DEFAULT 1,
            admin_notify_on_captcha INTEGER NOT NULL DEFAULT 1,
            admin_notify_on_credential_expired INTEGER NOT NULL DEFAULT 1,
            admin_notify_digest INTEGER NOT NULL DEFAULT 0,
            rate_limit_minutes INTEGER NOT NULL DEFAULT 360,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS login_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            flow TEXT NOT NULL,
            ticket TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL,
            qr_url TEXT NOT NULL DEFAULT '',
            device_id TEXT NOT NULL DEFAULT '',
            credentials_enc_json TEXT NOT NULL DEFAULT '',
            created_by TEXT NOT NULL DEFAULT '',
            result_account_id INTEGER REFERENCES accounts(id) ON DELETE SET NULL,
            error_message_safe TEXT,
            created_at TEXT NOT NULL,
            expires_at TEXT
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL DEFAULT '',
            target_id TEXT NOT NULL DEFAULT '',
            ip TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            detail_json_safe TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS notification_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER REFERENCES accounts(id) ON DELETE CASCADE,
            event_type TEXT NOT NULL,
            recipient TEXT NOT NULL,
            status TEXT NOT NULL,
            error_message_safe TEXT,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_run_records_account ON run_records(account_id, started_at DESC);
        CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_notification_events_rate ON notification_events(account_id, event_type, recipient, created_at DESC);
        """
    )
    login_columns = {row[1] for row in conn.execute("PRAGMA table_info(login_sessions)").fetchall()}
    if "device_id" not in login_columns:
        conn.execute("ALTER TABLE login_sessions ADD COLUMN device_id TEXT NOT NULL DEFAULT ''")
    if "credentials_enc_json" not in login_columns:
        conn.execute("ALTER TABLE login_sessions ADD COLUMN credentials_enc_json TEXT NOT NULL DEFAULT ''")
    if "display_name" not in login_columns:
        conn.execute("ALTER TABLE login_sessions ADD COLUMN display_name TEXT NOT NULL DEFAULT ''")
    if "created_by" not in login_columns:
        conn.execute("ALTER TABLE login_sessions ADD COLUMN created_by TEXT NOT NULL DEFAULT ''")

    account_columns = {row[1] for row in conn.execute("PRAGMA table_info(accounts)").fetchall()}
    if "cloud_token_keys" not in account_columns:
        conn.execute("ALTER TABLE accounts ADD COLUMN cloud_token_keys TEXT NOT NULL DEFAULT ''")
    if "created_by" not in account_columns:
        conn.execute("ALTER TABLE accounts ADD COLUMN created_by TEXT NOT NULL DEFAULT ''")

    now = utcnow()
    if conn.execute("SELECT id FROM notification_settings WHERE id = 1").fetchone() is None:
        conn.execute(
            "INSERT OR IGNORE INTO notification_settings(id, updated_at) VALUES(1, ?)",
            (now,),
        )
    conn.execute(
        "INSERT OR REPLACE INTO schema_meta(key, value) VALUES('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
