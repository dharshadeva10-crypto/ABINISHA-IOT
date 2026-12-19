"""Modbus TCP simulator for a conveyor-line telemetry scenario."""

from __future__ import annotations

import logging
import math
import os
import struct
import time
from dataclasses import dataclass

from pymodbus.server import StartTcpServer
from pymodbus.simulator import DataType, SimData, SimDevice

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [CONVEYOR-SIM] %(levelname)s: %(message)s",
)
logger = logging.getLogger("conveyor_variant.modbus")


@dataclass(frozen=True)
class ConveyorSnapshot:
    """Current conveyor state and sensor values."""

    running: int
    carton_count: int
    motor_temperature: float


class ConveyorLineModel:
    """Simulate a packaging conveyor using the assignment's four-register map."""

    TEMP_MIN = 68.5
    TEMP_MAX = 85.2
    CARTON_INTERVAL_SEC = 5.0

    def __init__(self) -> None:
        self.running = 1
        self.carton_count = 250
        self._started_at = time.monotonic()
        self._last_carton_at = self._started_at

    def step(self, now: float | None = None) -> ConveyorSnapshot:
        """Advance the carton counter and return a simulated motor reading."""
        current = time.monotonic() if now is None else now
        elapsed = current - self._started_at
        if self.running:
            while current - self._last_carton_at >= self.CARTON_INTERVAL_SEC:
                self.carton_count = (self.carton_count + 1) % 65536
                self._last_carton_at += self.CARTON_INTERVAL_SEC
        else:
            self._last_carton_at = current

        midpoint = (self.TEMP_MIN + self.TEMP_MAX) / 2
        amplitude = (self.TEMP_MAX - self.TEMP_MIN) / 2 - 0.3
        temperature = midpoint + amplitude * math.sin(elapsed / 8.0)
        temperature = round(max(self.TEMP_MIN, min(self.TEMP_MAX, temperature)), 2)
        return ConveyorSnapshot(self.running, self.carton_count, temperature)

    @staticmethod
    def _encode_float32(value: float) -> tuple[int, int]:
        raw = struct.pack(">f", value)
        return struct.unpack(">HH", raw)

    def to_holding_registers(self, now: float | None = None) -> list[int]:
        """Encode running, carton count, and motor temperature at 40001-40004."""
        snapshot = self.step(now)
        temp_high, temp_low = self._encode_float32(snapshot.motor_temperature)
        return [snapshot.running, snapshot.carton_count, temp_high, temp_low]


def run_modbus_server(
    host: str = "127.0.0.1",
    port: int = 15021,
    slave_id: int = 1,
) -> None:
    """Serve the conveyor snapshot through Modbus TCP."""
    model = ConveyorLineModel()
    initial_registers = model.to_holding_registers()

    async def on_register_access(
        _inx: int,
        _func_code: int,
        _device_id: int,
        _address: int,
        values: list[int],
        _set_values: list[int] | list[bool] | None,
    ) -> None:
        values[0:4] = model.to_holding_registers()
        return None

    register_data = SimData(
        address=0,
        values=initial_registers + [0] * 6,
        datatype=DataType.REGISTERS,
    )
    device = SimDevice(id=slave_id, simdata=register_data, action=on_register_access)
    logger.info(
        "Serving Conveyor C-07 on %s:%s (slave=%s), registers 40001-40004",
        host,
        port,
        slave_id,
    )
    StartTcpServer(context=device, address=(host, port))


if __name__ == "__main__":
    run_modbus_server(
        host=os.getenv("MODBUS_HOST", "127.0.0.1"),
        port=int(os.getenv("MODBUS_PORT", "15021")),
        slave_id=int(os.getenv("MODBUS_SLAVE_ID", "1")),
    )
