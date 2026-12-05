"""Tests for MQTT payload Pydantic schemas."""

from datetime import UTC

import pytest
from pydantic import ValidationError

from app.schemas import DeviceStatusMessage, TelemetryMessage


def _valid_telemetry_payload() -> dict:
    return {
        "device_id": "esp32-01",
        "timestamp": "2026-12-04T15:30:00Z",
        "sequence": 1,
        "simulated": True,
        "sensors": {
            "motion": True,
            "temperature_celsius": 26.7,
        },
        "status": {
            "wifi_rssi_dbm": -54,
            "uptime_seconds": 3600,
        },
    }


def test_valid_telemetry_message() -> None:
    msg = TelemetryMessage.model_validate(_valid_telemetry_payload())
    assert msg.device_id == "esp32-01"
    assert msg.timestamp.tzinfo == UTC
    assert msg.sequence == 1
    assert msg.simulated is True
    assert msg.sensors.motion is True
    assert msg.sensors.temperature_celsius == 26.7
    assert msg.status.wifi_rssi_dbm == -54
    assert msg.status.uptime_seconds == 3600


def test_invalid_telemetry_missing_sensors() -> None:
    payload = _valid_telemetry_payload()
    del payload["sensors"]
    with pytest.raises(ValidationError):
        TelemetryMessage.model_validate(payload)


def test_invalid_telemetry_temperature_out_of_range() -> None:
    payload = _valid_telemetry_payload()
    payload["sensors"]["temperature_celsius"] = 999.0
    with pytest.raises(ValidationError):
        TelemetryMessage.model_validate(payload)


def test_invalid_telemetry_negative_sequence() -> None:
    payload = _valid_telemetry_payload()
    payload["sequence"] = -1
    with pytest.raises(ValidationError):
        TelemetryMessage.model_validate(payload)


def test_invalid_device_id_rejected() -> None:
    payload = _valid_telemetry_payload()
    payload["device_id"] = "../bad-id"
    with pytest.raises(ValidationError):
        TelemetryMessage.model_validate(payload)


def test_extra_fields_forbidden() -> None:
    payload = _valid_telemetry_payload()
    payload["unexpected"] = "value"
    with pytest.raises(ValidationError):
        TelemetryMessage.model_validate(payload)


def test_valid_device_status_message() -> None:
    msg = DeviceStatusMessage.model_validate(
        {
            "device_id": "esp32-02",
            "timestamp": "2026-12-04T15:30:00Z",
            "online": False,
            "simulated": True,
        }
    )
    assert msg.device_id == "esp32-02"
    assert msg.online is False
    assert msg.simulated is True
