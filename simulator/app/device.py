"""Simulated ESP32 device with PIR motion and MLX90614 infrared temperature sensors."""

import random
import time
from datetime import UTC, datetime

from app.config import SimulatorSettings


class SimulatedESP32Device:
    """Models a single ESP32 node publishing realistic PIR and MLX90614 readings."""

    def __init__(
        self,
        device_id: str,
        settings: SimulatorSettings,
        rng: random.Random | None = None,
        start_epoch: float | None = None,
    ) -> None:
        self.device_id = device_id
        self.settings = settings
        self.rng = rng or random.Random()
        self.start_epoch = start_epoch if start_epoch is not None else time.time()

        self.sequence = 0
        self.total_motion_events = 0
        self._motion_active = False
        self._motion_until_epoch = 0.0

        mid_temp = (settings.sim_temp_min_c + settings.sim_temp_max_c) / 2.0
        self._temperature_c = round(self.rng.uniform(settings.sim_temp_min_c, mid_temp + 2.0), 2)
        self._rssi_dbm = self.rng.randint(settings.sim_rssi_min_dbm, settings.sim_rssi_max_dbm)

    def _update_motion(self, now_epoch: float) -> bool:
        if self.settings.sim_force_motion is not None:
            new_state = self.settings.sim_force_motion
            if new_state and not self._motion_active:
                self.total_motion_events += 1
            self._motion_active = new_state
            return self._motion_active

        if self._motion_active:
            if now_epoch >= self._motion_until_epoch:
                self._motion_active = False
            return self._motion_active

        if self.rng.random() < self.settings.sim_motion_probability:
            hold_seconds = self.rng.uniform(
                self.settings.sim_motion_hold_min_seconds,
                self.settings.sim_motion_hold_max_seconds,
            )
            self._motion_active = True
            self._motion_until_epoch = now_epoch + hold_seconds
            self.total_motion_events += 1

        return self._motion_active

    def _update_temperature(self) -> float:
        if self.settings.sim_force_temp_c is not None:
            self._temperature_c = round(self.settings.sim_force_temp_c, 2)
            return self._temperature_c

        drift = self.rng.uniform(-0.35, 0.35)
        candidate = self._temperature_c + drift

        if self.rng.random() < self.settings.sim_temp_spike_probability:
            candidate += self.rng.uniform(2.0, self.settings.sim_temp_spike_delta_c)
        elif candidate > self.settings.sim_temp_max_c:
            # Gradually cool back into the normal operating band after a spike
            candidate -= 1.2

        lower = self.settings.sim_temp_min_c
        upper = self.settings.sim_temp_max_c + self.settings.sim_temp_spike_delta_c
        self._temperature_c = round(max(lower, min(upper, candidate)), 2)
        return self._temperature_c

    def _update_rssi(self) -> int:
        step = self.rng.randint(-2, 2)
        candidate = self._rssi_dbm + step
        self._rssi_dbm = max(
            self.settings.sim_rssi_min_dbm,
            min(self.settings.sim_rssi_max_dbm, candidate),
        )
        return self._rssi_dbm

    def generate_telemetry(self, now_epoch: float | None = None) -> dict:
        """Produce a telemetry payload matching the ESP32 MQTT JSON schema."""
        now = now_epoch if now_epoch is not None else time.time()
        self.sequence += 1

        motion = self._update_motion(now)
        temp_c = self._update_temperature()
        rssi_dbm = self._update_rssi()
        uptime_seconds = max(0, int(now - self.start_epoch))
        ts = datetime.fromtimestamp(now, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        return {
            "device_id": self.device_id,
            "timestamp": ts,
            "sequence": self.sequence,
            "simulated": True,
            "sensors": {
                "motion": motion,
                "temperature_celsius": temp_c,
            },
            "status": {
                "wifi_rssi_dbm": rssi_dbm,
                "uptime_seconds": uptime_seconds,
            },
        }

    def generate_status(self, online: bool, now_epoch: float | None = None) -> dict:
        """Produce a status payload for online/offline or LWT messages."""
        now = now_epoch if now_epoch is not None else time.time()
        ts = datetime.fromtimestamp(now, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {
            "device_id": self.device_id,
            "timestamp": ts,
            "online": online,
            "simulated": True,
        }
