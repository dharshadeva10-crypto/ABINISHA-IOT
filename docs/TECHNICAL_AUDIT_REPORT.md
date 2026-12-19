# Technical Audit & Verification Report — Stage 1

**Audit Date:** 2026-12-18  
**Automated Test Suite:** `.\.venv\Scripts\python.exe -m pytest -v` -> **11 passed, 0 failed** (`9.29s`)

## 1. Implemented & Verified Components
- **Modbus TCP Simulator (`simulator/`):** `machine_model.py` + `modbus_server.py` exposing HR `40001–40004` (`0x0000–0x0003`), 5s cycle counter, `68.5–85.2°C` IEEE 754 float32 temperature.
- **Edge Agent (`edge/`):** `main.py` polling every 2s, `decoder.py` (`0x42480000 -> 50.0`), `telemetry.py` (UTC timestamp + deterministic `event_id`), `modbus_client.py` (state-transition logging without spam).
- **MQTT & REST (`edge/mqtt_client.py`, `edge/rest_client.py`, `backend/app.py`):** Mosquitto QoS 1 + LWT on `factory/machine_001/telemetry`; FastAPI `POST /api/machine-telemetry` with `200`/`400`/`401`/`500` handling, timeout testing, and persistent SQLite `telemetry_log` (`UNIQUE(event_id)`).
- **SQLite Offline Buffer & FIFO (`edge/buffer.py`):** `edge_buffer` (WAL mode, `ORDER BY capture_ts ASC, id ASC`), `edge_runtime_status`, and `edge_events` audit table.
- **Demonstration Dashboard (`dashboard/`):** Light Theme UI showing Machine Telemetry, Communication Status, Offline Queue (`oldest_pending`, `latest_delivery_ts`), real `System Events`, Live MQTT feed, SQLite `edge_buffer`, and `backend_telemetry.db` arrival order.

## 2. Official 4-Requirement Verification Evidence
1. **Normal Modbus Reading & Publishing:** Verified in `tests/test_modbus.py`, `tests/test_mqtt.py`, `tests/test_delivery.py`, and `recordings/OneBook_Labs_IIoT_Final_Demo.mp4` (`00:25`).
2. **Modbus Disconnection & Recovery:** Verified in `tests/test_modbus.py` (unreachable port + socket timeout) and live in `OneBook_Labs_IIoT_Final_Demo.mp4` (`01:05` -> `01:40`).
3. **SQLite Offline Persistence:** Verified in `tests/test_buffer.py` (reopen from disk) and `OneBook_Labs_IIoT_Final_Demo.mp4` (`01:40`, `Pending: 9`).
4. **FIFO Delivery After Recovery:** Verified in `tests/test_recovery.py` (`timestamps == sorted(timestamps)`, `len(set(event_ids)) == 6`) and live dashboard `backend_telemetry.db` arrival order.
