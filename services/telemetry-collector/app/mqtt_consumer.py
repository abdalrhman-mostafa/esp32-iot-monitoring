"""MQTT consumer that subscribes to device topics, validates payloads, and updates metrics."""

import json
import logging
from typing import Any

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from app.config import CollectorSettings
from app.metrics import MetricsRecorder
from app.schemas import DeviceStatusMessage, TelemetryMessage

logger = logging.getLogger(__name__)


class MQTTTelemetryConsumer:
    """Reliable MQTT subscriber with automatic reconnection and safe payload validation."""

    def __init__(self, settings: CollectorSettings, metrics: MetricsRecorder) -> None:
        self.settings = settings
        self.metrics = metrics
        self._connected = False
        self._topic_prefix = settings.mqtt_topic_prefix.strip("/")

        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=settings.mqtt_client_id,
            protocol=mqtt.MQTTv311,
        )
        if settings.mqtt_username:
            self.client.username_pw_set(settings.mqtt_username, settings.mqtt_password)

        self.client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

    @property
    def is_connected(self) -> bool:
        return self._connected

    def start(self) -> None:
        """Connect to the MQTT broker asynchronously and start the network loop."""
        logger.info(
            "Connecting to MQTT broker at %s:%s",
            self.settings.mqtt_broker_host,
            self.settings.mqtt_broker_port,
        )
        self.client.connect_async(
            self.settings.mqtt_broker_host,
            self.settings.mqtt_broker_port,
            keepalive=self.settings.mqtt_keepalive_seconds,
        )
        self.client.loop_start()

    def stop(self) -> None:
        """Disconnect cleanly and stop the MQTT network loop."""
        logger.info("Stopping MQTT consumer")
        self._connected = False
        try:
            self.client.disconnect()
        except Exception as exc:
            logger.debug("Error during MQTT disconnect: %s", exc)
        self.client.loop_stop()

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None = None,
    ) -> None:
        if reason_code == 0:
            self._connected = True
            telemetry_topic = f"{self._topic_prefix}/+/telemetry"
            status_topic = f"{self._topic_prefix}/+/status"
            client.subscribe([(telemetry_topic, 1), (status_topic, 1)])
            logger.info(
                "Connected to MQTT broker; subscribed to %s and %s",
                telemetry_topic,
                status_topic,
            )
        else:
            self._connected = False
            logger.error("MQTT connection failed with reason code: %s", reason_code)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None = None,
    ) -> None:
        self._connected = False
        if reason_code == 0:
            logger.info("Disconnected cleanly from MQTT broker")
        else:
            logger.warning(
                "Unexpected MQTT disconnection (reason=%s); paho-mqtt will reconnect",
                reason_code,
            )

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        msg: mqtt.MQTTMessage,
    ) -> None:
        self.process_message(msg.topic, msg.payload)

    def _parse_topic(self, topic: str) -> tuple[str, str] | None:
        """Extract (device_id, topic_type) from '{prefix}/{device_id}/{telemetry|status}'."""
        expected_prefix = f"{self._topic_prefix}/"
        if not topic.startswith(expected_prefix):
            return None
        remainder = topic[len(expected_prefix) :]
        parts = remainder.split("/")
        if len(parts) != 2:
            return None
        device_id, topic_type = parts
        if not device_id or topic_type not in ("telemetry", "status"):
            return None
        return device_id, topic_type

    def process_message(self, topic: str, payload: bytes) -> bool:
        """Validate and record a single MQTT message. Returns True if valid."""
        parsed_topic = self._parse_topic(topic)
        if parsed_topic is None:
            logger.warning("Received message on unexpected topic: %s", topic)
            self.metrics.record_invalid_message("unknown_topic")
            return False

        topic_device_id, topic_type = parsed_topic

        try:
            raw_text = payload.decode("utf-8")
            data = json.loads(raw_text)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("Malformed JSON payload on topic %s: %s", topic, exc)
            self.metrics.record_invalid_message("invalid_json")
            return False

        if not isinstance(data, dict):
            logger.warning("Payload on topic %s is not a JSON object", topic)
            self.metrics.record_invalid_message("validation_error")
            return False

        try:
            if topic_type == "telemetry":
                telemetry = TelemetryMessage.model_validate(data)
                if telemetry.device_id != topic_device_id:
                    logger.warning(
                        "Device ID mismatch: topic=%s payload=%s",
                        topic_device_id,
                        telemetry.device_id,
                    )
                    self.metrics.record_invalid_message("device_id_mismatch")
                    return False
                self.metrics.record_telemetry(telemetry)
                return True

            status_msg = DeviceStatusMessage.model_validate(data)
            if status_msg.device_id != topic_device_id:
                logger.warning(
                    "Device ID mismatch: topic=%s payload=%s",
                    topic_device_id,
                    status_msg.device_id,
                )
                self.metrics.record_invalid_message("device_id_mismatch")
                return False
            self.metrics.record_status(status_msg)
            return True
        except ValidationError as exc:
            logger.warning("Schema validation failed on topic %s: %s", topic, exc.errors())
            self.metrics.record_invalid_message("validation_error")
            return False
