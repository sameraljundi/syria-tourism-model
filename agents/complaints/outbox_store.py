"""SQLite store-and-forward persistence for offline Syrian tourism complaints."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_OUTBOX_PATH = ROOT_DIR / "data" / "offline_pack" / "complaints_outbox.sqlite"

OutboxStatus = Literal["QUEUED_OFFLINE", "DISPATCHED", "FAILED"]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class OutboxRecord(BaseModel):
    """Persisted store-and-forward record for a Labbaik / 119 complaint packet."""

    packet_id: str
    status: OutboxStatus = "QUEUED_OFFLINE"
    created_at_utc: str
    updated_at_utc: str
    dispatched_at_utc: str | None = None
    dispatch_channel: str | None = None
    venue_name: str
    governorate_or_city: str
    issue_type: str
    description: str
    receipt_audit_summary: str = ""
    unrequested_items_charged: bool = False
    gps_lat_lon: tuple[float, float] | None = None
    violations: list[dict[str, Any]] = Field(default_factory=list)
    evidence_files: list[str] = Field(default_factory=list)
    evidence_sha256: str
    evidence_verified: bool = False
    bilingual_packet_text: str
    whatsapp_url: str
    mailto_url: str


class ComplaintsOutboxStore:
    """Local SQLite store-and-forward outbox for zero-connectivity complaint capture."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            env_override = os.environ.get("SYRIA_COMPLAINTS_OUTBOX_DB", "").strip()
            resolved = Path(env_override) if env_override else DEFAULT_OUTBOX_PATH
        else:
            resolved = Path(db_path)
        self.db_path = resolved
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS complaints_outbox (
                    packet_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK(status IN ('QUEUED_OFFLINE', 'DISPATCHED', 'FAILED')),
                    created_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL,
                    dispatched_at_utc TEXT,
                    dispatch_channel TEXT,
                    venue_name TEXT NOT NULL,
                    governorate_or_city TEXT NOT NULL,
                    issue_type TEXT NOT NULL,
                    description TEXT NOT NULL,
                    receipt_audit_summary TEXT NOT NULL DEFAULT '',
                    unrequested_items_charged INTEGER NOT NULL DEFAULT 0,
                    gps_lat REAL,
                    gps_lon REAL,
                    violations_json TEXT NOT NULL,
                    evidence_files_json TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL,
                    evidence_verified INTEGER NOT NULL DEFAULT 0,
                    bilingual_packet_text TEXT NOT NULL,
                    whatsapp_url TEXT NOT NULL,
                    mailto_url TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_complaints_outbox_status
                ON complaints_outbox(status, created_at_utc);
                """
            )

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> OutboxRecord:
        gps_lat = row["gps_lat"]
        gps_lon = row["gps_lon"]
        gps = (float(gps_lat), float(gps_lon)) if gps_lat is not None and gps_lon is not None else None
        return OutboxRecord(
            packet_id=row["packet_id"],
            status=row["status"],
            created_at_utc=row["created_at_utc"],
            updated_at_utc=row["updated_at_utc"],
            dispatched_at_utc=row["dispatched_at_utc"],
            dispatch_channel=row["dispatch_channel"],
            venue_name=row["venue_name"],
            governorate_or_city=row["governorate_or_city"],
            issue_type=row["issue_type"],
            description=row["description"],
            receipt_audit_summary=row["receipt_audit_summary"],
            unrequested_items_charged=bool(row["unrequested_items_charged"]),
            gps_lat_lon=gps,
            violations=json.loads(row["violations_json"]),
            evidence_files=json.loads(row["evidence_files_json"]),
            evidence_sha256=row["evidence_sha256"],
            evidence_verified=bool(row["evidence_verified"]),
            bilingual_packet_text=row["bilingual_packet_text"],
            whatsapp_url=row["whatsapp_url"],
            mailto_url=row["mailto_url"],
        )

    def enqueue(self, packet_data: dict[str, Any]) -> OutboxRecord:
        """Persist a complaint packet into the offline outbox with status QUEUED_OFFLINE."""
        now = packet_data.get("created_at_utc") or _utc_now_iso()
        gps = packet_data.get("gps_lat_lon")
        gps_lat = float(gps[0]) if gps is not None else None
        gps_lon = float(gps[1]) if gps is not None else None
        violations = packet_data.get("violations", [])
        violations_dicts = [
            v.model_dump() if hasattr(v, "model_dump") else dict(v) for v in violations
        ]
        evidence_files = list(packet_data.get("evidence_files", []))

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO complaints_outbox (
                    packet_id, status, created_at_utc, updated_at_utc,
                    dispatched_at_utc, dispatch_channel,
                    venue_name, governororate_placeholder, issue_type, description,
                    receipt_audit_summary, unrequested_items_charged,
                    gps_lat, gps_lon, violations_json, evidence_files_json,
                    evidence_sha256, evidence_verified,
                    bilingual_packet_text, whatsapp_url, mailto_url, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """.replace("governororate_placeholder", "governorate_or_city"),
                (
                    packet_data["packet_id"],
                    "QUEUED_OFFLINE",
                    now,
                    now,
                    None,
                    None,
                    packet_data["venue_name"],
                    packet_data["governorate_or_city"],
                    packet_data["issue_type"],
                    packet_data["description"],
                    packet_data.get("receipt_audit_summary", ""),
                    1 if packet_data.get("unrequested_items_charged", False) else 0,
                    gps_lat,
                    gps_lon,
                    json.dumps(violations_dicts, ensure_ascii=False),
                    json.dumps(evidence_files, ensure_ascii=False),
                    packet_data["evidence_sha256"],
                    1 if packet_data.get("evidence_verified", False) else 0,
                    packet_data["bilingual_packet_text"],
                    packet_data["whatsapp_url"],
                    packet_data["mailto_url"],
                    json.dumps(packet_data, ensure_ascii=False, default=str),
                ),
            )
        record = self.get(packet_data["packet_id"])
        if record is None:  # pragma: no cover
            raise RuntimeError(f"Failed to read back queued packet {packet_data['packet_id']}")
        return record

    def get(self, packet_id: str) -> OutboxRecord | None:
        """Retrieve a single outbox record by packet_id."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM complaints_outbox WHERE packet_id = ?",
                (packet_id,),
            ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def list_pending(self, limit: int = 100) -> list[OutboxRecord]:
        """List all offline-queued complaints awaiting dispatch."""
        return self.list_all(status="QUEUED_OFFLINE", limit=limit)

    def list_all(self, status: OutboxStatus | None = None, limit: int = 100) -> list[OutboxRecord]:
        """List outbox records optionally filtered by status."""
        with self._connect() as conn:
            if status is not None:
                rows = conn.execute(
                    "SELECT * FROM complaints_outbox WHERE status = ? ORDER BY created_at_utc ASC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM complaints_outbox ORDER BY created_at_utc ASC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def mark_dispatched(
        self,
        packet_id: str,
        channel: str = "whatsapp_wa_me",
        dispatched_at_utc: str | None = None,
    ) -> OutboxRecord:
        """Transition a queued complaint from QUEUED_OFFLINE to DISPATCHED."""
        ts = dispatched_at_utc or _utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE complaints_outbox
                SET status = 'DISPATCHED',
                    updated_at_utc = ?,
                    dispatched_at_utc = ?,
                    dispatch_channel = ?
                WHERE packet_id = ?
                """,
                (ts, ts, channel, packet_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Complaint packet_id not found in outbox: {packet_id}")
        record = self.get(packet_id)
        if record is None:  # pragma: no cover
            raise KeyError(f"Complaint packet_id missing after update: {packet_id}")
        return record

    def set_evidence_verified(self, packet_id: str, verified: bool = True) -> OutboxRecord:
        """Update the anti-abuse evidence_verified flag after receipt/moderator check."""
        ts = _utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE complaints_outbox
                SET evidence_verified = ?,
                    updated_at_utc = ?
                WHERE packet_id = ?
                """,
                (1 if verified else 0, ts, packet_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Complaint packet_id not found in outbox: {packet_id}")
        record = self.get(packet_id)
        if record is None:  # pragma: no cover
            raise KeyError(f"Complaint packet_id missing after verification update: {packet_id}")
        return record

    def flush_queued(
        self,
        dispatcher: Callable[[OutboxRecord], bool] | None = None,
        channel: str = "whatsapp_wa_me",
    ) -> list[OutboxRecord]:
        """Dispatch all QUEUED_OFFLINE items once connectivity returns."""
        pending = self.list_pending()
        dispatched: list[OutboxRecord] = []
        for item in pending:
            ok = True if dispatcher is None else bool(dispatcher(item))
            if ok:
                dispatched.append(self.mark_dispatched(item.packet_id, channel=channel))
        return dispatched
