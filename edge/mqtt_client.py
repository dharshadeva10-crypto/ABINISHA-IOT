"""MQTT publisher with Last Will and Testament (LWT), QoS 1, and auto-reconnect."""

from __future__ import annotations

import json
import logging
import threading
from typing import Any

import paho.mqtt.client as mqtt

logger = logging.getLogger("edge.mqtt")


class EdgeMqttPublisher:
    """Publishes telemetry JSON payloads to an MQTT broker."""

    def __init__(
        self,
        broker: str = "127.0.0.1",
        port: int = 1883,
        topic: str = "factory/line1/EDGE-SIM-01/telemetry",
        device_id: str = "EDGE-SIM-01",
        qos: int = 1,
    ) -> None:
        self.broker = broker
        self.port = port
        self.topic = topic
        self.status_topic = f"factory/line1/{device_id}/status"
        self.qos = qos
        self._connected = threading.Event()
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"{device_id}-edge-pub",
        )
        self._client.will_set(
            self.status_topic,
            payload=json.dumps({"device_id": device_id, "online": False}),
            qos=1,
            retain=True,
        )
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._started = False

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        if reason_code == 0:
            self._connected.set()
            logger.info("MQTT connected to %s:%s", self.broker, self.port)
            client.publish(
                self.status_topic,
                payload=json.dumps({"online": True}),
                qos=1,
                retain=True,
            )
        else:
            self._connected.clear()
            logger.warning("MQTT connect failed: reason_code=%s", reason_code)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None) -> None:
        self._connected.clear()
        logger.warning("MQTT disconnected (reason_code=%s)", reason_code)

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        try:
            self._client.connect_async(self.broker, self.port, keepalive=30)
            self._client.loop_start()
        except OSError as exc:
            logger.warning("Initial MQTT connect_async error: %s", exc)

    def is_connected(self) -> bool:
        return self._connected.is_set()

    def publish(self, payload: dict[str, Any], timeout: float = 2.0) -> bool:
        """Publish payload and wait for broker PUBACK when QoS >= 1."""
        if not self.is_connected():
            return False
        try:
            msg_info = self._client.publish(
                self.topic,
                payload=json.dumps(payload),
                qos=self.qos,
            )
            msg_info.wait_for_publish(timeout=timeout)
            return msg_info.is_published()
        except Exception as exc:
            logger.warning("MQTT publish failed: %s", exc)
            return False

    def stop(self) -> None:
        if self._started:
            self._client.loop_stop()
            self._client.disconnect()
            self._started = False
