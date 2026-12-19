"""Simulated industrial machine state and Modbus holding register encoder."""

from __future__ import annotations

import math
import struct
import time
from dataclasses import dataclass


@dataclass
class MachineSnapshot:
    """Point-in-time state of the simulated industrial machine."""

    machine_state: int  # 0 = Idle, 1 = Running
    cycle_count: int
    temperature: float


class IndustrialMachineModel:
    """Simulates a factory machine with state, cycle counter, and tool temperature."""

    TEMP_MIN = 68.5
    TEMP_MAX = 85.2
    CYCLE_INTERVAL_SEC = 5.0

    def __init__(
        self,
        initial_state: int = 1,
        initial_cycle: int = 100,
        base_temp: float = 74.25,
    ) -> None:
        self.machine_state = initial_state
        self.cycle_count = initial_cycle
        self.base_temp = base_temp
        self._start_time = time.monotonic()
        self._last_cycle_tick = self._start_time

    def step(self, now: float | None = None) -> MachineSnapshot:
        """Advance machine simulation by evaluating elapsed time."""
        current = time.monotonic() if now is None else now
        elapsed = current - self._start_time

        # Increment cycle counter every 5 seconds when Running
        if self.machine_state == 1:
            while current - self._last_cycle_tick >= self.CYCLE_INTERVAL_SEC:
                self.cycle_count = (self.cycle_count + 1) % 65536
                self._last_cycle_tick += self.CYCLE_INTERVAL_SEC
        else:
            self._last_cycle_tick = current

        # Smooth realistic oscillation between 68.5 C and 85.2 C
        midpoint = (self.TEMP_MIN + self.TEMP_MAX) / 2.0
        amplitude = (self.TEMP_MAX - self.TEMP_MIN) / 2.0 - 0.3
        raw_temp = midpoint + amplitude * math.sin(elapsed / 8.0)
        temperature = round(max(self.TEMP_MIN, min(self.TEMP_MAX, raw_temp)), 2)

        return MachineSnapshot(
            machine_state=self.machine_state,
            cycle_count=self.cycle_count,
            temperature=temperature,
        )

    @staticmethod
    def encode_float32_registers(
        value: float, word_order: str = "big", byte_order: str = "big"
    ) -> tuple[int, int]:
        """Pack an IEEE 754 float32 into two 16-bit Modbus registers."""
        fmt = ">f" if byte_order == "big" else "<f"
        raw_bytes = struct.pack(fmt, float(value))
        reg_fmt = ">HH" if byte_order == "big" else "<HH"
        high_word, low_word = struct.unpack(reg_fmt, raw_bytes)
        if word_order == "little":
            return low_word, high_word
        return high_word, low_word

    def to_holding_registers(self, now: float | None = None) -> list[int]:
        """Return holding registers [40001, 40002, 40003, 40004] (0-based 0..3)."""
        snap = self.step(now=now)
        temp_hi, temp_lo = self.encode_float32_registers(snap.temperature)
        return [snap.machine_state, snap.cycle_count, temp_hi, temp_lo]
