"""Focused tests for the conveyor-specific Modbus simulator."""

from __future__ import annotations

import struct

from conveyor_variant.modbus_server import ConveyorLineModel


def test_registers_encode_running_counter_and_temperature() -> None:
    model = ConveyorLineModel()
    running, carton_count, high_word, low_word = model.to_holding_registers()
    temperature = struct.unpack(">f", struct.pack(">HH", high_word, low_word))[0]

    assert running == 1
    assert carton_count == 250
    assert ConveyorLineModel.TEMP_MIN <= temperature <= ConveyorLineModel.TEMP_MAX


def test_carton_counter_advances_at_five_second_interval() -> None:
    model = ConveyorLineModel()

    snapshot = model.step(now=model._last_carton_at + model.CARTON_INTERVAL_SEC)

    assert snapshot.carton_count == 251
