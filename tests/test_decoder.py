"""Unit tests for Modbus register decoders and float32 endianness."""

import pytest

from edge.decoder import decode_float32, decode_machine_state, decode_uint16
from simulator.machine_model import IndustrialMachineModel


def test_decode_float32_pdf_example() -> None:
    """Verify exact PDF example: 0x4248 and 0x0000 -> 50.0."""
    assert decode_float32(0x4248, 0x0000, word_order="big", byte_order="big") == 50.0


def test_decode_float32_little_word_order() -> None:
    """Verify word-swapped float32 decoding."""
    assert decode_float32(0x0000, 0x4248, word_order="little", byte_order="big") == 50.0


def test_encode_decode_roundtrip() -> None:
    """Verify IndustrialMachineModel encoding matches Edge decoder."""
    hi, lo = IndustrialMachineModel.encode_float32_registers(74.25)
    assert decode_float32(hi, lo) == 74.25


def test_decode_machine_state_and_uint16() -> None:
    assert decode_machine_state(0) == "Idle"
    assert decode_machine_state(1) == "Running"
    assert decode_machine_state(2) == "Fault(2)"
    assert decode_uint16(65535) == 65535


def test_invalid_endianness_raises() -> None:
    with pytest.raises(ValueError):
        decode_float32(0x4248, 0x0000, word_order="invalid")
    with pytest.raises(ValueError):
        decode_float32(0x4248, 0x0000, byte_order="invalid")
