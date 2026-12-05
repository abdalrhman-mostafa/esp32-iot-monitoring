"""MQTT publisher client for a simulated ESP32 device."""

import json
import logging
from typing import Any

import paho.mqtt.client as mqtt

from app.config import SimulatorSettings
from app.device import SimulatedESP32Device

logger = logging.getLogger(__name__)


class DeviceMQTTPublisher:
    """Manages an independent MQTT connection per simulated ESP32 device."""

    def __init__(self, device: SimulatedESP32Device, settings: SimulatorSettings) -> None:
        self.device = device
        self.settings = settings
        self._prefix = settings.mqtt_topic_prefix.strip("/")
        self._connected = False

        self.telemetry_topic = f"{self._prefix}/{device.device_id}/telemetry"
        self.status_topic = f"{self._prefix}/{device.device_id}/status"

        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"sim-{device.device_id}",
            protocol=mqtt.MQTTv311,
        )
        if settings.mqtt_username:
            self.client.username_pw_set(settings.mqtt_username, settings.mqtt_password)

        lwt_payload = json.dumps(device.generate_status(online=False))
        self.client.will_set(self.status_topic, payload=lwt_payload, qos=1, retain=True)
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect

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
            online_payload = json.dumps(self.device.generate_status(online=True))
            client.publish(self.status_topic, payload=online_payload, qos=1, retain=True)
            logger.info("[%s] Connected to MQTT broker", self.device.device_id)
        else:
            self._connected = False
            logger.error("[%s] MQTT connect failed: %s", self.device.device_id, reason_code)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None = None,
    ) -> None:
        self._connected = False
        if reason_code != 0:
            logger.warning(
                "[%s] Unexpected MQTT disconnect: %s", self.device.device_id, reason_code
            )

    def start(self) -> None:
        self.client.connect_async(
            self.settings.mqtt_broker_host,
            self.settings.mqtt_broker_port,
            keepalive=60,
        )
        self.client.loop_start()

    def publish_telemetry(self) -> None:
        if not self._connected:
            logger.debug("[%s] Skipping publish while disconnected", self.device.device_id)
            return
        payload = self.device.generate_telemetry()
        self.client.publish(self.telemetry_topic, payload=json.dumps(payload), qos=1)
        logger.info(
            "[%s] Published seq=%d temp=%.2fC motion=%s rssi=%ddBm",
            self.device.device_id,
            payload["sequence"],
            payload["sensors"]["temperature_celsius"],
            payload["sensors"]["motion"],
            payload["status"]["wifi_rssi_dbm"],
        )

    def stop(self) -> None:
        if self._connected:
            offline_payload = json.dumps(self.device.generate_status(online=False))
            self.client.publish(self.status_topic, payload=offline_payload, qos=1, retain=True)
        try:
            self.client.disconnect()
        except Exception as exc:
            logger.debug("[%s] Disconnect error: %s", self.device.device_id, exc)
        self.client.loop_stop()
