"""Launch the full 5-service OneBook Labs IIoT stack for live demo & browser view."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

MOSQUITTO_EXE = Path(r"C:\Program Files\mosquitto\mosquitto.exe")


def main() -> None:
    py = sys.executable
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["DEVICE_ID"] = "machine_001"
    env["MQTT_TOPIC"] = "factory/machine_001/telemetry"
    env["MQTT_ENABLED"] = "true"

    procs: list[subprocess.Popen] = []
    try:
        if MOSQUITTO_EXE.exists():
            procs.append(
                subprocess.Popen(
                    [str(MOSQUITTO_EXE), "-p", "1883"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )

        procs.append(
            subprocess.Popen(
                [py, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"],
                env=env,
            )
        )
        procs.append(
            subprocess.Popen([py, "-m", "simulator.modbus_server"], env=env)
        )
        procs.append(
            subprocess.Popen(
                [py, "-m", "uvicorn", "dashboard.app:app", "--host", "127.0.0.1", "--port", "8050", "--log-level", "warning"],
                env=env,
            )
        )
        time.sleep(1.5)
        procs.append(subprocess.Popen([py, "-m", "edge.main"], env=env))

        print("All 5 services running:", flush=True)
        print("  - IIoT Dashboard : http://127.0.0.1:8050", flush=True)
        print("  - FastAPI Swagger: http://127.0.0.1:8000/docs", flush=True)
        print("  - Modbus TCP     : 127.0.0.1:5020", flush=True)
        print("  - Mosquitto MQTT : 127.0.0.1:1883 (topic: factory/machine_001/telemetry)", flush=True)

        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\nStopping all services...", flush=True)
    finally:
        for p in reversed(procs):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()


if __name__ == "__main__":
    main()
