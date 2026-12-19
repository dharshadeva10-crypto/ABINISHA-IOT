"""FastAPI mock MES/telemetry ingestion backend with persistent SQLite storage."""

from __future__ import annotations

import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

EXPECTED_TOKEN = os.getenv("REST_AUTH_TOKEN", "onebook-edge-secret-token")

app = FastAPI(title="OneBook Labs Mock MES Telemetry Backend", version="1.1.0")

_fault_mode: dict[str, Any] = {"force_500": False, "delay_sec": 0.0}


def _get_db_conn() -> sqlite3.Connection:
    db_path = Path(os.getenv("BACKEND_DB_PATH", "database/backend_telemetry.db"))
    if str(db_path) != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    with conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT UNIQUE NOT NULL,
                device_id TEXT NOT NULL,
                capture_ts INTEGER NOT NULL,
                timestamp_iso TEXT,
                status TEXT NOT NULL,
                cycle_count INTEGER NOT NULL,
                temperature REAL NOT NULL,
                ingested_at TEXT NOT NULL
            );
            """
        )
    return conn


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return HTTP 400 Bad Request for invalid telemetry payloads."""
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": "Invalid telemetry payload", "errors": exc.errors()},
    )


class TelemetryPayload(BaseModel):
    event_id: str = Field(..., min_length=1)
    device_id: str = Field(..., min_length=1)
    timestamp: int = Field(..., gt=0)
    timestamp_iso: str | None = None
    status: str = Field(..., min_length=1)
    cycle_count: int = Field(..., ge=0)
    temperature: float


@app.get("/health")
def health() -> dict[str, Any]:
    conn = _get_db_conn()
    try:
        cnt = conn.execute("SELECT COUNT(*) AS cnt FROM telemetry_log").fetchone()["cnt"]
    finally:
        conn.close()
    return {
        "status": "ok",
        "force_500": _fault_mode["force_500"],
        "delay_sec": _fault_mode["delay_sec"],
        "received_count": int(cnt),
    }


@app.post("/admin/fault")
def set_fault_mode(force_500: bool = False, delay_sec: float = 0.0) -> dict[str, Any]:
    """Toggle simulated HTTP 500 or artificial timeout delay."""
    _fault_mode["force_500"] = force_500
    _fault_mode["delay_sec"] = max(0.0, float(delay_sec))
    return dict(_fault_mode)


@app.post("/admin/reset")
def reset_store() -> dict[str, str]:
    conn = _get_db_conn()
    try:
        with conn:
            conn.execute("DELETE FROM telemetry_log")
    finally:
        conn.close()
    _fault_mode["force_500"] = False
    _fault_mode["delay_sec"] = 0.0
    return {"status": "reset"}


@app.get("/api/machine-telemetry")
def list_telemetry() -> dict[str, Any]:
    """Return persistently stored telemetry records in arrival order."""
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            """
            SELECT event_id, device_id, capture_ts AS timestamp, timestamp_iso,
                   status, cycle_count, temperature, ingested_at
            FROM telemetry_log
            ORDER BY id ASC
            """
        ).fetchall()
        records = [dict(r) for r in rows]
    finally:
        conn.close()
    return {"count": len(records), "records": records}


@app.post("/api/machine-telemetry", status_code=status.HTTP_200_OK)
def ingest_telemetry(
    payload: TelemetryPayload,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    token = authorization.removeprefix("Bearer ").strip()
    if token != EXPECTED_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Bearer token",
        )

    if _fault_mode["delay_sec"] > 0:
        time.sleep(_fault_mode["delay_sec"])

    if _fault_mode["force_500"]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Simulated backend outage (HTTP 500)",
        )

    ingested_at = datetime.now(timezone.utc).isoformat()
    conn = _get_db_conn()
    try:
        with conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO telemetry_log (
                    event_id, device_id, capture_ts, timestamp_iso,
                    status, cycle_count, temperature, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.event_id,
                    payload.device_id,
                    payload.timestamp,
                    payload.timestamp_iso,
                    payload.status,
                    payload.cycle_count,
                    payload.temperature,
                    ingested_at,
                ),
            )
            inserted = cur.rowcount > 0
        total = int(
            conn.execute("SELECT COUNT(*) AS cnt FROM telemetry_log").fetchone()["cnt"]
        )
    finally:
        conn.close()

    if not inserted:
        return {
            "status": "duplicate_ignored",
            "event_id": payload.event_id,
            "ingested_at": ingested_at,
        }

    return {
        "status": "accepted",
        "event_id": payload.event_id,
        "total_received": total,
    }
