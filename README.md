# OneBook Labs — IIoT & MES Hardware Engineering Internship (Stage 1 Remote Simulation)

A zero-hardware, end-to-end **Modbus TCP → Edge Agent → MQTT / REST → SQLite FIFO Store-and-Forward** telemetry pipeline built for the OneBook Labs Stage 1 pre-screening evaluation.

## Architecture

```
+-----------------------+       Poll every 2s       +---------------------------+
|  Simulated Machine    | <======================== |       Edge Agent          |
|  (pymodbus TCP Slave) |   HR 40001 - 40004        |  - Decodes IEEE754 Float  |
|  127.0.0.1:5020       |                           |  - Attaches Timestamp/ID  |
+-----------------------+                           +-------------+-------------+
                                                                  |
                                                +-----------------+-----------------+
                                                |                                   |
                                       [Network Online]                    [Network Offline]
                                                |                                   |
                                                v                                   v
                                    +-----------------------+           +-----------------------+
                                    |  Mosquitto MQTT (1883)|           |   SQLite Edge Buffer  |
                                    |  FastAPI REST (8000)  |           |   (database/edge_     |
                                    +-----------------------+           |    buffer.db)         |
                                                ^                       +-----------+-----------+
                                                |                                   |
                                                |       [Network Restored]          |
                                                +------- FIFO Ordered Backfill -----+
```

## Holding Register Map

| Register Address (0-based) | Documentation Index (1-based) | Data Type | Meaning | Simulated Behavior |
| :--- | :--- | :--- | :--- | :--- |
| `0x0000` | `40001` | 16-bit Unsigned INT | Machine State | `0 = Idle`, `1 = Running` |
| `0x0001` | `40002` | 16-bit Unsigned INT | Cycle Counter | Increments by 1 every 5s |
| `0x0002–0x0003` | `40003–40004` | 32-bit IEEE 754 Float | Tool Temperature | Oscillates `68.5°C` – `85.2°C` |

## Project Structure

- `simulator/` — `machine_model.py` (state, cycle counter, float32 encoder) and `modbus_server.py` (pymodbus TCP server).
- `edge/` — `modbus_client.py`, `decoder.py`, `telemetry.py`, `mqtt_client.py`, `rest_client.py`, `buffer.py` (SQLite FIFO), and `main.py` (2s polling loop & backfill).
- `backend/` — `app.py` (FastAPI receiver with Bearer token auth, idempotency check, and `/admin/fault` outage simulation).
- `scripts/` — `mqtt_subscriber.py` (live MQTT topic viewer) and `inspect_db.py` (SQLite buffer/backend inspector).
- `tests/` — Automated unit & end-to-end integration tests (`pytest`, 11/11 passing).
- `docs/` — `PROJECT_AUDIT.md`, `ARCHITECTURE.md`, `DATA_FLOW.md`, `FAILURE_RECOVERY.md`, `TEST_REPORT.md`, `VIDEO_SCRIPT.md`, and `FINAL_AUDIT.md`.
- `recordings/` — `onebook_iiot_stage1_demo.mp4` (unedited Stage 1 screencast).

## Quick Setup & Run (Windows PowerShell)

### 1. Activate Virtual Environment
```powershell
.\.venv\Scripts\Activate.ps1
```

### 2. Start Services (4 Terminals)

**Terminal 1 — Mosquitto MQTT Broker:**
```powershell
& "C:\Program Files\mosquitto\mosquitto.exe" -v
```

**Terminal 2 — FastAPI Mock MES Backend:**
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

**Terminal 3 — Modbus TCP Machine Simulator:**
```powershell
.\.venv\Scripts\python.exe -m simulator.modbus_server
```

**Terminal 4 — Edge Agent (Polls every 2s):**
```powershell
.\.venv\Scripts\python.exe -m edge.main
```

## Fault Injection & FIFO Recovery Demo

1. **Simulate Backend Outage (HTTP 500):**
   ```powershell
   Invoke-RestMethod -Method Post "http://127.0.0.1:8000/admin/fault?force_500=true"
   ```
   Observe `[UPSTREAM TRANSPORT] Delivery failed... Buffered in SQLite (pending=N)` while polling continues uninterrupted.

2. **Restore Backend:**
   ```powershell
   Invoke-RestMethod -Method Post "http://127.0.0.1:8000/admin/fault?force_500=false"
   ```
   Observe `[BACKFILL] Attempting FIFO drain...` delivering all queued records in chronological order.

3. **Simulate Modbus Slave Disconnect:**
   Stop Terminal 3 (`Ctrl+C`) -> observe `[DOWNSTREAM FIELDBUS]` warning without crashing -> restart Terminal 3 -> automatic reconnection.

## Run Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
