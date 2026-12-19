"""Inspect SQLite edge_buffer and backend telemetry_log records."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def show_table(db_path: str, query: str, label: str) -> None:
    p = Path(db_path)
    if not p.exists():
        print(f"[{label}] Database not found: {db_path}")
        return
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute(query).fetchall()]
        print(f"\n=== {label} ({len(rows)} shown) ===")
        for r in rows:
            print(r)
    finally:
        conn.close()


if __name__ == "__main__":
    show_table(
        "database/edge_buffer.db",
        "SELECT id, event_id, capture_ts_iso, status, retry_count FROM edge_buffer ORDER BY id DESC LIMIT 10",
        "SQLite edge_buffer (latest 10)",
    )
    show_table(
        "database/backend_telemetry.db",
        "SELECT id, event_id, timestamp_iso, status, cycle_count, temperature FROM telemetry_log ORDER BY id DESC LIMIT 10",
        "SQLite backend telemetry_log (latest 10)",
    )
