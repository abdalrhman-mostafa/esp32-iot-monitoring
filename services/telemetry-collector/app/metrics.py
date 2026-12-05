"""Prometheus metrics and thread-safe device state tracking."""

import threading
import time
from dataclasses import dataclass

from prometheus_client import CollectorRegistry, Counter, Gauge

from app.schemas import DeviceStatusMessage, TelemetryMessage


@dataclass
class DeviceState:
    """In-memory snapshot of a device's latest reported state."""

    device_id: str
    last_seen_epoch: float
    online: bool
    simulated: bool
    motion_active: bool = False
    temperature_celsius: float | None = None
    wifi_rssi_dbm: int | None = None
    sequence: int | None = None


class MetricsRecorder:
    """Manages Prometheus metrics and per-device state."""

    def __init__(self, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry if registry is not None else CollectorRegistry(auto_describe=True)
        self._lock = threading.Lock()
        self._devices: dict[str, DeviceState] = {}

        self.temperature_celsius = Gauge(
            "iot_temperature_celsius",
            "Latest object temperature reading in Celsius from MLX90614 or simulator",
            labelnames=["device_id", "simulated"],
            registry=self.registry,
        )
        self.motion_detected = Gauge(
            "iot_motion_detected",
            "Current PIR motion sensor state (1 = motion detected, 0 = idle)",
            labelnames=["device_id", "simulated"],
            registry=self.registry,
        )
        self.motion_events_total = Counter(
            "iot_motion_events_total",
            "Total number of PIR motion detection events (rising edge transitions)",
            labelnames=["device_id", "simulated"],
            registry=self.registry,
        )
        self.device_last_seen_timestamp = Gauge(
            "iot_device_last_seen_timestamp",
            "Unix timestamp (UTC seconds) when the device was last seen",
            labelnames=["device_id"],
            registry=self.registry,
        )
        self.device_wifi_rssi_dbm = Gauge(
            "iot_device_wifi_rssi_dbm",
            "Latest Wi-Fi RSSI signal strength in dBm",
            labelnames=["device_id"],
            registry=self.registry,
        )
        self.messages_received_total = Counter(
            "iot_messages_received_total",
            "Total valid MQTT messages received",
            labelnames=["device_id", "topic_type"],
            registry=self.registry,
        )
        self.messages_invalid_total = Counter(
            "iot_messages_invalid_total",
            "Total malformed or invalid MQTT messages rejected",
            labelnames=["reason"],
            registry=self.registry,
        )
        self.device_online = Gauge(
            "iot_device_online",
            "Device online status (1 = online, 0 = offline)",
            labelnames=["device_id"],
            registry=self.registry,
        )

    def record_telemetry(self, msg: TelemetryMessage, received_epoch: float | None = None) -> None:
        """Update metrics and device state from a validated telemetry message."""
        now = received_epoch if received_epoch is not None else time.time()
        sim_label = str(msg.simulated).lower()

        with self._lock:
            prev = self._devices.get(msg.device_id)
            prev_motion = prev.motion_active if prev is not None else False

            self.temperature_celsius.labels(
                device_id=msg.device_id,
                simulated=sim_label,
            ).set(msg.sensors.temperature_celsius)

            self.motion_detected.labels(
                device_id=msg.device_id,
                simulated=sim_label,
            ).set(1 if msg.sensors.motion else 0)

            # Count rising-edge motion transitions so sustained motion isn't double-counted.
            if msg.sensors.motion and not prev_motion:
                self.motion_events_total.labels(
                    device_id=msg.device_id,
                    simulated=sim_label,
                ).inc()

            self.device_last_seen_timestamp.labels(device_id=msg.device_id).set(now)
            self.device_wifi_rssi_dbm.labels(device_id=msg.device_id).set(msg.status.wifi_rssi_dbm)
            self.device_online.labels(device_id=msg.device_id).set(1)
            self.messages_received_total.labels(
                device_id=msg.device_id,
                topic_type="telemetry",
            ).inc()

            self._devices[msg.device_id] = DeviceState(
                device_id=msg.device_id,
                last_seen_epoch=now,
                online=True,
                simulated=msg.simulated,
                motion_active=msg.sensors.motion,
                temperature_celsius=msg.sensors.temperature_celsius,
                wifi_rssi_dbm=msg.status.wifi_rssi_dbm,
                sequence=msg.sequence,
            )

    def record_status(self, msg: DeviceStatusMessage, received_epoch: float | None = None) -> None:
        """Update online/offline status from a device status or LWT message."""
        now = received_epoch if received_epoch is not None else time.time()

        with self._lock:
            self.device_online.labels(device_id=msg.device_id).set(1 if msg.online else 0)
            if msg.online:
                self.device_last_seen_timestamp.labels(device_id=msg.device_id).set(now)
            self.messages_received_total.labels(
                device_id=msg.device_id,
                topic_type="status",
            ).inc()

            existing = self._devices.get(msg.device_id)
            if existing is None:
                self._devices[msg.device_id] = DeviceState(
                    device_id=msg.device_id,
                    last_seen_epoch=now,
                    online=msg.online,
                    simulated=msg.simulated,
                )
            else:
                existing.online = msg.online
                if msg.online:
                    existing.last_seen_epoch = now

    def record_invalid_message(self, reason: str) -> None:
        """Increment invalid message counter with a bounded reason label."""
        self.messages_invalid_total.labels(reason=reason).inc()

    def mark_stale_devices_offline(
        self, timeout_seconds: float, now_epoch: float | None = None
    ) -> list[str]:
        """Mark devices silent for longer than timeout_seconds as offline."""
        now = now_epoch if now_epoch is not None else time.time()
        marked_offline: list[str] = []

        with self._lock:
            for device_id, state in self._devices.items():
                if state.online and (now - state.last_seen_epoch) > timeout_seconds:
                    state.online = False
                    self.device_online.labels(device_id=device_id).set(0)
                    marked_offline.append(device_id)

        return marked_offline

    def get_devices_snapshot(self) -> dict[str, dict]:
        """Return a JSON-serializable snapshot of all tracked devices."""
        with self._lock:
            return {
                device_id: {
                    "device_id": state.device_id,
                    "online": state.online,
                    "simulated": state.simulated,
                    "last_seen_epoch": state.last_seen_epoch,
                    "motion_active": state.motion_active,
                    "temperature_celsius": state.temperature_celsius,
                    "wifi_rssi_dbm": state.wifi_rssi_dbm,
                    "sequence": state.sequence,
                }
                for device_id, state in self._devices.items()
            }
