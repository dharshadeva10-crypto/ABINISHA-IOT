"""Unit tests for SQLite FIFO offline buffer persistence and idempotency."""

from pathlib import Path

from edge.buffer import EdgeBuffer
from edge.telemetry import build_telemetry_payload


def test_sqlite_fifo_persistence_and_deduplication(tmp_path: Path) -> None:
    db_file = tmp_path / "test_edge.db"
    buf = EdgeBuffer(db_file)

    p1 = build_telemetry_payload("EDGE-SIM-01", "Running", 10, 72.1, 1, capture_ts=1000)
    p2 = build_telemetry_payload("EDGE-SIM-01", "Running", 11, 73.2, 2, capture_ts=1002)
    p3 = build_telemetry_payload("EDGE-SIM-01", "Running", 12, 74.3, 3, capture_ts=1004)

    assert buf.enqueue(p1) is True
    assert buf.enqueue(p1) is False  # Duplicate event_id rejected
    assert buf.enqueue(p2) is True
    assert buf.enqueue(p3) is True
    assert buf.count_pending() == 3
    buf.close()

    # Re-open from disk to prove persistence
    reopened = EdgeBuffer(db_file)
    pending = reopened.get_pending(limit=10)
    assert [item.event_id for item in pending] == [
        p1["event_id"],
        p2["event_id"],
        p3["event_id"],
    ]

    reopened.mark_failed(p1["event_id"], "HTTP 500")
    assert reopened.get_pending(limit=1)[0].retry_count == 1

    reopened.mark_delivered(p1["event_id"])
    assert reopened.count_pending() == 2
    assert reopened.count_delivered() == 1
    assert reopened.get_pending(limit=10)[0].event_id == p2["event_id"]
    reopened.close()
