"""Real-time Industrial IIoT Dashboard reading live SQLite, MQTT, and REST state."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
import requests
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
EDGE_DB = Path(os.getenv("SQLITE_DB_PATH", "database/edge_buffer.db"))
BACKEND_DB = Path(os.getenv("BACKEND_DB_PATH", "database/backend_telemetry.db"))
BACKEND_BASE_URL = os.getenv("BACKEND_BASE_URL", "http://127.0.0.1:8000")
MQTT_BROKER = os.getenv("MQTT_BROKER", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))

app = FastAPI(title="OneBook Labs IIoT Live Dashboard", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

_mqtt_messages: deque[dict[str, Any]] = deque(maxlen=25)
_mqtt_lock = threading.Lock()
_mqtt_connected = False
_modbus_proc: subprocess.Popen | None = None


def _is_port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def _start_modbus_sim() -> None:
    global _modbus_proc
    if _modbus_proc is not None and _modbus_proc.poll() is None:
        return
    if _is_port_open("127.0.0.1", 5020):
        return
    _modbus_proc = subprocess.Popen(
        [sys.executable, "-m", "simulator.modbus_server"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _stop_modbus_sim() -> None:
    global _modbus_proc
    if _modbus_proc is not None and _modbus_proc.poll() is None:
        _modbus_proc.terminate()
        try:
            _modbus_proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            _modbus_proc.kill()
        _modbus_proc = None
        return

    # Fallback: stop any standalone simulator.modbus_server process on Windows
    try:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*simulator.modbus_server*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except Exception:
        pass


def _start_mqtt_listener() -> None:
    global _mqtt_connected
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(cli, _ud, _flags, rc, _props=None) -> None:
        global _mqtt_connected
        _mqtt_connected = rc == 0
        if _mqtt_connected:
            cli.subscribe("factory/#", qos=1)

    def on_disconnect(_cli, _ud, _flags, _rc, _props=None) -> None:
        global _mqtt_connected
        _mqtt_connected = False

    def on_message(_cli, _ud, msg) -> None:
        raw = msg.payload.decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = raw
        with _mqtt_lock:
            _mqtt_messages.appendleft(
                {
                    "topic": msg.topic,
                    "qos": msg.qos,
                    "retain": bool(msg.retain),
                    "payload": parsed,
                }
            )

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    try:
        client.connect_async(MQTT_BROKER, MQTT_PORT, keepalive=30)
        client.loop_start()
    except OSError:
        _mqtt_connected = False


@app.on_event("startup")
def on_startup() -> None:
    _start_mqtt_listener()
    _start_modbus_sim()


@app.on_event("shutdown")
def on_shutdown() -> None:
    _stop_modbus_sim()


@app.get("/")
def index() -> FileResponse:
    return FileResponse(BASE_DIR / "static" / "index.html")


def _read_edge_db() -> dict[str, Any]:
    if not EDGE_DB.exists():
        return {
            "runtime": None,
            "pending_count": 0,
            "delivered_count": 0,
            "rows": [],
            "temp_history": [],
        }

    conn = sqlite3.connect(str(EDGE_DB))
    conn.row_factory = sqlite3.Row
    try:
        runtime_row = conn.execute(
            "SELECT * FROM edge_runtime_status WHERE id = 1"
        ).fetchone()
        pending_cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM edge_buffer WHERE status = 'PENDING'"
        ).fetchone()["c"]
        delivered_cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM edge_buffer WHERE status = 'DELIVERED'"
        ).fetchone()["c"]
        oldest_pending_row = conn.execute(
            """
            SELECT event_id, capture_ts_iso
            FROM edge_buffer
            WHERE status = 'PENDING'
            ORDER BY capture_ts ASC, id ASC
            LIMIT 1
            """
        ).fetchone()
        latest_delivery_row = conn.execute(
            """
            SELECT MAX(delivered_at) AS ts
            FROM edge_buffer
            WHERE status = 'DELIVERED'
            """
        ).fetchone()
        events_rows = conn.execute(
            """
            SELECT id, ts_iso, category, level, message
            FROM edge_events
            ORDER BY id DESC
            LIMIT 15
            """
        ).fetchall()
        rows = conn.execute(
            """
            SELECT id, event_id, device_id, capture_ts, capture_ts_iso,
                   payload_json, status, retry_count, last_error, delivered_at
            FROM edge_buffer
            ORDER BY id DESC
            LIMIT 15
            """
        ).fetchall()

        parsed_rows = []
        for r in rows:
            item = dict(r)
            item["payload"] = json.loads(item.pop("payload_json"))
            parsed_rows.append(item)

        history_rows = conn.execute(
            """
            SELECT capture_ts_iso, payload_json
            FROM edge_buffer
            ORDER BY id DESC
            LIMIT 30
            """
        ).fetchall()
        temp_history = []
        for hr in reversed(history_rows):
            p = json.loads(hr["payload_json"])
            temp_history.append(
                {
                    "ts": hr["capture_ts_iso"][11:19],
                    "temp": p.get("temperature", 0.0),
                    "cycle": p.get("cycle_count", 0),
                }
            )

        return {
            "runtime": dict(runtime_row) if runtime_row else None,
            "pending_count": int(pending_cnt),
            "delivered_count": int(delivered_cnt),
            "oldest_pending": dict(oldest_pending_row) if oldest_pending_row else None,
            "latest_delivery_ts": latest_delivery_row["ts"] if latest_delivery_row else None,
            "events": [dict(e) for e in events_rows],
            "rows": parsed_rows,
            "temp_history": temp_history,
        }
    except sqlite3.Error as exc:
        return {
            "runtime": None,
            "pending_count": 0,
            "delivered_count": 0,
            "rows": [],
            "temp_history": [],
            "db_error": str(exc),
        }
    finally:
        conn.close()


def _check_backend_health() -> dict[str, Any]:
    try:
        resp = requests.get(f"{BACKEND_BASE_URL}/health", timeout=0.6)
        if resp.status_code == 200:
            data = resp.json()
            return {
                "reachable": True,
                "force_500": bool(data.get("force_500", False)),
                "received_count": int(data.get("received_count", 0)),
            }
        return {"reachable": False, "force_500": False, "received_count": 0}
    except requests.RequestException:
        return {"reachable": False, "force_500": False, "received_count": 0}


def _read_backend_records() -> list[dict[str, Any]]:
    if not BACKEND_DB.exists():
        return []
    conn = sqlite3.connect(str(BACKEND_DB))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT id, event_id, timestamp_iso, cycle_count, temperature, ingested_at
            FROM telemetry_log
            ORDER BY id DESC
            LIMIT 10
            """
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


@app.get("/api/dashboard-state")
def get_dashboard_state() -> JSONResponse:
    edge_data = _read_edge_db()
    backend_health = _check_backend_health()
    backend_records = _read_backend_records()
    with _mqtt_lock:
        mqtt_msgs = list(_mqtt_messages)

    return JSONResponse(
        {
            "edge": edge_data,
            "backend": backend_health,
            "backend_records": backend_records,
            "mqtt_listener_connected": _mqtt_connected,
            "mqtt_messages": mqtt_msgs,
        }
    )


@app.post("/api/proxy-fault")
def proxy_fault(force_500: bool = False) -> JSONResponse:
    try:
        resp = requests.post(
            f"{BACKEND_BASE_URL}/admin/fault",
            params={"force_500": str(force_500).lower()},
            timeout=1.5,
        )
        return JSONResponse(resp.json(), status_code=resp.status_code)
    except requests.RequestException as exc:
        return JSONResponse({"error": str(exc)}, status_code=503)


@app.post("/api/modbus-control")
def modbus_control(online: bool = True) -> JSONResponse:
    """Start or stop the Modbus TCP simulator directly from the web UI."""
    if online:
        _start_modbus_sim()
        return JSONResponse({"modbus_simulator": "started"})
    _stop_modbus_sim()
    return JSONResponse({"modbus_simulator": "stopped"})
