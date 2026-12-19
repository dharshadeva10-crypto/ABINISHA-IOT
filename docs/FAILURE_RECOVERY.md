# Failure Modes & Recovery Engineering

## Downstream vs. Upstream Failure Classification

| Category | Examples | Log Tag | Edge Action |
| :--- | :--- | :--- | :--- |
| **Downstream Fieldbus** | Modbus server stopped, Modbus read timeout | `[DOWNSTREAM FIELDBUS]` | Skips current poll, keeps loop alive, continues draining any existing SQLite backlog, auto-reconnects on next 2s cycle |
| **Upstream Transport** | HTTP 500, HTTP timeout, REST stopped, MQTT broker stopped | `[UPSTREAM TRANSPORT]` | Keeps polling machine every 2s, persists readings in SQLite `edge_buffer`, applies exponential backoff (`2s -> 4s -> 8s -> 16s`) |

## Verified Failure Scenarios

- **A/B. Modbus Disconnected & Timeout:** `EdgeModbusClient` catches `ModbusException`, `OSError`, and `TimeoutError`, closes the broken socket, and returns `None`.
- **C. MQTT Broker Stopped:** `EdgeMqttPublisher` detects disconnect via `on_disconnect`, clears `_connected` event, and auto-reconnects via `loop_start()`.
- **D/E/F/G. REST Stopped / HTTP 500 / Timeout / Network Drop:** `EdgeRestClient` catches `requests.RequestException` or non-2xx status codes and keeps records `PENDING` in SQLite.
- **H/I. Queued Records & Recovery:** `drain_fifo_buffer()` drains `PENDING` records in strict chronological order (`ORDER BY capture_ts ASC, id ASC`).
- **J. Duplicate Delivery / Lost ACK:** Deterministic `event_id` + `INSERT OR IGNORE` in `backend_telemetry.db` guarantees `duplicate_ignored` (`200 OK`) with zero duplicate rows.
