"""Minimal SQLite WAL store for DPDP consent-gated claim audits."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from claimshield.models import ConsentPurpose, ConsentRecord

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    hospital_name TEXT NOT NULL,
    patient_ref_hash TEXT NOT NULL,
    abha_ref_hash TEXT,
    erased_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS consents (
    case_id TEXT NOT NULL,
    purpose TEXT NOT NULL,
    notice_version TEXT NOT NULL,
    granted_by TEXT NOT NULL,
    status TEXT NOT NULL,
    granted_at TEXT NOT NULL,
    withdrawn_at TEXT,
    PRIMARY KEY (case_id, purpose),
    FOREIGN KEY (case_id) REFERENCES cases(case_id)
);

CREATE TABLE IF NOT EXISTS audits (
    case_id TEXT PRIMARY KEY,
    request_json TEXT NOT NULL,
    response_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(case_id)
);
"""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class Database:
    """Thin SQLite WAL wrapper (swappable for Postgres in multi-tenant production)."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        if self.db_path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def ping(self) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT 1 AS ok").fetchone()
            return bool(row and row["ok"] == 1)

    def create_case(
        self,
        *,
        case_id: str,
        hospital_name: str,
        patient_ref_hash: str,
        abha_ref_hash: str | None,
    ) -> dict[str, Any]:
        now = _now_iso()
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO cases (case_id, hospital_name, patient_ref_hash, abha_ref_hash, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (case_id, hospital_name, patient_ref_hash, abha_ref_hash, now),
            )
        return self.get_case(case_id)  # type: ignore[return-value]

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            return dict(row) if row else None

    def grant_consent(
        self, *, case_id: str, purpose: ConsentPurpose, notice_version: str, granted_by: str
    ) -> ConsentRecord:
        now = _now_iso()
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO consents (case_id, purpose, notice_version, granted_by, status, granted_at) "
                "VALUES (?, ?, ?, ?, 'active', ?) "
                "ON CONFLICT(case_id, purpose) DO UPDATE SET "
                "notice_version=excluded.notice_version, granted_by=excluded.granted_by, "
                "status='active', granted_at=excluded.granted_at, withdrawn_at=NULL",
                (case_id, purpose.value, notice_version, granted_by, now),
            )
        return ConsentRecord(
            case_id=case_id,
            purpose=purpose,
            notice_version=notice_version,
            status="active",
            granted_at=now,
        )

    def withdraw_consent(self, *, case_id: str, purpose: ConsentPurpose) -> ConsentRecord | None:
        now = _now_iso()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM consents WHERE case_id = ? AND purpose = ?", (case_id, purpose.value)
            ).fetchone()
            if not row:
                return None
            conn.execute(
                "UPDATE consents SET status='withdrawn', withdrawn_at=? WHERE case_id=? AND purpose=?",
                (now, case_id, purpose.value),
            )
            active = conn.execute(
                "SELECT COUNT(*) AS cnt FROM consents WHERE case_id=? AND status='active'", (case_id,)
            ).fetchone()
            if active and active["cnt"] == 0:
                conn.execute(
                    "UPDATE cases SET patient_ref_hash='ERASED', abha_ref_hash=NULL, erased_at=? "
                    "WHERE case_id=?",
                    (now, case_id),
                )
                conn.execute("DELETE FROM audits WHERE case_id=?", (case_id,))
        return ConsentRecord(
            case_id=case_id,
            purpose=purpose,
            notice_version=row["notice_version"],
            status="withdrawn",
            granted_at=row["granted_at"],
            withdrawn_at=now,
        )

    def has_consent(self, *, case_id: str, purpose: ConsentPurpose) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT status FROM consents WHERE case_id=? AND purpose=?", (case_id, purpose.value)
            ).fetchone()
            return bool(row and row["status"] == "active")

    def save_audit(
        self, *, case_id: str, request_payload: dict[str, Any], response_payload: dict[str, Any]
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO audits (case_id, request_json, response_json, updated_at) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(case_id) DO UPDATE SET "
                "request_json=excluded.request_json, response_json=excluded.response_json, "
                "updated_at=excluded.updated_at",
                (case_id, json.dumps(request_payload), json.dumps(response_payload), _now_iso()),
            )

    def get_audit(self, case_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT request_json, response_json FROM audits WHERE case_id=?", (case_id,)
            ).fetchone()
            if not row:
                return None
            return json.loads(row["request_json"]), json.loads(row["response_json"])
