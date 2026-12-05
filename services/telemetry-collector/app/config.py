"""Configuration settings for the telemetry collector service."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class CollectorSettings(BaseSettings):
    """Environment-driven configuration for the telemetry collector."""

    model_config = SettingsConfigDict(env_prefix="", case_sensitive=False)

    collector_host: str = "0.0.0.0"
    collector_port: int = 8000
    log_level: str = "INFO"

    mqtt_broker_host: str = "mosquitto"
    mqtt_broker_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""
    mqtt_topic_prefix: str = "iot/devices"
    mqtt_client_id: str = "telemetry-collector"
    mqtt_keepalive_seconds: int = 60

    device_offline_timeout_seconds: float = 60.0
    staleness_check_interval_seconds: float = 10.0
