"""Main Edge Agent runtime: Modbus polling -> Decoding -> SQLite FIFO Store-and-Forward."""

from __future__ import annotations

import logging
import os
import signal
import sys
import time
from pathlib import Path

from edge.buffer import EdgeBuffer
from edge.decoder import decode_float32, decode_machine_state, decode_uint16
from edge.modbus_client import EdgeModbusClient
from edge.mqtt_client import EdgeMqttPublisher
from edge.rest_client import EdgeRestClient
from edge.telemetry import build_telemetry_payload

LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "edge_agent.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("edge.main")


class EdgeAgent:
    """Autonomous store-and-forward IIoT edge gateway."""

    def __init__(self) -> None:
        self.device_id = os.getenv("DEVICE_ID", "EDGE-SIM-01")
        self.poll_interval = float(os.getenv("POLL_INTERVAL_SEC", "2.0"))
        self.word_order = os.getenv("WORD_ORDER", "big")
        self.byte_order = os.getenv("BYTE_ORDER", "big")
        self.batch_size = int(os.getenv("BACKFILL_BATCH_SIZE", "20"))

        self.modbus = EdgeModbusClient(
            host=os.getenv("MODBUS_HOST", "127.0.0.1"),
            port=int(os.getenv("MODBUS_PORT", "5020")),
            slave_id=int(os.getenv("MODBUS_SLAVE_ID", "1")),
        )
        self.buffer = EdgeBuffer(os.getenv("SQLITE_DB_PATH", "database/edge_buffer.db"))

        self.mqtt_enabled = os.getenv("MQTT_ENABLED", "true").lower() == "true"
        self.mqtt_required = os.getenv("MQTT_REQUIRED", "false").lower() == "true"
        self.mqtt = (
            EdgeMqttPublisher(
                broker=os.getenv("MQTT_BROKER", "127.0.0.1"),
                port=int(os.getenv("MQTT_PORT", "1883")),
                topic=os.getenv(
                    "MQTT_TOPIC", f"factory/line1/{self.device_id}/telemetry"
                ),
                device_id=self.device_id,
                qos=int(os.getenv("MQTT_QOS", "1")),
            )
            if self.mqtt_enabled
            else None
        )

        self.rest_enabled = os.getenv("REST_ENABLED", "true").lower() == "true"
        self.rest = (
            EdgeRestClient(
                url=os.getenv(
                    "REST_URL", "http://127.0.0.1:8000/api/machine-telemetry"
                ),
                token=os.getenv("REST_AUTH_TOKEN", "onebook-edge-secret-token"),
                timeout=float(os.getenv("REST_TIMEOUT_SEC", "3.0")),
            )
            if self.rest_enabled
            else None
        )

        self._sequence_num = 0
        self._running = True
        self._backoff_sec = 0.0
        self._next_drain_time = 0.0
        self._rest_online = True
        self._failed_deliveries = 0
        self._last_cycle_count = 0
        self._last_temperature = 0.0
        self._last_telemetry_ts: str | None = None
        self._last_error: str | None = None
        self._modbus_was_down = False

    def _deliver_event(self, payload: dict) -> tuple[bool, str | None]:
        """Attempt delivery to configured upstream transports."""
        if self.rest is not None:
            ok, err = self.rest.post_telemetry(payload)
            if not ok:
                return False, err

        if self.mqtt is not None:
            mqtt_ok = self.mqtt.publish(payload)
            if self.mqtt_required and not mqtt_ok:
                return False, "MQTT broker disconnected or PUBACK timeout"

        return True, None

    def drain_fifo_buffer(self) -> int:
        """Drain pending events in strict chronological FIFO order."""
        now = time.monotonic()
        if now < self._next_drain_time:
            return 0

        pending = self.buffer.get_pending(limit=self.batch_size)
        if not pending:
            self._backoff_sec = 0.0
            return 0

        delivered_count = 0
        was_backfill = len(pending) > 1 or pending[0].retry_count > 0
        if was_backfill:
            logger.info(
                "[BACKFILL] Attempting FIFO drain of %d pending record(s)...",
                self.buffer.count_pending(),
            )

        for item in pending:
            ok, err = self._deliver_event(item.payload)
            if ok:
                self.buffer.mark_delivered(item.event_id)
                delivered_count += 1
                if not self._rest_online:
                    logger.info("[UPSTREAM TRANSPORT] Upstream connectivity restored.")
                    self.buffer.record_event(
                        "UPSTREAM_RECOVERY",
                        "INFO",
                        "Upstream REST/MQTT connectivity restored.",
                    )
                self._rest_online = True
                self._last_error = None
                self._backoff_sec = 0.0
            else:
                was_online = self._rest_online
                self.buffer.mark_failed(item.event_id, err or "Delivery failed")
                self._failed_deliveries += 1
                self._rest_online = False
                self._last_error = err or "Delivery failed"
                self._backoff_sec = min(
                    16.0, 2.0 if self._backoff_sec == 0.0 else self._backoff_sec * 2.0
                )
                self._next_drain_time = time.monotonic() + self._backoff_sec
                if was_online:
                    self.buffer.record_event(
                        "UPSTREAM_FAILURE",
                        "WARNING",
                        f"Upstream delivery failed ({self._last_error}); buffering in SQLite.",
                    )
                logger.warning(
                    "[UPSTREAM TRANSPORT] Delivery failed (%s). "
                    "Buffered in SQLite (pending=%d). Retry in %.1fs.",
                    err,
                    self.buffer.count_pending(),
                    self._backoff_sec,
                )
                break  # Stop draining to preserve strict FIFO order

        if was_backfill and delivered_count > 0:
            msg = (
                f"FIFO backfill delivered {delivered_count} queued record(s) "
                f"(remaining pending={self.buffer.count_pending()})."
            )
            self.buffer.record_event("FIFO_DELIVERY", "INFO", msg)
            logger.info("[BACKFILL] %s", msg)

        return delivered_count

    def _sync_runtime_status(self, *, modbus_connected: bool, machine_status: str) -> None:
        mqtt_ok = self.mqtt.is_connected() if self.mqtt is not None else False
        self.buffer.update_runtime_status(
            device_id=self.device_id,
            modbus_connected=modbus_connected,
            mqtt_connected=mqtt_ok,
            rest_online=self._rest_online,
            machine_status=machine_status,
            cycle_count=self._last_cycle_count,
            temperature=self._last_temperature,
            failed_deliveries=self._failed_deliveries,
            last_telemetry_ts=self._last_telemetry_ts,
            last_error=self._last_error,
        )

    def run_once(self) -> bool:
        """Execute one poll -> decode -> store -> forward cycle."""
        raw = self.modbus.read_machine_registers()
        if raw is None:
            if not self._modbus_was_down:
                logger.warning(
                    "[DOWNSTREAM FIELDBUS] Machine offline; continuing loop and draining any SQLite backlog."
                )
                self.buffer.record_event(
                    "MODBUS_DISCONNECT",
                    "ERROR",
                    f"Modbus slave unreachable at {self.modbus.host}:{self.modbus.port}",
                )
                self._modbus_was_down = True
            self._sync_runtime_status(modbus_connected=False, machine_status="Disconnected")
            self.drain_fifo_buffer()
            return False

        if self._modbus_was_down:
            self.buffer.record_event(
                "MODBUS_RECONNECT",
                "INFO",
                f"Modbus slave reconnected at {self.modbus.host}:{self.modbus.port}",
            )
        self._modbus_was_down = False
        self._sequence_num += 1
        status = decode_machine_state(raw.machine_state_reg)
        cycle_count = decode_uint16(raw.cycle_count_reg)
        temperature = decode_float32(
            raw.temp_high_reg,
            raw.temp_low_reg,
            word_order=self.word_order,
            byte_order=self.byte_order,
        )

        payload = build_telemetry_payload(
            device_id=self.device_id,
            status=status,
            cycle_count=cycle_count,
            temperature=temperature,
            sequence_num=self._sequence_num,
        )

        self._last_cycle_count = cycle_count
        self._last_temperature = temperature
        self._last_telemetry_ts = payload["timestamp_iso"]

        self.buffer.enqueue(payload)
        pending_now = self.buffer.count_pending()
        if self._rest_online:
            logger.info(
                "Polled %s | status=%s cycle=%d temp=%.2fC",
                payload["event_id"],
                status,
                cycle_count,
                temperature,
            )
        else:
            logger.info(
                "[OFFLINE BUFFER] Queued %s | cycle=%d temp=%.2fC | SQLite pending=%d",
                payload["event_id"],
                cycle_count,
                temperature,
                pending_now,
            )

        self.drain_fifo_buffer()
        self._sync_runtime_status(modbus_connected=True, machine_status=status)
        return True

    def run_forever(self) -> None:
        """Run fixed-interval polling loop until interrupted."""
        if self.mqtt is not None:
            self.mqtt.start()

        logger.info(
            "Edge Agent started (device=%s, poll=%.1fs)",
            self.device_id,
            self.poll_interval,
        )
        try:
            while self._running:
                loop_start = time.monotonic()
                self.run_once()
                elapsed = time.monotonic() - loop_start
                sleep_for = max(0.0, self.poll_interval - elapsed)
                if sleep_for > 0:
                    time.sleep(sleep_for)
        finally:
            self.shutdown()

    def stop(self) -> None:
        self._running = False

    def shutdown(self) -> None:
        self.modbus.close()
        if self.mqtt is not None:
            self.mqtt.stop()
        if self.rest is not None:
            self.rest.close()
        self.buffer.close()
        logger.info("Edge Agent shut down cleanly.")


def main() -> None:
    agent = EdgeAgent()

    def _handle_signal(signum, frame) -> None:
        logger.info("Received signal %s, stopping Edge Agent...", signum)
        agent.stop()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    agent.run_forever()


if __name__ == "__main__":
    main()
