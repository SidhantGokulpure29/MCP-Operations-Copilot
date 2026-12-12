from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from .models import AgentRun, ApprovalRequest, utc_now


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("DATABASE_PATH", ROOT / "data" / "copilot.db"))
if not DB_PATH.is_absolute():
    DB_PATH = ROOT / DB_PATH


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with _connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                status TEXT NOT NULL,
                payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                message TEXT NOT NULL,
                data TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS approvals (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                status TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                decided_at TEXT
            );
            """
        )


def save_run(run: AgentRun) -> None:
    init_db()
    run.updated_at = utc_now()
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO runs (id, created_at, updated_at, status, payload)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at,
            status=excluded.status, payload=excluded.payload
            """,
            (run.id, run.created_at, run.updated_at, run.status, run.model_dump_json()),
        )


def get_run(run_id: str) -> AgentRun | None:
    init_db()
    with _connect() as connection:
        row = connection.execute("SELECT payload FROM runs WHERE id = ?", (run_id,)).fetchone()
    return AgentRun.model_validate_json(row["payload"]) if row else None


def list_runs(limit: int = 20) -> list[AgentRun]:
    init_db()
    with _connect() as connection:
        rows = connection.execute(
            "SELECT payload FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [AgentRun.model_validate_json(row["payload"]) for row in rows]


def append_event(run_id: str, event_type: str, message: str, data: dict[str, Any] | None = None) -> None:
    init_db()
    with _connect() as connection:
        sequence = connection.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 FROM audit_events WHERE run_id = ?", (run_id,)
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO audit_events (run_id, sequence, event_type, message, data, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (run_id, sequence, event_type, message, json.dumps(data or {}), utc_now()),
        )


def list_events(run_id: str) -> list[dict[str, Any]]:
    init_db()
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT sequence, event_type, message, data, created_at
            FROM audit_events WHERE run_id = ? ORDER BY sequence
            """,
            (run_id,),
        ).fetchall()
    return [
        {
            "sequence": row["sequence"],
            "event_type": row["event_type"],
            "message": row["message"],
            "data": json.loads(row["data"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def save_approval(approval: ApprovalRequest) -> None:
    init_db()
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO approvals (id, run_id, status, payload, created_at, decided_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET status=excluded.status,
            payload=excluded.payload, decided_at=excluded.decided_at
            """,
            (
                approval.id,
                approval.run_id,
                approval.status,
                approval.model_dump_json(),
                approval.created_at,
                approval.decided_at,
            ),
        )


def get_approval(approval_id: str) -> ApprovalRequest | None:
    init_db()
    with _connect() as connection:
        row = connection.execute("SELECT payload FROM approvals WHERE id = ?", (approval_id,)).fetchone()
    return ApprovalRequest.model_validate_json(row["payload"]) if row else None
