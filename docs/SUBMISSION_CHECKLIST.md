# Final Submission Checklist — OneBook Labs Stage 1

- [x] **Modbus Simulator:** `simulator/modbus_server.py` (`40001–40004`, 5s cycle, float32 temp)
- [x] **Edge Agent:** `edge/main.py` (2s poll, IEEE 754 decode, state-transition logging, `edge_events`)
- [x] **MQTT & REST:** Mosquitto (`factory/machine_001/telemetry`, QoS 1) + FastAPI (`database/backend_telemetry.db`)
- [x] **SQLite Offline Buffer & FIFO:** `edge/buffer.py` (`edge_buffer.db`, strict chronological drain, `UNIQUE(event_id)`)
- [x] **Live Light Theme Dashboard:** `dashboard/app.py` (`http://127.0.0.1:8050`) with Queue, System Events, and Server Arrival Order
- [x] **Automated Tests:** `.\.venv\Scripts\python.exe -m pytest -v` -> **11 passed, 0 failed**
- [x] **Video Track Recorded:** `recordings/OneBook_Labs_IIoT_Final_Demo.mp4` (`02:32`, `1920x1080`)
- [ ] **User Voiceover Added:** Record your voice using `recordings/OneBook_Labs_IIoT_Final_Demo_Narration.txt` (e.g., in Windows Clipchamp)
- [ ] **Pushed to GitHub:** Add your GitHub `origin` remote and `git push`
