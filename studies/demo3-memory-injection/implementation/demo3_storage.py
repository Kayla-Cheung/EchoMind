"""Isolated SQLite storage for Demo 3 Stage 1 pilot runs with strict MOCK/LIVE separation."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS run_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trials (
    trial_key TEXT PRIMARY KEY,
    order_index INTEGER NOT NULL,
    run_id TEXT NOT NULL,
    is_mock INTEGER NOT NULL,
    arm_id TEXT NOT NULL,
    split_name TEXT NOT NULL,
    participant_id TEXT NOT NULL,
    donor_pid TEXT,
    item_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    domain TEXT NOT NULL,
    num_options INTEGER NOT NULL,
    memory_ids_json TEXT NOT NULL,
    retrieval_ranking_json TEXT,
    reflection_provenance_json TEXT,
    prompt_version TEXT NOT NULL,
    prompt_sha256 TEXT NOT NULL,
    prompt_chars INTEGER NOT NULL,
    memory_chars INTEGER NOT NULL,
    seed INTEGER NOT NULL,
    requested_provider TEXT NOT NULL,
    requested_model TEXT NOT NULL,
    sent_parameters_json TEXT NOT NULL,
    response_model TEXT,
    system_fingerprint TEXT,
    response_id TEXT,
    raw_response TEXT,
    parsed_choice INTEGER,
    parse_status TEXT NOT NULL,
    parse_error TEXT,
    ground_truth_wave4 INTEGER NOT NULL,
    human_retest_wave1_3 INTEGER,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    total_tokens INTEGER,
    cached_tokens INTEGER,
    latency_ms INTEGER,
    attempts INTEGER,
    status TEXT NOT NULL,
    error_kind TEXT,
    error_message TEXT,
    created_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_trials_arm_pid ON trials(arm_id, participant_id);
CREATE INDEX IF NOT EXISTS idx_trials_item ON trials(item_id);
"""


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def make_trial_key(run_id: str, arm_id: str, participant_id: str, item_id: str, seed: int) -> str:
    return f"{run_id}|{arm_id}|{participant_id}|{item_id}|{seed}"


class PilotStore:
    """Append/resume SQLite store enforcing strict MOCK vs. LIVE separation."""

    def __init__(self, db_path: str | Path, *, is_mock: bool, run_id: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA foreign_keys=ON;")
        self.conn.executescript(SCHEMA_SQL)
        try:
            self._verify_or_init_mode(is_mock=is_mock, run_id=run_id)
        except Exception:
            self.conn.close()
            raise

    def _verify_or_init_mode(self, *, is_mock: bool, run_id: str) -> None:
        existing_mode = self.get_meta("is_mock")
        expected_mode = "1" if is_mock else "0"
        if existing_mode is not None and existing_mode != expected_mode:
            raise RuntimeError(
                f"Refusing to mix MOCK and LIVE records in {self.db_path}: "
                f"existing is_mock={existing_mode}, requested is_mock={expected_mode}"
            )
        existing_run = self.get_meta("run_id")
        if existing_run is not None and existing_run != run_id:
            raise RuntimeError(
                f"Refusing to overwrite run_id={existing_run!r} with {run_id!r} in {self.db_path}"
            )
        self.set_meta("is_mock", expected_mode)
        self.set_meta("run_id", run_id)
        if self.get_meta("created_at_utc") is None:
            self.set_meta("created_at_utc", utc_now())

    def get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM run_meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row is not None else None

    def set_meta(self, key: str, value: Any) -> None:
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
        self.conn.execute(
            "INSERT INTO run_meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, text),
        )
        self.conn.commit()

    def log_event(self, event_type: str, payload: dict[str, Any]) -> None:
        self.conn.execute(
            "INSERT INTO audit_events(ts_utc, event_type, payload_json) VALUES(?, ?, ?)",
            (utc_now(), event_type, json.dumps(payload, ensure_ascii=False, sort_keys=True)),
        )
        self.conn.commit()

    def has_trial(self, trial_key: str) -> bool:
        row = self.conn.execute("SELECT 1 FROM trials WHERE trial_key = ?", (trial_key,)).fetchone()
        return row is not None

    def save_trial(self, record: dict[str, Any]) -> None:
        cols = [
            "trial_key", "order_index", "run_id", "is_mock", "arm_id", "split_name",
            "participant_id", "donor_pid", "item_id", "question_id", "domain", "num_options",
            "memory_ids_json", "retrieval_ranking_json", "reflection_provenance_json",
            "prompt_version", "prompt_sha256", "prompt_chars", "memory_chars", "seed",
            "requested_provider", "requested_model", "sent_parameters_json",
            "response_model", "system_fingerprint", "response_id",
            "raw_response", "parsed_choice", "parse_status", "parse_error",
            "ground_truth_wave4", "human_retest_wave1_3",
            "prompt_tokens", "completion_tokens", "total_tokens", "cached_tokens",
            "latency_ms", "attempts", "status", "error_kind", "error_message", "created_at_utc",
        ]
        placeholders = ", ".join("?" for _ in cols)
        values = [record.get(c) for c in cols]
        self.conn.execute(
            f"INSERT INTO trials ({', '.join(cols)}) VALUES ({placeholders})",
            values,
        )
        self.conn.commit()

    def backup_snapshot(self, dest_path: str | Path) -> Path:
        """Create a consistent SQLite snapshot using the SQLite backup API."""
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dst_conn = sqlite3.connect(str(dest))
        try:
            self.conn.backup(dst_conn)
        finally:
            dst_conn.close()
        return dest

    def close(self) -> None:
        self.conn.close()


def read_run_readonly(db_path: str | Path) -> tuple[dict[str, str], list[dict[str, Any]], list[dict[str, Any]]]:
    """Open a pilot SQLite database in strict read-only mode for reproducible analysis."""
    p = Path(db_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Pilot database not found: {p}")
    uri = p.as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM run_meta").fetchall()}
        trials = [dict(r) for r in conn.execute("SELECT * FROM trials ORDER BY order_index, trial_key").fetchall()]
        events = [dict(r) for r in conn.execute("SELECT * FROM audit_events ORDER BY id").fetchall()]
    finally:
        conn.close()
    return meta, trials, events
