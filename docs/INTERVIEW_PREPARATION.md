# Stage 1 Technical Interview Preparation

## Q1: Why use SQLite instead of a Python list in RAM for offline buffering?
A Python list in RAM is volatile—if the edge device reboots or loses power during a 4-hour Wi-Fi outage, all buffered production data is lost. SQLite writes atomically to disk using transactions (`WAL` mode), surviving restarts.

## Q2: How do you decode `40101 = 0x4248` and `40102 = 0x0000` as a 32-bit float?
Combine in Big-Endian word order to get `0x42480000` (`0100 0010 0100 1000 0000 ...`).
- Sign bit = `0` (positive)
- Exponent = `10000100` (`132 - 127 = 5`)
- Mantissa = `1 + 2^-1 + 2^-4 = 1.5625`
- Value = `1.5625 * 2^5 = 50.0`.

## Q3: How do you prevent duplicate records if the backend saves a record but the HTTP 200 ACK is lost?
Every edge payload includes a deterministic `event_id` (`{device_id}_{seq}_{capture_ts}`) used as an idempotency key. The backend's `telemetry_log` table enforces `UNIQUE(event_id)` via `INSERT OR IGNORE`, returning `200 OK (duplicate_ignored)` so the edge safely marks the row `DELIVERED` without duplicating production counts.

## Q4: Why do we attach timestamps on the edge instead of the backend?
During an outage, records may sit in SQLite for minutes or hours before delivery. Server-side timestamps would record *arrival time*, corrupting time-series history and OEE calculations. Edge-side `capture_ts` preserves the true physical event time.

## Q5: How do you distinguish downstream fieldbus failures from upstream network failures?
Downstream Modbus failures (`[DOWNSTREAM FIELDBUS]`) mean the sensor/PLC link is broken (no new machine data can be read), while upstream failures (`[UPSTREAM TRANSPORT]`) mean the machine is still being polled and buffered locally while the cloud/broker is unreachable.
