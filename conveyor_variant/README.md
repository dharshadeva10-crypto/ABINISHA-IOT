# Conveyor C-07 IIoT Variant

This is a distinct presentation of the same required telemetry pipeline:

`Modbus TCP -> Edge Agent -> MQTT / REST -> SQLite FIFO store-and-forward`

The variant represents a packaging conveyor rather than the original machine.
It reports the same four-register format while presenting the cycle count as
cartons processed and temperature as motor temperature. It uses its own device
ID, MQTT topic, backend database, edge buffer, and service ports, so it can run
beside the original demo without mixing telemetry.
Each run stores its records separately in `conveyor_variant/video_data/`.

## Run on Windows

From the repository root, start it in a separate terminal:

```powershell
.\.venv\Scripts\python.exe -m conveyor_variant.run
```

Open the dashboard at <http://127.0.0.1:18051> and API documentation at
<http://127.0.0.1:18001/docs>. Stop the variant with `Ctrl+C` in its terminal.
It uses ports 15021, 18001, and 18051; the MQTT publisher targets the broker on
1883 and publishes under `factory/conveyor/C-07/telemetry`.

The simulator, backend, and dashboard code are variant-specific. It reuses the
assignment's edge agent and API contract so the expected polling, delivery,
offline buffering, and FIFO recovery behavior remain intact.
