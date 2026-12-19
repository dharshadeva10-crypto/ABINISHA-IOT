"""Persistent SQLite FIFO store-and-forward offline buffer."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class BufferedEvent:
    """A single queued telemetry event stored in SQLite."""

    id: int
    event_id: str
    device_id: str
    capture_ts: int
    capture_ts_iso: str
    payload: dict[str, Any]
    status: str
    retry_count: int
    last_error: str | None


class EdgeBuffer:
    """Manages persistent FIFO telemetry buffering in SQLite."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS edge_buffer (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT UNIQUE NOT NULL,
                    device_id TEXT NOT NULL,
                    capture_ts INTEGER NOT NULL,
                    capture_ts_iso TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    created_at TEXT NOT NULL,
                    delivered_at TEXT
                );
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_edge_buffer_fifo
                ON edge_buffer (status, capture_ts, id);
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS edge_runtime_status (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    device_id TEXT NOT NULL,
                    modbus_connected INTEGER NOT NULL,
                    mqtt_connected INTEGER NOT NULL,
                    rest_online INTEGER NOT NULL,
                    machine_status TEXT NOT NULL,
                    cycle_count INTEGER NOT NULL,
                    temperature REAL NOT NULL,
                    failed_deliveries INTEGER NOT NULL,
                    last_telemetry_ts TEXT,
                    last_error TEXT,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS edge_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_iso TEXT NOT NULL,
                    category TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL
                );
                """
            )

    def enqueue(self, payload: dict[str, Any]) -> bool:
        """Persist a telemetry payload to disk. Returns True if inserted, False if duplicate."""
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._conn:
            cursor = self._conn.execute(
                """
                INSERT OR IGNORE INTO edge_buffer (
                    event_id, device_id, capture_ts, capture_ts_iso,
                    payload_json, status, retry_count, created_at
                ) VALUES (?, ?, ?, ?, ?, 'PENDING', 0, ?)
                """,
                (
                    payload["event_id"],
                    payload["device_id"],
                    int(payload["timestamp"]),
                    payload.get("timestamp_iso", ""),
                    json.dumps(payload),
                    now_iso,
                ),
            )
            return cursor.rowcount > 0

    def get_pending(self, limit: int = 50) -> list[BufferedEvent]:
        """Fetch pending records in strict chronological FIFO order."""
        rows = self._conn.execute(
            """
            SELECT id, event_id, device_id, capture_ts, capture_ts_iso,
                   payload_json, status, retry_count, last_error
            FROM edge_buffer
            WHERE status = 'PENDING'
            ORDER BY capture_ts ASC, id ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

        return [
            BufferedEvent(
                id=row["id"],
                event_id=row["event_id"],
                device_id=row["device_id"],
                capture_ts=row["capture_ts"],
                capture_ts_iso=row["capture_ts_iso"],
                payload=json.loads(row["payload_json"]),
                status=row["status"],
                retry_count=row["retry_count"],
                last_error=row["last_error"],
            )
            for row in rows
        ]

    def mark_delivered(self, event_id: str) -> None:
        """Mark an event as delivered only after confirmed backend/broker ACK."""
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._conn:
            self._conn.execute(
                """
                UPDATE edge_buffer
                SET status = 'DELIVERED', delivered_at = ?, last_error = NULL
                WHERE event_id = ?
                """,
                (now_iso, event_id),
            )

    def mark_failed(self, event_id: str, error_msg: str) -> None:
        """Increment retry counter and record the last delivery error."""
        with self._conn:
            self._conn.execute(
                """
                UPDATE edge_buffer
                SET retry_count = retry_count + 1, last_error = ?
                WHERE event_id = ?
                """,
                (error_msg[:500], event_id),
            )

    def count_pending(self) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS cnt FROM edge_buffer WHERE status = 'PENDING'"
        ).fetchone()
        return int(row["cnt"])

    def count_delivered(self) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS cnt FROM edge_buffer WHERE status = 'DELIVERED'"
        ).fetchone()
        return int(row["cnt"])

    def update_runtime_status(
        self,
        *,
        device_id: str,
        modbus_connected: bool,
        mqtt_connected: bool,
        rest_online: bool,
        machine_status: str,
        cycle_count: int,
        temperature: float,
        failed_deliveries: int,
        last_telemetry_ts: str | None,
        last_error: str | None,
    ) -> None:
        """Persist live edge runtime health for the local IIoT dashboard."""
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO edge_runtime_status (
                    id, device_id, modbus_connected, mqtt_connected, rest_online,
                    machine_status, cycle_count, temperature, failed_deliveries,
                    last_telemetry_ts, last_error, updated_at
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    device_id=excluded.device_id,
                    modbus_connected=excluded.modbus_connected,
                    mqtt_connected=excluded.mqtt_connected,
                    rest_online=excluded.rest_online,
                    machine_status=excluded.machine_status,
                    cycle_count=excluded.cycle_count,
                    temperature=excluded.temperature,
                    failed_deliveries=excluded.failed_deliveries,
                    last_telemetry_ts=excluded.last_telemetry_ts,
                    last_error=excluded.last_error,
                    updated_at=excluded.updated_at
                """,
                (
                    device_id,
                    int(modbus_connected),
                    int(mqtt_connected),
                    int(rest_online),
                    machine_status,
                    int(cycle_count),
                    float(temperature),
                    int(failed_deliveries),
                    last_telemetry_ts,
                    last_error,
                    now_iso,
                ),
            )

    def record_event(self, category: str, level: str, message: str) -> None:
        """Persist a real system/protocol event for auditability and dashboard display."""
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO edge_events (ts_iso, category, level, message)
                VALUES (?, ?, ?, ?)
                """,
                (now_iso, category, level, message[:500]),
            )

    def close(self) -> None:
        self._conn.close()
