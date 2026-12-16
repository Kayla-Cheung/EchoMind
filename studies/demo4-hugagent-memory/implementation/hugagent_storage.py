"""Isolated SQLite storage for Demo 4 HugAgent runs with strict MOCK/LIVE separation."""
from __future__ import annotations

import datetime
import json
import sqlite3
from pathlib import Path
from typing import Any

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS run_meta (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reflections (
    reflection_key TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    is_mock INTEGER NOT NULL CHECK (is_mock IN (0, 1)),
    participant_id TEXT NOT NULL,
    domain TEXT NOT NULL,
    context_sha256 TEXT NOT NULL,
    provider TEXT NOT NULL,
    model_requested TEXT NOT NULL,
    model_served TEXT,
    prompt_sha256 TEXT NOT NULL,
    reflection_text TEXT,
    reflection_sha256 TEXT,
    usage_json TEXT,
    error_text TEXT,
    est_cost_usd REAL DEFAULT 0.0,
    created_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trials (
    trial_key TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    is_mock INTEGER NOT NULL CHECK (is_mock IN (0, 1)),
    arm_id TEXT NOT NULL,
    task_name TEXT NOT NULL,
    task_type TEXT NOT NULL,
    domain TEXT NOT NULL,
    participant_id TEXT NOT NULL,
    donor_participant_id TEXT,
    item_id TEXT NOT NULL,
    question_id TEXT,
    question_type TEXT,
    scale_lo INTEGER,
    scale_hi INTEGER,
    ground_truth_json TEXT NOT NULL,
    provider TEXT NOT NULL,
    model_requested TEXT NOT NULL,
    model_served TEXT,
    seed INTEGER NOT NULL,
    order_index INTEGER NOT NULL,
    prompt_sha256 TEXT NOT NULL,
    est_input_tokens INTEGER NOT NULL,
    retrieval_json TEXT,
    reflection_key TEXT,
    raw_response TEXT,
    parsed_value_json TEXT,
    parse_status TEXT NOT NULL,
    usage_json TEXT,
    error_text TEXT,
    est_cost_usd REAL DEFAULT 0.0,
    created_at_utc TEXT NOT NULL
);
"""


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class HugAgentStore:
    def __init__(self, db_path: Path, *, readonly: bool = False) -> None:
        self.db_path = Path(db_path)
        self.readonly = readonly
        if readonly:
            uri = f"file:{self.db_path.resolve().as_posix()}?mode=ro"
            self.conn = sqlite3.connect(uri, uri=True)
        else:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(self.db_path))
            self.conn.executescript(SCHEMA_SQL)
            self.conn.commit()
        self.conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "HugAgentStore":
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.close()

    def set_meta(self, key: str, value: Any) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO run_meta (key, value_json) VALUES (?, ?)",
            (key, json.dumps(value, ensure_ascii=False)),
        )
        self.conn.commit()

    def get_all_meta(self) -> dict[str, Any]:
        rows = self.conn.execute("SELECT key, value_json FROM run_meta").fetchall()
        return {r["key"]: json.loads(r["value_json"]) for r in rows}

    def assert_mode_isolated(self, is_mock: int) -> None:
        """Refuse mixing mock and live records inside the same SQLite database."""
        for table in ("reflections", "trials"):
            rows = self.conn.execute(f"SELECT DISTINCT is_mock FROM {table}").fetchall()
            modes = {int(r["is_mock"]) for r in rows}
            if modes and modes != {int(is_mock)}:
                raise RuntimeError(
                    f"Refusing to mix mock and live rows in {self.db_path} ({table} has modes={sorted(modes)})"
                )

    def get_reflection(self, reflection_key: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM reflections WHERE reflection_key = ?", (reflection_key,)
        ).fetchone()
        return dict(row) if row else None

    def save_reflection(self, record: dict[str, Any]) -> None:
        self.assert_mode_isolated(int(record["is_mock"]))
        self.conn.execute(
            """
            INSERT OR REPLACE INTO reflections (
                reflection_key, run_id, is_mock, participant_id, domain, context_sha256,
                provider, model_requested, model_served, prompt_sha256, reflection_text,
                reflection_sha256, usage_json, error_text, est_cost_usd, created_at_utc
            ) VALUES (
                :reflection_key, :run_id, :is_mock, :participant_id, :domain, :context_sha256,
                :provider, :model_requested, :model_served, :prompt_sha256, :reflection_text,
                :reflection_sha256, :usage_json, :error_text, :est_cost_usd, :created_at_utc
            )
            """,
            record,
        )
        self.conn.commit()

    def existing_trial_keys(self) -> set[str]:
        rows = self.conn.execute("SELECT trial_key FROM trials").fetchall()
        return {r["trial_key"] for r in rows}

    def save_trial(self, record: dict[str, Any]) -> None:
        self.assert_mode_isolated(int(record["is_mock"]))
        self.conn.execute(
            """
            INSERT OR REPLACE INTO trials (
                trial_key, run_id, is_mock, arm_id, task_name, task_type, domain,
                participant_id, donor_participant_id, item_id, question_id, question_type,
                scale_lo, scale_hi, ground_truth_json, provider, model_requested, model_served,
                seed, order_index, prompt_sha256, est_input_tokens, retrieval_json, reflection_key,
                raw_response, parsed_value_json, parse_status, usage_json, error_text,
                est_cost_usd, created_at_utc
            ) VALUES (
                :trial_key, :run_id, :is_mock, :arm_id, :task_name, :task_type, :domain,
                :participant_id, :donor_participant_id, :item_id, :question_id, :question_type,
                :scale_lo, :scale_hi, :ground_truth_json, :provider, :model_requested, :model_served,
                :seed, :order_index, :prompt_sha256, :est_input_tokens, :retrieval_json, :reflection_key,
                :raw_response, :parsed_value_json, :parse_status, :usage_json, :error_text,
                :est_cost_usd, :created_at_utc
            )
            """,
            record,
        )
        self.conn.commit()

    def load_all_trials(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM trials ORDER BY order_index ASC").fetchall()
        return [dict(r) for r in rows]

    def load_all_reflections(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM reflections ORDER BY participant_id, domain").fetchall()
        return [dict(r) for r in rows]
