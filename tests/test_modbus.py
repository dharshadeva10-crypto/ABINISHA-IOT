"""Integration tests for Modbus TCP server simulation and EdgeModbusClient."""

import threading
import time

from pymodbus.datastore import (
    ModbusDeviceContext,
    ModbusSequentialDataBlock,
    ModbusServerContext,
)
from pymodbus.server import StartTcpServer

from edge.decoder import decode_float32, decode_machine_state, decode_uint16
from edge.modbus_client import EdgeModbusClient
from simulator.machine_model import IndustrialMachineModel


def test_modbus_read_and_graceful_disconnect() -> None:
    model = IndustrialMachineModel(initial_state=1, initial_cycle=42, base_temp=74.25)
    regs = model.to_holding_registers()
    hr_block = ModbusSequentialDataBlock(1, regs + [0] * 6)
    device_ctx = ModbusDeviceContext(hr=hr_block)
    server_ctx = ModbusServerContext(devices={1: device_ctx}, single=False)

    port = 15020
    server_thread = threading.Thread(
        target=StartTcpServer,
        kwargs={"context": server_ctx, "address": ("127.0.0.1", port)},
        daemon=True,
    )
    server_thread.start()
    time.sleep(0.5)

    client = EdgeModbusClient(host="127.0.0.1", port=port, slave_id=1, timeout=1.5)
    try:
        reading = client.read_machine_registers()
        assert reading is not None
        assert decode_machine_state(reading.machine_state_reg) == "Running"
        assert decode_uint16(reading.cycle_count_reg) == 42
        temp = decode_float32(reading.temp_high_reg, reading.temp_low_reg)
        assert 68.5 <= temp <= 85.2
    finally:
        client.close()

    # Verify graceful handling when Modbus server port is unreachable
    down_client = EdgeModbusClient(host="127.0.0.1", port=15999, slave_id=1, timeout=0.3)
    assert down_client.read_machine_registers() is None
    down_client.close()

    # Verify graceful handling on Modbus read timeout (non-responding socket)
    import socket

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    silent_port = sock.getsockname()[1]
    timeout_client = EdgeModbusClient(
        host="127.0.0.1", port=silent_port, slave_id=1, timeout=0.2
    )
    try:
        assert timeout_client.read_machine_registers() is None
    finally:
        timeout_client.close()
        sock.close()
