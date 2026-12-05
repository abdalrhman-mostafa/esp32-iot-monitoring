"""Pydantic schemas for validating incoming MQTT telemetry and status payloads."""

import re
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

DEVICE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _validate_device_id(value: str) -> str:
    cleaned = value.strip()
    if not DEVICE_ID_PATTERN.match(cleaned):
        raise ValueError(
            "device_id must be 1-64 characters of alphanumeric, '-' or '_', "
            "starting with an alphanumeric character"
        )
    return cleaned


class SensorReadings(BaseModel):
    """Sensor measurements reported by an ESP32 node."""

    model_config = ConfigDict(extra="forbid")

    motion: bool
    temperature_celsius: float = Field(..., ge=-70.0, le=380.0)


class DeviceStatusInfo(BaseModel):
    """Device health and network diagnostics."""

    model_config = ConfigDict(extra="forbid")

    wifi_rssi_dbm: int = Field(..., ge=-120, le=0)
    uptime_seconds: int = Field(..., ge=0)


class TelemetryMessage(BaseModel):
    """Schema for messages published on iot/devices/{device_id}/telemetry."""

    model_config = ConfigDict(extra="forbid")

    device_id: str
    timestamp: datetime
    sequence: int = Field(..., ge=0)
    simulated: bool = False
    sensors: SensorReadings
    status: DeviceStatusInfo

    @field_validator("device_id")
    @classmethod
    def check_device_id(cls, v: str) -> str:
        return _validate_device_id(v)

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, v: datetime) -> datetime:
        return _ensure_utc(v)


class DeviceStatusMessage(BaseModel):
    """Schema for messages published on iot/devices/{device_id}/status (including LWT)."""

    model_config = ConfigDict(extra="forbid")

    device_id: str
    timestamp: datetime
    online: bool
    simulated: bool = False

    @field_validator("device_id")
    @classmethod
    def check_device_id(cls, v: str) -> str:
        return _validate_device_id(v)

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, v: datetime) -> datetime:
        return _ensure_utc(v)
