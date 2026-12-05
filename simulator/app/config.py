"""Configuration settings for the Python ESP32 simulator."""

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class SimulatorSettings(BaseSettings):
    """Environment-driven configuration for simulated ESP32 devices."""

    model_config = SettingsConfigDict(env_prefix="", case_sensitive=False)

    log_level: str = "INFO"

    mqtt_broker_host: str = "mosquitto"
    mqtt_broker_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""
    mqtt_topic_prefix: str = "iot/devices"

    sim_devices: str = "esp32-01,esp32-02,esp32-03"
    sim_publish_interval_seconds: float = 5.0

    sim_motion_probability: float = 0.15
    sim_motion_hold_min_seconds: float = 10.0
    sim_motion_hold_max_seconds: float = 25.0

    sim_temp_min_c: float = 21.0
    sim_temp_max_c: float = 32.0
    sim_temp_spike_probability: float = 0.05
    sim_temp_spike_delta_c: float = 8.0

    sim_rssi_min_dbm: int = -78
    sim_rssi_max_dbm: int = -45

    sim_force_temp_c: float | None = None
    sim_force_motion: bool | None = None

    @field_validator("sim_force_temp_c", "sim_force_motion", mode="before")
    @classmethod
    def empty_str_to_none(cls, value: object) -> object:
        if value == "":
            return None
        return value

    def device_ids(self) -> list[str]:
        """Parse comma-separated device IDs."""
        return [d.strip() for d in self.sim_devices.split(",") if d.strip()]
