"""Tests for FastAPI REST telemetry ingestion: 200, 400, 401, 500, timeout, and persistence."""

import threading
import time
from pathlib import Path

import requests
import uvicorn
from fastapi.testclient import TestClient

from backend.app import EXPECTED_TOKEN, app
from edge.rest_client import EdgeRestClient
from edge.telemetry import build_telemetry_payload


def test_rest_endpoint_200_400_401_500_and_idempotency(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("BACKEND_DB_PATH", str(tmp_path / "backend_test.db"))
    client = TestClient(app)
    client.post("/admin/reset")

    payload = build_telemetry_payload(
        "machine_001", "Running", 50, 75.5, 1, capture_ts=1711972800
    )

    # 1. HTTP 401 Unauthorized
    resp_unauth = client.post("/api/machine-telemetry", json=payload)
    assert resp_unauth.status_code == 401

    # 2. HTTP 400 Bad Request on invalid JSON payload
    headers = {"Authorization": f"Bearer {EXPECTED_TOKEN}"}
    resp_bad = client.post(
        "/api/machine-telemetry", json={"device_id": "X"}, headers=headers
    )
    assert resp_bad.status_code == 400

    # 3. HTTP 200 Accepted
    resp_ok = client.post("/api/machine-telemetry", json=payload, headers=headers)
    assert resp_ok.status_code == 200
    assert resp_ok.json()["status"] == "accepted"

    # 4. Duplicate event_id (e.g., ACK-lost retry) ignored idempotently
    resp_dup = client.post("/api/machine-telemetry", json=payload, headers=headers)
    assert resp_dup.status_code == 200
    assert resp_dup.json()["status"] == "duplicate_ignored"
    assert client.get("/api/machine-telemetry").json()["count"] == 1

    # 5. HTTP 500 Internal Server Error
    client.post("/admin/fault?force_500=true")
    p2 = build_telemetry_payload(
        "machine_001", "Running", 51, 76.0, 2, capture_ts=1711972802
    )
    resp_500 = client.post("/api/machine-telemetry", json=p2, headers=headers)
    assert resp_500.status_code == 500
    client.post("/admin/fault?force_500=false")


def test_rest_client_timeout_and_connection_refused(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BACKEND_DB_PATH", str(tmp_path / "backend_timeout.db"))
    port = 18002
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    time.sleep(0.6)

    base_url = f"http://127.0.0.1:{port}"
    try:
        requests.post(f"{base_url}/admin/reset", timeout=2.0)
        requests.post(f"{base_url}/admin/fault?delay_sec=1.5", timeout=2.0)

        rest = EdgeRestClient(
            url=f"{base_url}/api/machine-telemetry",
            token=EXPECTED_TOKEN,
            timeout=0.3,
        )
        p = build_telemetry_payload("machine_001", "Running", 1, 74.0, 1)
        ok, err = rest.post_telemetry(p)
        assert ok is False
        assert err is not None and "timeout" in err.lower() or "timed out" in err.lower()
        rest.close()
    finally:
        server.should_exit = True

    # Connection refused (backend stopped)
    stopped_rest = EdgeRestClient(
        url="http://127.0.0.1:18999/api/machine-telemetry",
        token=EXPECTED_TOKEN,
        timeout=0.5,
    )
    p2 = build_telemetry_payload("machine_001", "Running", 2, 74.0, 2)
    ok2, err2 = stopped_rest.post_telemetry(p2)
    assert ok2 is False
    assert err2 is not None
    stopped_rest.close()
