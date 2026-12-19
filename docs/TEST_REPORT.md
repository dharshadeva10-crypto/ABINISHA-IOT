# Test Report — OneBook Labs IIoT Stage 1

**Command Executed:**
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

**Execution Date:** 2026-12-18  
**Result:** **11 passed, 0 failed** in `9.36s`

## Test Breakdown

| Test Case | File | Status | What Was Verified |
| :--- | :--- | :--- | :--- |
| `test_sqlite_fifo_persistence_and_deduplication` | `tests/test_buffer.py` | PASSED | SQLite `edge_buffer` disk persistence across reopen, `event_id` deduplication, `retry_count`, FIFO order |
| `test_decode_float32_pdf_example` | `tests/test_decoder.py` | PASSED | `0x4248` + `0x0000` -> `50.0` (exact PDF example) |
| `test_decode_float32_little_word_order` | `tests/test_decoder.py` | PASSED | Word-swapped `0x0000` + `0x4248` -> `50.0` |
| `test_encode_decode_roundtrip` | `tests/test_decoder.py` | PASSED | `IndustrialMachineModel` encoding matches `decode_float32` |
| `test_decode_machine_state_and_uint16` | `tests/test_decoder.py` | PASSED | `0->Idle`, `1->Running`, `2->Fault(2)`, `uint16` |
| `test_invalid_endianness_raises` | `tests/test_decoder.py` | PASSED | Rejects invalid word/byte order parameters |
| `test_rest_endpoint_200_400_401_500_and_idempotency` | `tests/test_delivery.py` | PASSED | HTTP `200`, `400`, `401`, `500`, and `duplicate_ignored` in SQLite |
| `test_rest_client_timeout_and_connection_refused` | `tests/test_delivery.py` | PASSED | Slow backend timeout (`0.3s`) and stopped backend connection refused |
| `test_modbus_read_and_graceful_disconnect` | `tests/test_modbus.py` | PASSED | Live Modbus TCP read, unreachable port, and socket read timeout |
| `test_mqtt_publish_subscribe_and_broker_recovery` | `tests/test_mqtt.py` | PASSED | Live Mosquitto QoS 1 pub/sub, broker stop detection, auto-reconnect |
| `test_end_to_end_outage_and_fifo_recovery` | `tests/test_recovery.py` | PASSED | Full pipeline: normal -> HTTP 500 outage -> SQLite queue -> chronological FIFO backfill |
