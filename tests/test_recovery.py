"""End-to-end test: Modbus -> EdgeAgent -> SQLite Outage -> FIFO Recovery -> FastAPI."""

import threading
import time
from pathlib import Path

import requests
import uvicorn
from pymodbus.datastore import (
    ModbusDeviceContext,
    ModbusSequentialDataBlock,
    ModbusServerContext,
)
from pymodbus.server import StartTcpServer

from backend.app import app
from edge.main import EdgeAgent
from simulator.machine_model import IndustrialMachineModel


def test_end_to_end_outage_and_fifo_recovery(tmp_path: Path, monkeypatch) -> None:
    modbus_port = 15021
    api_port = 18001

    # 1. Start Modbus TCP server
    model = IndustrialMachineModel(initial_state=1, initial_cycle=200, base_temp=75.0)
    hr_block = ModbusSequentialDataBlock(1, model.to_holding_registers() + [0] * 6)
    device_ctx = ModbusDeviceContext(hr=hr_block)
    server_ctx = ModbusServerContext(devices={1: device_ctx}, single=False)
    threading.Thread(
        target=StartTcpServer,
        kwargs={"context": server_ctx, "address": ("127.0.0.1", modbus_port)},
        daemon=True,
    ).start()

    # 2. Start FastAPI backend with isolated SQLite DB
    monkeypatch.setenv("BACKEND_DB_PATH", str(tmp_path / "e2e_backend.db"))
    config = uvicorn.Config(app, host="127.0.0.1", port=api_port, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    time.sleep(0.7)

    base_url = f"http://127.0.0.1:{api_port}"
    requests.post(f"{base_url}/admin/reset", timeout=2.0)

    # 3. Configure EdgeAgent (REST enabled, MQTT disabled for deterministic test)
    monkeypatch.setenv("MODBUS_PORT", str(modbus_port))
    monkeypatch.setenv("REST_URL", f"{base_url}/api/machine-telemetry")
    monkeypatch.setenv("MQTT_ENABLED", "false")
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "e2e_buffer.db"))

    agent = EdgeAgent()
    try:
        # Normal delivery (2 cycles)
        assert agent.run_once() is True
        time.sleep(0.1)
        assert agent.run_once() is True
        assert agent.buffer.count_pending() == 0
        assert requests.get(f"{base_url}/api/machine-telemetry", timeout=2.0).json()["count"] == 2

        # Inject backend HTTP 500 outage
        requests.post(f"{base_url}/admin/fault?force_500=true", timeout=2.0)
        for _ in range(3):
            agent._next_drain_time = 0.0
            assert agent.run_once() is True
            time.sleep(0.05)

        assert agent.buffer.count_pending() == 3
        assert requests.get(f"{base_url}/api/machine-telemetry", timeout=2.0).json()["count"] == 2

        # Restore backend and verify chronological FIFO backfill
        requests.post(f"{base_url}/admin/fault?force_500=false", timeout=2.0)
        agent._next_drain_time = 0.0
        assert agent.run_once() is True

        assert agent.buffer.count_pending() == 0
        data = requests.get(f"{base_url}/api/machine-telemetry", timeout=2.0).json()
        assert data["count"] == 6

        event_ids = [r["event_id"] for r in data["records"]]
        timestamps = [r["timestamp"] for r in data["records"]]
        assert len(set(event_ids)) == 6
        assert timestamps == sorted(timestamps)
    finally:
        agent.shutdown()
        server.should_exit = True
