"""Full-featured Conveyor C-07 dashboard and service controls."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
from collections import deque
from contextlib import closing
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
import requests
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
EDGE_DB = Path(os.getenv("SQLITE_DB_PATH", "conveyor_variant/video_data/edge_buffer.db"))
BACKEND_DB = Path(
    os.getenv("BACKEND_DB_PATH", "conveyor_variant/video_data/backend_telemetry.db")
)
BACKEND_BASE_URL = os.getenv("BACKEND_BASE_URL", "http://127.0.0.1:18001")
MODBUS_HOST = os.getenv("MODBUS_HOST", "127.0.0.1")
MODBUS_PORT = int(os.getenv("MODBUS_PORT", "15021"))
MQTT_BROKER = os.getenv("MQTT_BROKER", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "factory/conveyor/C-07/telemetry")

app = FastAPI(title="Conveyor C-07 Operations Dashboard", version="1.0.0")
_mqtt_messages: deque[dict[str, Any]] = deque(maxlen=25)
_mqtt_lock = threading.Lock()
_mqtt_connected = False
_mqtt_client: mqtt.Client | None = None
_modbus_proc: subprocess.Popen[bytes] | None = None


def _is_port_open(host: str, port: int) -> bool:
    """Check whether the requested local TCP service is listening."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        connection.settimeout(0.3)
        return connection.connect_ex((host, port)) == 0


def _start_modbus_sim() -> None:
    """Start this variant's simulator unless it is already reachable."""
    global _modbus_proc
    if _modbus_proc is not None and _modbus_proc.poll() is None:
        return
    if _is_port_open(MODBUS_HOST, MODBUS_PORT):
        return
    env = os.environ.copy()
    _modbus_proc = subprocess.Popen(
        [sys.executable, "-m", "conveyor_variant.modbus_server"],
        cwd=ROOT_DIR,
        env=env,
    )


def _stop_modbus_sim() -> None:
    """Stop only a simulator process started and owned by this dashboard."""
    global _modbus_proc
    if _modbus_proc is None or _modbus_proc.poll() is not None:
        _modbus_proc = None
        return
    _modbus_proc.terminate()
    try:
        _modbus_proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        _modbus_proc.kill()
        _modbus_proc.wait(timeout=3)
    _modbus_proc = None


def _start_mqtt_listener() -> None:
    """Subscribe to the Conveyor C-07 telemetry topic."""
    global _mqtt_client, _mqtt_connected
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="conveyor-c07-dashboard",
    )

    def on_connect(cli, _userdata, _flags, reason_code, _properties=None) -> None:
        global _mqtt_connected
        _mqtt_connected = reason_code == 0
        if _mqtt_connected:
            cli.subscribe(f"{MQTT_TOPIC.rsplit('/', 1)[0]}/#", qos=1)

    def on_disconnect(_cli, _userdata, _flags, _reason_code, _properties=None) -> None:
        global _mqtt_connected
        _mqtt_connected = False

    def on_message(_cli, _userdata, message) -> None:
        raw = message.payload.decode("utf-8", errors="replace")
        try:
            payload: Any = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw
        with _mqtt_lock:
            _mqtt_messages.appendleft(
                {
                    "topic": message.topic,
                    "qos": message.qos,
                    "retain": bool(message.retain),
                    "payload": payload,
                }
            )

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    _mqtt_client = client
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
    global _mqtt_client, _mqtt_connected
    _stop_modbus_sim()
    if _mqtt_client is not None:
        _mqtt_client.loop_stop()
        _mqtt_client.disconnect()
        _mqtt_client = None
    _mqtt_connected = False


@app.get("/")
def index() -> FileResponse:
    """Serve the Conveyor C-07 operations dashboard."""
    return FileResponse(STATIC_DIR / "index.html")


def _read_edge_db() -> dict[str, Any]:
    if not EDGE_DB.exists():
        return {
            "runtime": None,
            "pending_count": 0,
            "delivered_count": 0,
            "rows": [],
            "events": [],
            "temp_history": [],
        }

    with closing(sqlite3.connect(str(EDGE_DB), timeout=1.0)) as connection:
        connection.row_factory = sqlite3.Row
        runtime_row = connection.execute(
            "SELECT * FROM edge_runtime_status WHERE id = 1"
        ).fetchone()
        pending_count = connection.execute(
            "SELECT COUNT(*) AS count FROM edge_buffer WHERE status = 'PENDING'"
        ).fetchone()["count"]
        delivered_count = connection.execute(
            "SELECT COUNT(*) AS count FROM edge_buffer WHERE status = 'DELIVERED'"
        ).fetchone()["count"]
        oldest_pending = connection.execute(
            """
            SELECT event_id, capture_ts_iso
            FROM edge_buffer
            WHERE status = 'PENDING'
            ORDER BY capture_ts ASC, id ASC
            LIMIT 1
            """
        ).fetchone()
        latest_delivery = connection.execute(
            """
            SELECT MAX(delivered_at) AS timestamp
            FROM edge_buffer
            WHERE status = 'DELIVERED'
            """
        ).fetchone()
        buffer_rows = connection.execute(
            """
            SELECT id, event_id, device_id, capture_ts_iso, payload_json,
                   status, retry_count, last_error, delivered_at
            FROM edge_buffer
            ORDER BY id DESC
            LIMIT 15
            """
        ).fetchall()
        event_rows = connection.execute(
            """
            SELECT id, ts_iso, category, level, message
            FROM edge_events
            ORDER BY id DESC
            LIMIT 15
            """
        ).fetchall()
        history_rows = connection.execute(
            """
            SELECT capture_ts_iso, payload_json
            FROM edge_buffer
            ORDER BY id DESC
            LIMIT 30
            """
        ).fetchall()

    rows = []
    for row in buffer_rows:
        item = dict(row)
        item["payload"] = json.loads(item.pop("payload_json"))
        rows.append(item)
    temp_history = []
    for row in reversed(history_rows):
        payload = json.loads(row["payload_json"])
        temp_history.append(
            {
                "ts": row["capture_ts_iso"][11:19],
                "temp": payload.get("temperature", 0.0),
                "cycle": payload.get("cycle_count", 0),
            }
        )

    return {
        "runtime": dict(runtime_row) if runtime_row else None,
        "pending_count": int(pending_count),
        "delivered_count": int(delivered_count),
        "oldest_pending": dict(oldest_pending) if oldest_pending else None,
        "latest_delivery_ts": latest_delivery["timestamp"] if latest_delivery else None,
        "events": [dict(row) for row in event_rows],
        "rows": rows,
        "temp_history": temp_history,
    }


def _check_backend_health() -> dict[str, Any]:
    try:
        response = requests.get(f"{BACKEND_BASE_URL}/health", timeout=0.6)
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as exc:
        return {
            "reachable": False,
            "force_500": False,
            "received_count": 0,
            "error": str(exc),
        }
    except ValueError as exc:
        return {
            "reachable": False,
            "force_500": False,
            "received_count": 0,
            "error": f"Invalid backend health response: {exc}",
        }
    return {
        "reachable": True,
        "force_500": bool(data.get("force_500", False)),
        "received_count": int(data.get("received_count", 0)),
        "error": None,
    }


def _read_backend_records() -> list[dict[str, Any]]:
    if not BACKEND_DB.exists():
        return []
    with closing(sqlite3.connect(str(BACKEND_DB), timeout=1.0)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT id, event_id, timestamp_iso, cycle_count, temperature, ingested_at
            FROM telemetry_log
            ORDER BY id DESC
            LIMIT 10
            """
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/dashboard-state")
def get_dashboard_state() -> JSONResponse:
    """Return full dashboard state from isolated edge and backend stores."""
    try:
        edge_data = _read_edge_db()
        backend_records = _read_backend_records()
    except (sqlite3.Error, ValueError, KeyError) as exc:
        return JSONResponse(
            {"error": f"Could not read dashboard data: {exc}"},
            status_code=500,
        )
    with _mqtt_lock:
        mqtt_messages = list(_mqtt_messages)
    return JSONResponse(
        {
            "edge": edge_data,
            "backend": _check_backend_health(),
            "backend_records": backend_records,
            "mqtt_listener_connected": _mqtt_connected,
            "mqtt_messages": mqtt_messages,
        }
    )


@app.post("/api/proxy-fault")
def proxy_fault(force_500: bool = False) -> JSONResponse:
    """Forward the dashboard's outage toggle to the isolated REST backend."""
    try:
        response = requests.post(
            f"{BACKEND_BASE_URL}/admin/fault",
            params={"force_500": str(force_500).lower()},
            timeout=1.5,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        return JSONResponse(
            {"error": f"Could not change backend fault mode: {exc}"},
            status_code=503,
        )
    return JSONResponse(response.json(), status_code=response.status_code)


@app.post("/api/modbus-control")
def modbus_control(online: bool = True) -> JSONResponse:
    """Start or stop this variant's Modbus TCP simulator."""
    if online:
        _start_modbus_sim()
        return JSONResponse({"modbus_simulator": "started"})
    _stop_modbus_sim()
    return JSONResponse({"modbus_simulator": "stopped"})
