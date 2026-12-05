from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS devices(
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL UNIQUE,
          online TEXT NOT NULL DEFAULT '是',
          last_seen TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS policy(
          id INTEGER PRIMARY KEY CHECK(id=1),
          buffer_cap INTEGER NOT NULL,
          soft_water INTEGER NOT NULL,
          hard_water INTEGER NOT NULL,
          backpressure TEXT NOT NULL,
          downsample_n INTEGER NOT NULL,
          replay_window_sec INTEGER NOT NULL,
          frozen TEXT NOT NULL DEFAULT '否'
        );
        CREATE TABLE IF NOT EXISTS buffer_rows(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          device_id INTEGER NOT NULL,
          seq INTEGER NOT NULL,
          payload TEXT NOT NULL,
          status TEXT NOT NULL,
          at TEXT NOT NULL,
          UNIQUE(device_id, seq)
        );
        CREATE TABLE IF NOT EXISTS disconnects(
          device_id INTEGER PRIMARY KEY,
          since TEXT,
          pending INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS acks(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          device_id INTEGER NOT NULL,
          seq INTEGER NOT NULL,
          cloud_ref TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS half_ingest(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          device_id INTEGER NOT NULL,
          payload TEXT NOT NULL,
          status TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          device_id INTEGER,
          kind TEXT NOT NULL,
          detail TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS verify_proj(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          kind TEXT NOT NULL,
          projection TEXT NOT NULL,
          at TEXT NOT NULL
        );
        """
    )
    _ensure_columns(conn, "policy", [
        ("half_listen", "TEXT NOT NULL DEFAULT '跟起抄'"),
    ])
    _ensure_columns(conn, "half_ingest", [
        ("start_depth", "INTEGER"),
        ("start_hard_water", "INTEGER"),
        ("finish_hard_water", "INTEGER"),
        ("listen_mode", "TEXT"),
        ("close_reason", "TEXT"),
    ])


def _ensure_columns(conn: sqlite3.Connection, table: str, columns: list[tuple[str, str]]) -> None:
    """SQLite 无 ADD COLUMN IF NOT EXISTS，按 PRAGMA table_info 幂等补列。"""
    existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    for name, ddl in columns:
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
