"""Resilient Modbus TCP client for polling holding registers."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

logger = logging.getLogger("edge.modbus")


@dataclass
class RawRegisterReading:
    """Raw 16-bit register values read from the simulated machine."""

    machine_state_reg: int
    cycle_count_reg: int
    temp_high_reg: int
    temp_low_reg: int


class EdgeModbusClient:
    """Wraps pymodbus ModbusTcpClient with reconnect and fault handling."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 5020,
        slave_id: int = 1,
        timeout: float = 2.0,
    ) -> None:
        self.host = host
        self.port = port
        self.slave_id = slave_id
        self.timeout = timeout
        self._client: ModbusTcpClient | None = None
        self._is_down = False

    def connect(self) -> bool:
        if self._client is None:
            self._client = ModbusTcpClient(
                host=self.host,
                port=self.port,
                timeout=self.timeout,
            )
        if not self._client.connected:
            return bool(self._client.connect())
        return True

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def read_machine_registers(self) -> RawRegisterReading | None:
        """Read 4 holding registers starting at 0x0000 (40001-40004).

        Returns None on connection loss, timeout, or Modbus exception so the
        edge loop never crashes.
        """
        try:
            if not self.connect():
                if not self._is_down:
                    logger.error(
                        "[DOWNSTREAM FIELDBUS] Modbus slave unreachable at %s:%s",
                        self.host,
                        self.port,
                    )
                    self._is_down = True
                return None

            assert self._client is not None
            response = self._client.read_holding_registers(
                address=0, count=4, device_id=self.slave_id
            )
            if response.isError():
                if not self._is_down:
                    logger.warning("Modbus error response: %s", response)
                    self._is_down = True
                return None

            regs = response.registers
            if len(regs) < 4:
                logger.warning("Incomplete register response: %s", regs)
                return None

            if self._is_down:
                logger.info(
                    "[DOWNSTREAM FIELDBUS] Modbus slave reconnected at %s:%s",
                    self.host,
                    self.port,
                )
                self._is_down = False

            return RawRegisterReading(
                machine_state_reg=regs[0],
                cycle_count_reg=regs[1],
                temp_high_reg=regs[2],
                temp_low_reg=regs[3],
            )
        except (ModbusException, OSError, TimeoutError) as exc:
            if not self._is_down:
                logger.error("[DOWNSTREAM FIELDBUS] Modbus exception: %s", exc)
                self._is_down = True
            self.close()
            return None
