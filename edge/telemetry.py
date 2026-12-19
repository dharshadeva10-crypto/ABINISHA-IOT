"""Normalized telemetry payload builder with capture timestamps and idempotency keys."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any


def build_telemetry_payload(
    device_id: str,
    status: str,
    cycle_count: int,
    temperature: float,
    sequence_num: int,
    capture_ts: int | None = None,
) -> dict[str, Any]:
    """Create a consistent telemetry dictionary preserving original capture time."""
    ts = int(time.time()) if capture_ts is None else int(capture_ts)
    ts_iso = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    event_id = f"{device_id}_{sequence_num:06d}_{ts}"

    return {
        "event_id": event_id,
        "device_id": device_id,
        "timestamp": ts,
        "timestamp_iso": ts_iso,
        "status": status,
        "cycle_count": int(cycle_count),
        "temperature": round(float(temperature), 2),
    }


def serialize_payload(payload: dict[str, Any]) -> str:
    """Serialize telemetry dictionary to compact JSON string."""
    return json.dumps(payload, separators=(",", ":"), sort_keys=False)
