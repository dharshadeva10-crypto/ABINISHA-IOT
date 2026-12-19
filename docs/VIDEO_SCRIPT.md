# Demonstration Video Script (2:00 – 2:45)

Target output file: `recordings/onebook_iiot_stage1_demo.mp4`

## Recommended 6-Part Timeline

- **0:00–0:20 — Project Introduction:** Show project folder and `docs/ARCHITECTURE.md`.
  > "This project demonstrates an Industrial IoT telemetry pipeline using Modbus, MQTT, REST API, and SQLite. It simulates an industrial machine and ensures reliable telemetry collection during network failures."
- **0:20–0:45 — Modbus Communication:** Show Modbus simulator (`simulator/modbus_server.py`) and Edge Agent (`edge/main.py`) polling machine state, cycle counter, and float32 temperature every 2 seconds.
- **0:45–1:05 — MQTT & REST Communication:** Show Mosquitto subscriber (`scripts/mqtt_subscriber.py`) and FastAPI backend (`backend/app.py`) receiving JSON telemetry (`200 OK`).
- **1:05–1:35 — Failure Simulation:** Disconnect Modbus briefly (show `[DOWNSTREAM FIELDBUS]` recovery), then inject backend outage (`force_500=true`) and show `[UPSTREAM TRANSPORT]` with SQLite `pending` count growing.
- **1:35–2:05 — Recovery & FIFO Backfill:** Restore backend (`force_500=false`), show `[BACKFILL]` draining queued records in chronological order.
- **2:05–2:30 — Final Verification:** Run `scripts/inspect_db.py` and `pytest -v`.
  > "This demonstrates the store-and-forward mechanism. Even when the backend becomes unavailable, the edge system continues collecting and storing telemetry. Once connectivity is restored, pending records are delivered in chronological order without losing the original timestamps."
