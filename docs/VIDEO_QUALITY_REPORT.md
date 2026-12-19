# Video Quality Verification Report

**File:** `recordings/OneBook_Labs_IIoT_Final_Demo.mp4`  
**Verification Date:** 2026-12-18

## 1. Technical Metadata (`ffprobe`)

- **Playable:** Yes (`h264`, `yuv420p`)
- **Resolution:** `1920x1080`
- **Duration:** `153.80 seconds` (`02:33`)
- **File Size:** `4,520,000 bytes` (~4.31 MB)
- **Audio Stream:** None (narrate using `recordings/OneBook_Labs_IIoT_Final_Demo_Narration.txt`)

## 2. Visual Frame Inspection

- **00:25:** Dashboard shows `Machine State: Running`, `75.68 °C`, `Cycle Counter: 105`, `Modbus/MQTT/REST` green, live gauge + trend chart, and live `factory/machine_001/telemetry` MQTT messages.
- **01:00:** Dashboard shows `Machine State: Disconnected` and `Machine Link (Modbus): Disconnected` (red pills).
- **01:35:** Dashboard shows Modbus recovered (`Running` / `Connected`), `Cloud Server (REST): Error 500`, `Saved Locally (Pending): 9`, `Oldest: machine_001_000035_1797592951 (11:22:31)`, `Failed Attempts: 3`.
- **02:25:** Dashboard scrolled to show `Local Offline Queue` (`DELIVERED`), `System Events` (`MODBUS_DISCONNECT` -> `MODBUS_RECONNECT` -> `UPSTREAM_FAILURE` -> `UPSTREAM_RECOVERY`), and `Server Database Arrival Order` (`backend_telemetry.db` IDs `57..60` in strict chronological order).

## 3. Verdict

- **Video Track:** **PASS** — Demonstrates all 4 official requirements with real SQLite, MQTT, Modbus, and REST evidence.
- **Audio Track:** **PENDING USER VOICEOVER** — Add your voiceover in Clipchamp/OBS using `recordings/OneBook_Labs_IIoT_Final_Demo_Narration.txt`.
