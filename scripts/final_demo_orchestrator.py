"""Orchestrates the 154-second split-screen Stage 1 demonstration."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

import requests

MOSQUITTO_EXE = Path(r"C:\Program Files\mosquitto\mosquitto.exe")
CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def _position_console_right() -> None:
    """Snap the current PowerShell console to the right 35% of a 1920x1080 screen."""
    try:
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.MoveWindow(hwnd, 1220, 0, 700, 1040, True)
    except Exception:
        pass


def main() -> None:
    _position_console_right()
    py = sys.executable
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["DEVICE_ID"] = "machine_001"
    env["MQTT_TOPIC"] = "factory/machine_001/telemetry"
    env["MQTT_ENABLED"] = "true"

    for db in ("database/edge_buffer.db", "database/backend_telemetry.db"):
        p = Path(db)
        if p.exists():
            p.unlink()

    procs: list[subprocess.Popen] = []
    modbus_proc = None
    edge_proc = None

    try:
        if MOSQUITTO_EXE.exists():
            procs.append(
                subprocess.Popen(
                    [str(MOSQUITTO_EXE), "-p", "1883"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )

        backend_proc = subprocess.Popen(
            [py, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(backend_proc)

        modbus_proc = subprocess.Popen(
            [py, "-m", "simulator.modbus_server"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        dash_proc = subprocess.Popen(
            [py, "-m", "uvicorn", "dashboard.app:app", "--host", "127.0.0.1", "--port", "8050", "--log-level", "warning"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(dash_proc)
        time.sleep(2.0)

        if CHROME_EXE.exists():
            subprocess.Popen(
                [
                    str(CHROME_EXE),
                    "--app=http://127.0.0.1:8050",
                    "--start-maximized",
                ]
            )

        # Stream Edge Agent logs directly in this right-hand terminal
        edge_proc = subprocess.Popen([py, "-m", "edge.main"], env=env)
        procs.append(edge_proc)

        # 0:00 - 0:55: Normal Modbus polling, MQTT & REST delivery
        time.sleep(53)

        # 0:55 - 1:20: Modbus disconnection & recovery
        if modbus_proc and modbus_proc.poll() is None:
            modbus_proc.terminate()
            modbus_proc.wait(timeout=3)
        time.sleep(12)
        modbus_proc = subprocess.Popen(
            [py, "-m", "simulator.modbus_server"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(13)

        # 1:20 - 1:48: Backend HTTP 500 outage -> SQLite PENDING
        requests.post("http://127.0.0.1:8000/admin/fault?force_500=true", timeout=2.0)
        time.sleep(26)

        # 1:48 - 2:15: Backend restored -> FIFO backfill drains to 0
        requests.post("http://127.0.0.1:8000/admin/fault?force_500=false", timeout=2.0)
        time.sleep(25)

        # 2:15 - 2:34: Stop Edge Agent and print actual SQLite rows + pytest results
        if edge_proc.poll() is None:
            edge_proc.terminate()
            edge_proc.wait(timeout=3)

        print("\n--- SQLITE DATABASE VERIFICATION ---", flush=True)
        subprocess.run([py, "scripts/inspect_db.py"], env=env, check=False)
        print("\n--- AUTOMATED TEST SUITE (pytest -v) ---", flush=True)
        subprocess.run([py, "-m", "pytest", "-v"], env=env, check=False)
        time.sleep(6)

    finally:
        if modbus_proc is not None and modbus_proc.poll() is None:
            modbus_proc.terminate()
        for p in reversed(procs):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()


if __name__ == "__main__":
    main()
