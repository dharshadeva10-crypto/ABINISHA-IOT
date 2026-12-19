"""Modbus register decoders including configurable IEEE 754 float32."""

from __future__ import annotations

import struct


def decode_machine_state(register_value: int) -> str:
    """Map raw 16-bit machine state register to human-readable status."""
    mapping = {
        0: "Idle",
        1: "Running",
    }
    return mapping.get(int(register_value), f"Fault({register_value})")


def decode_uint16(register_value: int) -> int:
    """Decode a 16-bit unsigned integer register."""
    return int(register_value) & 0xFFFF


def decode_float32(
    reg_a: int,
    reg_b: int,
    word_order: str = "big",
    byte_order: str = "big",
) -> float:
    """Decode two 16-bit Modbus registers into an IEEE 754 32-bit float.

    Example (Big-Endian word & byte order):
        reg_a = 0x4248, reg_b = 0x0000 -> 0x42480000 -> 50.0
    """
    if word_order not in ("big", "little"):
        raise ValueError(f"Unsupported word_order: {word_order}")
    if byte_order not in ("big", "little"):
        raise ValueError(f"Unsupported byte_order: {byte_order}")

    first, second = (reg_a & 0xFFFF, reg_b & 0xFFFF)
    if word_order == "little":
        first, second = second, first

    pack_fmt = ">HH" if byte_order == "big" else "<HH"
    unpack_fmt = ">f" if byte_order == "big" else "<f"
    raw_bytes = struct.pack(pack_fmt, first, second)
    value = struct.unpack(unpack_fmt, raw_bytes)[0]
    return round(float(value), 2)
