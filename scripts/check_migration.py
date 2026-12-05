#!/usr/bin/env python3
"""验证旧版 schema（无听法列、无起手/收口水位格）能幂等迁移，且旧半缓行不丢。"""
import os
import sqlite3

DB = "/tmp/q-old2.db"
if os.path.exists(DB):
    os.remove(DB)

c = sqlite3.connect(DB)
c.executescript(
    """
    CREATE TABLE devices(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
      online TEXT NOT NULL DEFAULT '是', last_seen TEXT NOT NULL);
    CREATE TABLE policy(id INTEGER PRIMARY KEY CHECK(id=1), buffer_cap INTEGER NOT NULL,
      soft_water INTEGER NOT NULL, hard_water INTEGER NOT NULL, backpressure TEXT NOT NULL,
      downsample_n INTEGER NOT NULL, replay_window_sec INTEGER NOT NULL, frozen TEXT NOT NULL DEFAULT '否');
    CREATE TABLE buffer_rows(id INTEGER PRIMARY KEY AUTOINCREMENT, device_id INTEGER NOT NULL,
      seq INTEGER NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, at TEXT NOT NULL,
      UNIQUE(device_id, seq));
    CREATE TABLE disconnects(device_id INTEGER PRIMARY KEY, since TEXT, pending INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE acks(id INTEGER PRIMARY KEY AUTOINCREMENT, device_id INTEGER NOT NULL, seq INTEGER NOT NULL,
      cloud_ref TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE half_ingest(id INTEGER PRIMARY KEY AUTOINCREMENT, device_id INTEGER NOT NULL,
      payload TEXT NOT NULL, status TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, device_id INTEGER, kind TEXT NOT NULL,
      detail TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE verify_proj(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
      projection TEXT NOT NULL, at TEXT NOT NULL);
    INSERT INTO devices VALUES (1,'脊端甲','是','t'),(2,'脊端乙','是','t');
    INSERT INTO policy VALUES (1,40,20,30,'丢弃',3,120,'否');
    INSERT INTO disconnects VALUES (1,NULL,0),(2,NULL,0);
    INSERT INTO buffer_rows(device_id,seq,payload,status,at) VALUES
      (1,1,'温21.0','在缓','t'),(1,2,'温21.2','在缓','t');
    INSERT INTO half_ingest(device_id,payload,status,at) VALUES (1,'老半缓','进行中','t');
    """
)
c.commit()
c.close()
print("old-schema db prepared:", DB)

os.environ["TELEMRIDGE_DB"] = DB
import sys
sys.path.insert(0, "/workspace/backend")

from app.main import app  # noqa: E402  (触发 seed_if_empty -> init_schema 迁移)
from app.db import connect  # noqa: E402

conn = connect()
pcols = {r["name"] for r in conn.execute("PRAGMA table_info(policy)")}
hcols = {r["name"] for r in conn.execute("PRAGMA table_info(half_ingest)")}
assert "half_listen" in pcols, pcols
assert {"start_depth", "start_hard_water", "finish_hard_water", "listen_mode", "close_reason"} <= hcols, hcols
pol = conn.execute("SELECT half_listen, hard_water FROM policy WHERE id=1").fetchone()
assert pol["half_listen"] == "跟起抄", dict(pol)
h = conn.execute("SELECT * FROM half_ingest WHERE payload='老半缓'").fetchone()
assert h["status"] == "进行中" and h["start_depth"] is None and h["start_hard_water"] is None
n_dev = conn.execute("SELECT COUNT(*) c FROM devices").fetchone()["c"]
assert n_dev == 2, n_dev  # 没有重复种子
conn.close()
print("OLD-DB MIGRATION OK: 新列补齐，默认档=跟起抄，旧半缓行保留且仍进行中，种子未重复")
