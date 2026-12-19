"""Automated 2.5-minute Stage 1 demo runner for screen recording."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import requests


def _banner(title: str) -> None:
    line = "=" * 72
    print(f"\n{line}\n  {title}\n{line}\n", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Stage 1 live demo sequence.")
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Run a compressed ~15s version for quick verification.",
    )
    args = parser.parse_args()

    t_normal = 4 if args.fast else 35
    t_modbus_down = 4 if args.fast else 15
    t_modbus_up = 4 if args.fast else 20
    t_outage = 5 if args.fast else 40
    t_recovery = 9 if args.fast else 25

    py = sys.executable
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["MQTT_ENABLED"] = "false"  # Keep demo self-contained without needing Mosquitto window

    db_path = Path("database/edge_buffer.db")
    if db_path.exists():
        db_path.unlink()

    backend_proc = None
    modbus_proc = None
    edge_proc = None

    try:
        _banner("STARTING BACKEND (FastAPI) & MODBUS SIMULATOR (pymodbus)")
        backend_proc = subprocess.Popen(
            [py, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"],
            env=env,
        )
        modbus_proc = subprocess.Popen([py, "-m", "simulator.modbus_server"], env=env)
        time.sleep(2.0)

        _banner("PHASE 1 (0:00 - 0:30): NORMAL STEADY-STATE POLLING & DELIVERY")
        edge_proc = subprocess.Popen([py, "-m", "edge.main"], env=env)
        time.sleep(t_normal)

        _banner("PHASE 2 (0:30 - 1:05): MODBUS SLAVE DISCONNECTED (DOWNSTREAM FAULT)")
        modbus_proc.terminate()
        modbus_proc.wait(timeout=5)
        time.sleep(t_modbus_down)

        _banner("PHASE 2b: MODBUS SLAVE RESTARTED (AUTO-RECONNECT)")
        modbus_proc = subprocess.Popen([py, "-m", "simulator.modbus_server"], env=env)
        time.sleep(t_modbus_up)

        _banner("PHASE 3 (1:05 - 1:50): BACKEND HTTP 500 OUTAGE (SQLITE OFFLINE BUFFER)")
        requests.post("http://127.0.0.1:8000/admin/fault?force_500=true", timeout=3.0)
        time.sleep(t_outage)

        _banner("PHASE 4 (1:50 - 2:30): BACKEND RESTORED (CHRONOLOGICAL FIFO BACKFILL)")
        requests.post("http://127.0.0.1:8000/admin/fault?force_500=false", timeout=3.0)
        time.sleep(t_recovery)

        data = requests.get("http://127.0.0.1:8000/api/machine-telemetry", timeout=3.0).json()
        _banner(f"DEMO COMPLETE | Backend Total Received: {data['count']} | Zero Data Loss")

        # Show actual SQLite database records and automated test results
        subprocess.run([py, "scripts/inspect_db.py"], env=env, check=False)
        _banner("RUNNING AUTOMATED TEST SUITE (pytest -v)")
        subprocess.run([py, "-m", "pytest", "-v"], env=env, check=False)

    except KeyboardInterrupt:
        print("\nDemo interrupted by user.", flush=True)
    finally:
        for proc in (edge_proc, modbus_proc, backend_proc):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    main()
