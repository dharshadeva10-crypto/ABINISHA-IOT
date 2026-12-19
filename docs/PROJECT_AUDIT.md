# Project Audit — OneBook Labs IIoT Stage 1

**Audit Date:** 2026-12-18  
**Workspace:** `c:\PREPARING IOT`

## 1. Project Inventory (Before Remediation)

| Path | Status | Notes |
| :--- | :--- | :--- |
| `simulator/machine_model.py` | Implemented | State (0/1), cycle counter (+1/5s), temp 68.5–85.2°C, IEEE754 encoder |
| `simulator/modbus_server.py` | Implemented | `pymodbus` `SimData`/`SimDevice` TCP server on `127.0.0.1:5020` |
| `edge/modbus_client.py` | Implemented | Polls HR 40001–40004, catches `ModbusException`/`OSError`/`TimeoutError` |
| `edge/decoder.py` | Implemented | `uint16`, machine state, configurable big/little-endian `float32` |
| `edge/telemetry.py` | Implemented | Normalized JSON + UTC timestamp + deterministic `event_id` |
| `edge/buffer.py` | Implemented | SQLite `edge_buffer` with WAL mode, `UNIQUE(event_id)`, FIFO query |
| `edge/mqtt_client.py` | Partial | Publisher with QoS 1 & LWT; no standalone subscriber script or MQTT test |
| `edge/rest_client.py` | Implemented | `requests.Session` POST with Bearer token and timeout |
| `edge/main.py` | Implemented | 2s poll loop, SQLite enqueue-first, exponential backoff, FIFO drain |
| `backend/app.py` | Partial | FastAPI receiver works, but uses in-memory `list`/`set` instead of persistent SQLite DB; returns 422 instead of 400 on invalid payload |
| `tests/` | Partial | 9 tests pass, but missing MQTT pub/sub tests, HTTP 400 test, HTTP/Modbus timeout tests, and REST-stopped / ack-lost tests |
| `scripts/` | Missing | No `mqtt_subscriber.py` or `inspect_db.py` helper scripts |
| `recordings/` | Missing | `stage1_demo.mp4` exists in root, not `recordings/onebook_iiot_stage1_demo.mp4`; no voiceover & had focus overlap |
| Git repository | Missing | `.git` not initialized |

## 2. Critical Bugs & Gaps Identified

1. **Non-persistent backend storage:** `backend/app.py` loses received records and `seen_event_ids` on restart.
2. **HTTP 400 status code gap:** FastAPI validation returns `422 Unprocessable Entity` instead of `400 Bad Request`.
3. **MQTT verification gap:** `Mosquitto 2.1.4` is installed, but no automated test verifies live MQTT publish/subscribe, broker outage, or reconnect.
4. **Failure scenario coverage gap:** Missing explicit tests for Modbus timeout, HTTP timeout, REST server stopped, MQTT broker stopped, and ACK-lost duplicate retry.
5. **Deliverable structure & Git:** Missing `git init`, `scripts/`, `recordings/`, `docs/DATA_FLOW.md`, `docs/FAILURE_RECOVERY.md`, `docs/TEST_REPORT.md`, and `docs/FINAL_AUDIT.md`.

## 3. Baseline Completion Estimate

- **Core Pipeline & Simulation:** ~75%
- **Overall Stage 1 Readiness (with docs, tests, Git, and verified video):** **~68%**
