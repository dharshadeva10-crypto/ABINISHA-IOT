# Stage 1 Learning Guide — End-to-End Engineering Concepts

## 1. System Architecture
- **Simulated Machine (`simulator/`):** Exposes Holding Registers `40001–40004` (`0x0000–0x0003`) over Modbus TCP (`127.0.0.1:5020`).
- **Edge Agent (`edge/`):** Polls every 2s, decodes `uint16` and IEEE 754 `float32`, attaches UTC capture timestamp + `event_id`, persists to SQLite, and forwards via MQTT + REST.
- **SQLite Store-and-Forward (`edge/buffer.py`):** Prevents data loss during Wi-Fi/backend outages using `edge_buffer` (`PENDING` -> `DELIVERED` in strict `capture_ts ASC, id ASC` FIFO order).
- **Mosquitto MQTT (`1883`):** Lightweight pub/sub (`factory/machine_001/telemetry`, QoS 1, Last Will & Testament).
- **FastAPI Backend (`8000`):** Validates JSON (`400`), Bearer token (`401`), and persists unique events (`UNIQUE(event_id)`) in `database/backend_telemetry.db`.

## 2. Key Technical Mechanics
- **0-based vs 1-based Modbus Addressing:** Datasheet `40001` = protocol offset `0x0000` (Function Code `0x03`).
- **IEEE 754 Float32 Decoding:** Two 16-bit registers combine into 32 bits (1 Sign + 8 Exponent + 23 Mantissa). Example: `0x4248` + `0x0000` -> `0x42480000` = `50.0`.
- **Downstream vs Upstream Failures:**
  - *Downstream (Modbus):* Machine unreachable -> log once, keep loop alive, auto-reconnect.
  - *Upstream (MQTT/REST):* Backend down -> keep polling machine, buffer in SQLite, drain FIFO on recovery with exponential backoff (`2s -> 4s -> 8s -> 16s`).
