# Data Flow Specification

1. **Machine Register Generation (`simulator/`):**
   - `0x0000` (`40001`): `uint16` Machine State (`0 = Idle`, `1 = Running`).
   - `0x0001` (`40002`): `uint16` Cycle Counter (increments every 5 seconds).
   - `0x0002–0x0003` (`40003–40004`): IEEE 754 `float32` Tool Temperature (`68.5°C – 85.2°C`).

2. **Edge Polling & Normalization (`edge/main.py`):**
   - Polls every `2.0s` using monotonic loop timing.
   - Decodes temperature with `decode_float32(hi, lo, word_order="big", byte_order="big")`.
   - Builds JSON payload with `device_id`, `timestamp` (UTC epoch), `timestamp_iso`, `status`, `cycle_count`, `temperature`, and `event_id` (`{device_id}_{seq:06d}_{ts}`).

3. **Store-and-Forward Persistence (`edge/buffer.py`):**
   - Every captured payload is inserted into `edge_buffer` (`INSERT OR IGNORE`) with `status = 'PENDING'`.
   - `drain_fifo_buffer()` queries `WHERE status = 'PENDING' ORDER BY capture_ts ASC, id ASC`.

4. **Upstream Delivery & Confirmation:**
   - Sends HTTP POST `/api/machine-telemetry` (verifies `200 OK`) and MQTT publish (verifies QoS 1 `PUBACK`).
   - Only after confirmed delivery does SQLite update `status = 'DELIVERED'`.
   - Backend inserts into `telemetry_log` with `UNIQUE(event_id)` so retries never create duplicate records.
