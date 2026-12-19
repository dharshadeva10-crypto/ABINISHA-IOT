"""Modbus TCP server exposing the simulated industrial machine holding registers."""

from __future__ import annotations

import logging
import os

from pymodbus.server import StartTcpServer
from pymodbus.simulator import DataType, SimData, SimDevice

from simulator.machine_model import IndustrialMachineModel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [MODBUS-SIM] %(levelname)s: %(message)s",
)
logger = logging.getLogger("modbus_sim")


def run_modbus_server(
    host: str = "127.0.0.1",
    port: int = 5020,
    slave_id: int = 1,
) -> None:
    """Start the Modbus TCP simulator with live-updating holding registers."""
    model = IndustrialMachineModel(initial_state=1, initial_cycle=100, base_temp=74.25)
    initial_regs = model.to_holding_registers()

    async def _on_register_access(
        _inx: int,
        _func_code: int,
        _device_id: int,
        _address: int,
        values: list[int],
        _set_values: list[int] | list[bool] | None,
    ) -> None:
        regs = model.to_holding_registers()
        values[0:4] = regs
        return None

    # 0-based protocol address 0..3 -> 40001..40004 (plus spare padding up to 10)
    hr_data = SimData(
        address=0,
        values=initial_regs + [0] * 6,
        datatype=DataType.REGISTERS,
    )
    device = SimDevice(id=slave_id, simdata=hr_data, action=_on_register_access)

    logger.info(
        "Starting Modbus TCP Slave on %s:%s (Slave ID=%s) | HR 40001-40004 active",
        host,
        port,
        slave_id,
    )
    StartTcpServer(context=device, address=(host, port))


if __name__ == "__main__":
    run_modbus_server(
        host=os.getenv("MODBUS_HOST", "127.0.0.1"),
        port=int(os.getenv("MODBUS_PORT", "5020")),
        slave_id=int(os.getenv("MODBUS_SLAVE_ID", "1")),
    )
