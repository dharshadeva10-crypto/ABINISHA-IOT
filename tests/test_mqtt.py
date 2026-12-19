"""Live MQTT integration tests using local Mosquitto broker."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest

from edge.mqtt_client import EdgeMqttPublisher
from edge.telemetry import build_telemetry_payload

MOSQUITTO_EXE = Path(r"C:\Program Files\mosquitto\mosquitto.exe")


@pytest.mark.skipif(not MOSQUITTO_EXE.exists(), reason="Mosquitto executable not installed")
def test_mqtt_publish_subscribe_and_broker_recovery() -> None:
    port = 18830
    broker_proc = subprocess.Popen(
        [str(MOSQUITTO_EXE), "-p", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.8)

    received: list[dict] = []
    sub = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)

    def on_message(_cli, _userdata, msg) -> None:
        received.append(json.loads(msg.payload.decode("utf-8")))

    sub.on_message = on_message
    pub = EdgeMqttPublisher(
        broker="127.0.0.1",
        port=port,
        topic="factory/machine_001/telemetry",
        device_id="machine_001",
        qos=1,
    )

    try:
        sub.connect("127.0.0.1", port, keepalive=30)
        sub.subscribe("factory/machine_001/telemetry", qos=1)
        sub.loop_start()

        pub.start()
        deadline = time.monotonic() + 4.0
        while not pub.is_connected() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert pub.is_connected() is True

        p1 = build_telemetry_payload("machine_001", "Running", 10, 74.5, 1)
        assert pub.publish(p1) is True
        time.sleep(0.3)
        assert len(received) == 1
        assert received[0]["event_id"] == p1["event_id"]

        # Simulate MQTT broker outage
        broker_proc.terminate()
        broker_proc.wait(timeout=3)
        time.sleep(0.5)
        assert pub.is_connected() is False
        assert pub.publish(p1) is False

        # Restart MQTT broker and verify automatic reconnection
        broker_proc = subprocess.Popen(
            [str(MOSQUITTO_EXE), "-p", str(port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 8.0
        while not pub.is_connected() and time.monotonic() < deadline:
            time.sleep(0.2)
        assert pub.is_connected() is True
    finally:
        pub.stop()
        sub.loop_stop()
        sub.disconnect()
        if broker_proc.poll() is None:
            broker_proc.terminate()
            broker_proc.wait(timeout=3)
