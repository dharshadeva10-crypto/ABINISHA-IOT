# Stage 1 Demonstration Video Script (2.5 Minutes / 150 Seconds)

**Requirement from PDF:** 2-to-3-minute unedited screencast with your voiceover.
**Recording Tool:** OBS Studio or Windows Game Bar (`Win + Alt + R`) or Snipping Tool (Video mode).

---

## Screen Layout Before Hitting Record
Arrange 4 terminal windows side-by-side (or 2x2 grid in VS Code):
1. **Top-Left:** Modbus Simulator (`.\.venv\Scripts\python.exe -m simulator.modbus_server`) — already running.
2. **Top-Right:** FastAPI Backend (`.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000`) — already running.
3. **Bottom-Left:** Edge Agent (`.\.venv\Scripts\python.exe -m edge.main`) — already running.
4. **Bottom-Right:** Control Terminal (for running `mosquitto_sub` or `Invoke-RestMethod` fault commands).

---

## Second-by-Second Script & Voiceover

### 0:00 – 0:30 | Intro & Normal Steady-State Operation
- **Show:** Point mouse/cursor at Top-Left (Modbus Sim), Top-Right (FastAPI `200 OK`), and Bottom-Left (Edge Agent logging `Polled EDGE-SIM-01... pending=0`).
- **Say:**
  > "Hi, I'm [Your Name], demonstrating my OneBook Labs Stage 1 IIoT remote simulation. On the top-left is my pymodbus TCP slave simulating holding registers 40001 to 40004: machine state, cycle counter incrementing every 5 seconds, and an IEEE 754 float32 tool temperature. On the bottom-left, my Edge Agent polls every 2 seconds, decodes the big-endian float32, attaches a capture timestamp and unique event ID, and delivers it to both Mosquitto MQTT and the FastAPI backend on the top-right with HTTP 200 OK."

### 0:30 – 1:05 | Modbus Slave Disconnection & Recovery
- **Action:** Click Top-Left (Modbus Simulator) and press `Ctrl+C` to stop it. Wait 5–6 seconds so Bottom-Left logs `[DOWNSTREAM FIELDBUS] Poll skipped; Modbus slave unavailable`. Then restart it (`Up Arrow` + `Enter`).
- **Say:**
  > "Now I'll simulate a downstream fieldbus failure by disconnecting the Modbus slave. As you can see in the Edge Agent logs, it catches the connection error, logs a downstream fieldbus warning, and keeps running without crashing. When I restart the Modbus simulator, the Edge Agent automatically reconnects and resumes polling on the next 2-second cycle."

### 1:05 – 1:50 | Backend Outage & SQLite Offline Persistence
- **Action:** In Bottom-Right terminal, run:
  `Invoke-RestMethod -Method Post "http://127.0.0.1:8000/admin/fault?force_500=true"`
  Wait ~10 seconds so 4–5 polls happen. Point to `pending=1`, `pending=2`, `pending=3`... and `[UPSTREAM TRANSPORT] Delivery failed (HTTP 500)`.
- **Say:**
  > "Next, I'll inject an upstream backend outage returning HTTP 500 Internal Server Error. Notice that the Edge Agent traps the failure, applies exponential backoff, and continues polling the machine every 2 seconds. Instead of dropping data, every reading is persisted to disk in the local SQLite edge_buffer table with its original capture timestamp, and the pending count grows."

### 1:50 – 2:30 | Network Recovery, FIFO Backfill & Summary
- **Action:** In Bottom-Right terminal, run:
  `Invoke-RestMethod -Method Post "http://127.0.0.1:8000/admin/fault?force_500=false"`
  Point to `[BACKFILL] Attempting FIFO drain...` in Bottom-Left, `200 OK` in Top-Right, and `pending=0`. Optionally run `(Invoke-RestMethod "http://127.0.0.1:8000/api/machine-telemetry").count` to show total records.
- **Say:**
  > "Now I restore the backend. On the next cycle, the Edge Agent detects recovery and drains the SQLite buffer in strict chronological FIFO order, delivering all queued records with their original timestamps and unique event IDs to prevent duplicates. Pending count returns to zero with zero data loss. Thank you!"
