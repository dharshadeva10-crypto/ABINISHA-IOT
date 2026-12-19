"""Standalone MQTT subscriber to inspect live telemetry and LWT status messages."""

from __future__ import annotations

import os
import signal
import sys

import paho.mqtt.client as mqtt


def main() -> None:
    broker = os.getenv("MQTT_BROKER", "127.0.0.1")
    port = int(os.getenv("MQTT_PORT", "1883"))
    topic = os.getenv("MQTT_SUB_TOPIC", "factory/#")

    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(cli, userdata, flags, reason_code, properties=None) -> None:
        print(f"[MQTT-SUB] Connected to {broker}:{port} (rc={reason_code})", flush=True)
        cli.subscribe(topic, qos=1)
        print(f"[MQTT-SUB] Subscribed to {topic}", flush=True)

    def on_message(_cli, _userdata, msg) -> None:
        print(
            f"[MQTT-SUB] {msg.topic} (qos={msg.qos}): {msg.payload.decode('utf-8', errors='replace')}",
            flush=True,
        )

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(broker, port, keepalive=30)

    def _stop(_sig, _frame) -> None:
        client.disconnect()
        sys.exit(0)

    signal.signal(signal.SIGINT, _stop)
    client.loop_forever()


if __name__ == "__main__":
    main()
