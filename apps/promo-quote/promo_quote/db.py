"""SQLite 연결과 스키마."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    business_no TEXT NOT NULL DEFAULT '',
    ceo_name TEXT NOT NULL DEFAULT '',
    manager_name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    memo TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '기타',
    spec TEXT NOT NULL DEFAULT '',
    colors TEXT NOT NULL DEFAULT '',
    moq INTEGER NOT NULL DEFAULT 1,
    base_price INTEGER NOT NULL DEFAULT 0,
    print_methods TEXT NOT NULL DEFAULT '',
    plate_cost INTEGER NOT NULL DEFAULT 0,
    lead_days INTEGER NOT NULL DEFAULT 7,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quote_no TEXT NOT NULL UNIQUE,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT '작성중',
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quote_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quote_id INTEGER NOT NULL REFERENCES quotes(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    change_note TEXT NOT NULL DEFAULT '',
    quote_date TEXT NOT NULL,
    valid_until TEXT NOT NULL DEFAULT '',
    manager_name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '작성중',
    memo TEXT NOT NULL DEFAULT '',
    client_snapshot TEXT NOT NULL DEFAULT '{}',
    contact_id INTEGER REFERENCES client_contacts(id) ON DELETE SET NULL,
    contact_name TEXT NOT NULL DEFAULT '',
    contact_email TEXT NOT NULL DEFAULT '',
    supply_total INTEGER NOT NULL DEFAULT 0,
    vat_total INTEGER NOT NULL DEFAULT 0,
    grand_total INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE (quote_id, version)
);

CREATE TABLE IF NOT EXISTS client_contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    memo TEXT NOT NULL DEFAULT '',
    is_primary INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER REFERENCES clients(id) ON DELETE SET NULL,
    contact_id INTEGER REFERENCES client_contacts(id) ON DELETE SET NULL,
    direction TEXT NOT NULL DEFAULT 'received',
    sender TEXT NOT NULL DEFAULT '',
    recipients TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    sent_at TEXT NOT NULL DEFAULT '',
    folder TEXT NOT NULL DEFAULT '',
    naver_message_id TEXT,
    attachments TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quote_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id INTEGER NOT NULL REFERENCES quote_versions(id) ON DELETE CASCADE,
    line_no INTEGER NOT NULL DEFAULT 0,
    name TEXT NOT NULL DEFAULT '',
    spec TEXT NOT NULL DEFAULT '',
    print_method TEXT NOT NULL DEFAULT '',
    quantity INTEGER NOT NULL DEFAULT 0,
    unit_price INTEGER NOT NULL DEFAULT 0,
    supply_amount INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS quote_extras (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id INTEGER NOT NULL REFERENCES quote_versions(id) ON DELETE CASCADE,
    line_no INTEGER NOT NULL DEFAULT 0,
    label TEXT NOT NULL DEFAULT '',
    amount INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    client_id INTEGER REFERENCES clients(id) ON DELETE SET NULL,
    quote_id INTEGER REFERENCES quotes(id) ON DELETE SET NULL,
    stage TEXT NOT NULL DEFAULT '시안확인',
    start_date TEXT NOT NULL DEFAULT '',
    due_date TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '예정',
    manager_name TEXT NOT NULL DEFAULT '',
    memo TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_quote_versions_quote ON quote_versions (quote_id, version);
CREATE INDEX IF NOT EXISTS idx_quote_items_version ON quote_items (version_id);
CREATE INDEX IF NOT EXISTS idx_quote_extras_version ON quote_extras (version_id);
CREATE INDEX IF NOT EXISTS idx_quotes_client ON quotes (client_id);
CREATE INDEX IF NOT EXISTS idx_schedules_due ON schedules (due_date);
CREATE INDEX IF NOT EXISTS idx_products_category ON products (category);
CREATE INDEX IF NOT EXISTS idx_client_contacts_client ON client_contacts (client_id, is_primary);
CREATE INDEX IF NOT EXISTS idx_emails_client ON emails (client_id, sent_at);
CREATE INDEX IF NOT EXISTS idx_emails_contact ON emails (contact_id, sent_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_emails_naver_message
    ON emails (naver_message_id)
    WHERE naver_message_id IS NOT NULL AND naver_message_id <> '';
"""

# 기존 DB에 새 컬럼을 더합니다(CREATE TABLE IF NOT EXISTS는 이미 있는 표를 바꾸지 않음).
MIGRATIONS = {
    "quote_versions": {
        "contact_id": "INTEGER",
        "contact_name": "TEXT NOT NULL DEFAULT ''",
        "contact_email": "TEXT NOT NULL DEFAULT ''",
    },
}


def connect(path: str) -> sqlite3.Connection:
    """파일 경로로 SQLite 연결을 만듭니다."""
    Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    """요청 컨텍스트 동안 재사용하는 연결."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(exc: BaseException | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _migrate(conn: sqlite3.Connection) -> None:
    for table, columns in MIGRATIONS.items():
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, ddl in columns.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
    conn.commit()


def init_db(path: str | None = None) -> None:
    if path is None:
        conn = get_db()
        conn.executescript(SCHEMA)
        _migrate(conn)
    else:
        conn = connect(path)
        try:
            conn.executescript(SCHEMA)
            _migrate(conn)
        finally:
            conn.close()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()
