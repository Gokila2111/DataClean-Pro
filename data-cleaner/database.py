import sqlite3
import json
from datetime import datetime

DB_PATH = "data_cleaner.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,
    row_count INTEGER DEFAULT 0,
    columns TEXT DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL,
    data TEXT NOT NULL,
    is_duplicate INTEGER DEFAULT 0,
    has_missing INTEGER DEFAULT 0,
    is_clean INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS cleaning_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL,
    operation TEXT NOT NULL,
    records_affected INTEGER DEFAULT 0,
    performed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quality_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL,
    snapshot_type TEXT NOT NULL,
    total_records INTEGER DEFAULT 0,
    duplicate_records INTEGER DEFAULT 0,
    missing_value_records INTEGER DEFAULT 0,
    clean_records INTEGER DEFAULT 0,
    column_stats TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);
"""


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    conn.close()


def get_active_dataset(conn):
    row = conn.execute(
        "SELECT * FROM datasets ORDER BY uploaded_at DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def get_columns(conn, dataset_id):
    ds = conn.execute("SELECT columns FROM datasets WHERE id=?", (dataset_id,)).fetchone()
    if ds:
        return json.loads(ds["columns"])
    return []


def now_iso():
    return datetime.utcnow().isoformat()
