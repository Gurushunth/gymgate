"""Local SQLite: the offline event queue and the embedding cache, so the gym PC keeps working without internet."""

import json
import sqlite3
import threading
import time
from pathlib import Path

import numpy as np

SCHEMA = """
create table if not exists events (
  client_event_id text primary key,
  payload text not null,
  created_at real not null,
  attempts integer not null default 0,
  next_attempt_at real not null default 0
);
create table if not exists embeddings (
  id text primary key,
  member_id text not null,
  display_name text,
  model_name text not null,
  vector text not null
);
create table if not exists kv (k text primary key, v text);
"""


class Store:
    def __init__(self, data_dir: str | Path):
        Path(data_dir).mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(Path(data_dir) / "edge.db", check_same_thread=False, isolation_level=None)
        self.db.execute("pragma journal_mode=wal")
        self.db.executescript(SCHEMA)
        self.lock = threading.Lock()

    # ---------- queue
    def enqueue(self, event: dict) -> None:
        with self.lock:
            self.db.execute(
                "insert or ignore into events(client_event_id, payload, created_at) values (?,?,?)",
                (event["client_event_id"], json.dumps(event), time.time()),
            )

    def due(self, limit: int = 50) -> list[dict]:
        with self.lock:
            rows = self.db.execute(
                "select payload from events where next_attempt_at <= ? order by created_at limit ?", (time.time(), limit)
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def ack(self, ids: list[str]) -> None:
        with self.lock:
            self.db.executemany("delete from events where client_event_id = ?", [(i,) for i in ids])

    def retry_later(self, ids: list[str]) -> None:
        with self.lock:
            for i in ids:
                row = self.db.execute("select attempts from events where client_event_id=?", (i,)).fetchone()
                attempts = (row[0] if row else 0) + 1
                delay = min(60.0, 2.0**attempts)
                self.db.execute(
                    "update events set attempts=?, next_attempt_at=? where client_event_id=?",
                    (attempts, time.time() + delay, i),
                )

    def queue_depth(self) -> int:
        with self.lock:
            return self.db.execute("select count(*) from events").fetchone()[0]

    # ---------- embeddings
    def upsert_embeddings(self, rows: list[dict]) -> None:
        with self.lock:
            self.db.executemany(
                "insert or replace into embeddings(id, member_id, display_name, model_name, vector) values (?,?,?,?,?)",
                [(r["id"], r["member_id"], r.get("display_name"), r["model_name"], json.dumps(r["vector"])) for r in rows],
            )

    def delete_embeddings(self, ids: list[str]) -> None:
        with self.lock:
            self.db.executemany("delete from embeddings where id = ?", [(i,) for i in ids])

    def replace_all_embeddings(self, rows: list[dict]) -> None:
        with self.lock:
            self.db.execute("delete from embeddings")
        self.upsert_embeddings(rows)

    def load_embeddings(self, model_name: str) -> tuple[list[str], list[str], np.ndarray]:
        with self.lock:
            rows = self.db.execute(
                "select member_id, coalesce(display_name, ''), vector from embeddings where model_name = ?", (model_name,)
            ).fetchall()
        if not rows:
            return [], [], np.zeros((0, 0), np.float32)
        mat = np.asarray([json.loads(v) for _, _, v in rows], dtype=np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        mat = mat / np.where(norms == 0, 1, norms)
        return [r[0] for r in rows], [r[1] for r in rows], mat

    # ---------- kv
    def get(self, k: str, default=None):
        with self.lock:
            row = self.db.execute("select v from kv where k=?", (k,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, k: str, v) -> None:
        with self.lock:
            self.db.execute("insert or replace into kv(k, v) values (?,?)", (k, json.dumps(v)))
