"""Launch the isolated Conveyor C-07 edition of the IIoT demo."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
VARIANT_DIR = Path(__file__).resolve().parent
RUN_DATA_DIR = VARIANT_DIR / "video_data"
BACKEND_PORT = 18001
MODBUS_PORT = 15021
DASHBOARD_PORT = 18051
SERVICE_PORTS = (BACKEND_PORT, MODBUS_PORT, DASHBOARD_PORT)


def _port_is_available(port: int) -> bool:
    """Return whether a local TCP port can be bound."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _is_port_listening(port: int) -> bool:
    """Return whether a service is accepting local TCP connections."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.3)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _build_environment() -> dict[str, str]:
    """Configure distinct identity, ports, topic, and persistent databases."""
    env = os.environ.copy()
    env.update(
        {
            "PYTHONUNBUFFERED": "1",
            "DEVICE_ID": "conveyor_C07",
            "MQTT_TOPIC": "factory/conveyor/C-07/telemetry",
            "MQTT_ENABLED": "true",
            "MQTT_BROKER": "127.0.0.1",
            "MQTT_PORT": "1883",
            "MODBUS_HOST": "127.0.0.1",
            "MODBUS_PORT": str(MODBUS_PORT),
            "MODBUS_SLAVE_ID": "1",
            "SQLITE_DB_PATH": str(RUN_DATA_DIR / "edge_buffer.db"),
            "BACKEND_DB_PATH": str(RUN_DATA_DIR / "backend_telemetry.db"),
            "BACKEND_BASE_URL": f"http://127.0.0.1:{BACKEND_PORT}",
            "REST_URL": f"http://127.0.0.1:{BACKEND_PORT}/api/machine-telemetry",
            "REST_AUTH_TOKEN": "onebook-edge-secret-token",
        }
    )
    return env


def _wait_for_port(
    port: int,
    process: subprocess.Popen[bytes],
    timeout: float = 15.0,
) -> None:
    """Wait for a service to accept local connections or report its failure."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Service exited before port {port} became ready.")
        if _is_port_listening(port):
            return
        time.sleep(0.2)
    raise TimeoutError(f"Service did not start listening on port {port}.")


def _is_variant_running() -> bool:
    """Recognize this demo's existing local services before spawning duplicates."""
    try:
        backend_response = requests.get(
            f"http://127.0.0.1:{BACKEND_PORT}/health",
            timeout=1.0,
        )
        dashboard_response = requests.get(
            f"http://127.0.0.1:{DASHBOARD_PORT}/api/dashboard-state",
            timeout=1.0,
        )
        if not backend_response.ok or not dashboard_response.ok:
            return False
        dashboard_state = dashboard_response.json()
    except (requests.RequestException, ValueError):
        return False
    runtime = dashboard_state.get("edge", {}).get("runtime")
    return bool(runtime and runtime.get("device_id") == "conveyor_C07")


def main() -> None:
    """Start the independent backend, Modbus simulator, dashboard, and edge agent."""
    if _is_variant_running():
        print(f"Conveyor dashboard is already running at http://127.0.0.1:{DASHBOARD_PORT}", flush=True)
        return

    busy_ports = [port for port in SERVICE_PORTS if not _port_is_available(port)]
    if busy_ports:
        raise RuntimeError(
            "Conveyor variant needs free local ports "
            f"{', '.join(str(port) for port in SERVICE_PORTS)}; busy: "
            f"{', '.join(str(port) for port in busy_ports)}"
        )

    RUN_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (VARIANT_DIR / "logs").mkdir(parents=True, exist_ok=True)
    env = _build_environment()
    python = sys.executable
    processes: list[subprocess.Popen[bytes]] = []
    try:
        backend = subprocess.Popen(
            [
                python, "-m", "uvicorn", "backend.app:app",
                "--host", "127.0.0.1", "--port", str(BACKEND_PORT),
                "--log-level", "warning",
            ],
            cwd=ROOT_DIR,
            env=env,
        )
        processes.append(backend)
        _wait_for_port(BACKEND_PORT, backend)

        dashboard = subprocess.Popen(
            [
                python, "-m", "uvicorn", "conveyor_variant.dashboard:app",
                "--host", "127.0.0.1", "--port", str(DASHBOARD_PORT),
                "--log-level", "warning",
            ],
            cwd=ROOT_DIR,
            env=env,
        )
        processes.append(dashboard)
        _wait_for_port(DASHBOARD_PORT, dashboard)
        _wait_for_port(MODBUS_PORT, dashboard)

        edge = subprocess.Popen(
            [python, "-m", "edge.main"],
            cwd=ROOT_DIR,
            env=env,
        )
        processes.append(edge)

        print("Conveyor C-07 variant is running:", flush=True)
        print(f"  Dashboard : http://127.0.0.1:{DASHBOARD_PORT}", flush=True)
        print(f"  REST docs : http://127.0.0.1:{BACKEND_PORT}/docs", flush=True)
        print(f"  Modbus TCP: 127.0.0.1:{MODBUS_PORT}", flush=True)
        print("  MQTT topic: factory/conveyor/C-07/telemetry (broker 127.0.0.1:1883)", flush=True)
        print("Press Ctrl+C here to stop only this variant.", flush=True)

        while True:
            stopped = [process for process in processes if process.poll() is not None]
            if stopped:
                raise RuntimeError("A conveyor variant service stopped unexpectedly.")
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\nStopping Conveyor C-07 variant...", flush=True)
    finally:
        if len(processes) >= 2 and processes[1].poll() is None:
            try:
                response = requests.post(
                    f"http://127.0.0.1:{DASHBOARD_PORT}/api/modbus-control",
                    params={"online": "false"},
                    timeout=2.0,
                )
                response.raise_for_status()
            except requests.RequestException as exc:
                print(f"Could not stop the conveyor simulator cleanly: {exc}", flush=True)
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)


if __name__ == "__main__":
    main()
