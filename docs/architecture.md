# System Architecture

## Overview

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
                                    |  FastAPI REST (8000)  |           |   (edge_buffer.db)    |
                                    |  (backend_telemetry.db)|          +-----------+-----------+
                                    +-----------------------+                       |
                                                ^                                   |
                                                |       [Network Restored]          |
                                                +------- FIFO Ordered Backfill -----+
```

## Module Responsibilities

- `simulator/machine_model.py` & `modbus_server.py`: Simulates Holding Registers `40001–40004` (`0x0000–0x0003`) over Modbus TCP.
- `edge/modbus_client.py`: Resilient Modbus TCP client with timeout and disconnect handling.
- `edge/decoder.py`: Decodes `uint16` and configurable big/little-endian IEEE 754 `float32`.
- `edge/telemetry.py`: Builds normalized JSON payloads with UTC capture timestamps and deterministic `event_id`.
- `edge/buffer.py`: Persistent SQLite `edge_buffer` WAL-mode FIFO queue.
- `edge/mqtt_client.py`: Paho MQTT publisher with QoS 1 PUBACK verification, auto-reconnect, and LWT.
- `edge/rest_client.py`: Authenticated HTTP POST client (`Bearer` token) verifying `2xx` responses.
- `backend/app.py`: FastAPI receiver validating payloads (`400`), Bearer tokens (`401`), and storing unique events in `database/backend_telemetry.db`.
