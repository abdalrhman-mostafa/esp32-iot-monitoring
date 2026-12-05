"""Tests for MQTT consumer message processing and connection handling."""

import json
from unittest.mock import MagicMock

from prometheus_client import CollectorRegistry

from app.config import CollectorSettings
from app.metrics import MetricsRecorder
from app.mqtt_consumer import MQTTTelemetryConsumer


def _create_consumer() -> tuple[MQTTTelemetryConsumer, CollectorRegistry]:
    settings = CollectorSettings(mqtt_broker_host="localhost", mqtt_broker_port=1883)
    registry = CollectorRegistry()
    recorder = MetricsRecorder(registry=registry)
    consumer = MQTTTelemetryConsumer(settings=settings, metrics=recorder)
    return consumer, registry


def test_process_valid_telemetry_message() -> None:
    consumer, registry = _create_consumer()
    payload = json.dumps(
        {
            "device_id": "esp32-01",
            "timestamp": "2026-12-04T15:30:00Z",
            "sequence": 42,
            "simulated": True,
            "sensors": {"motion": True, "temperature_celsius": 24.8},
            "status": {"wifi_rssi_dbm": -55, "uptime_seconds": 600},
        }
    ).encode("utf-8")

    ok = consumer.process_message("iot/devices/esp32-01/telemetry", payload)
    assert ok is True
    assert (
        registry.get_sample_value(
            "iot_messages_received_total",
            {"device_id": "esp32-01", "topic_type": "telemetry"},
        )
        == 1.0
    )


def test_process_malformed_json_does_not_crash() -> None:
    consumer, registry = _create_consumer()
    ok = consumer.process_message("iot/devices/esp32-01/telemetry", b"{bad-json")
    assert ok is False
    assert (
        registry.get_sample_value("iot_messages_invalid_total", {"reason": "invalid_json"}) == 1.0
    )


def test_process_schema_validation_error() -> None:
    consumer, registry = _create_consumer()
    payload = json.dumps({"device_id": "esp32-01", "sequence": 1}).encode("utf-8")
    ok = consumer.process_message("iot/devices/esp32-01/telemetry", payload)
    assert ok is False
    assert (
        registry.get_sample_value("iot_messages_invalid_total", {"reason": "validation_error"})
        == 1.0
    )


def test_process_device_id_mismatch_rejected() -> None:
    consumer, registry = _create_consumer()
    payload = json.dumps(
        {
            "device_id": "esp32-99",
            "timestamp": "2026-12-04T15:30:00Z",
            "sequence": 1,
            "simulated": True,
            "sensors": {"motion": False, "temperature_celsius": 23.0},
            "status": {"wifi_rssi_dbm": -60, "uptime_seconds": 10},
        }
    ).encode("utf-8")
    ok = consumer.process_message("iot/devices/esp32-01/telemetry", payload)
    assert ok is False
    assert (
        registry.get_sample_value("iot_messages_invalid_total", {"reason": "device_id_mismatch"})
        == 1.0
    )


def test_process_unknown_topic_rejected() -> None:
    consumer, registry = _create_consumer()
    ok = consumer.process_message("other/topic", b"{}")
    assert ok is False
    assert (
        registry.get_sample_value("iot_messages_invalid_total", {"reason": "unknown_topic"}) == 1.0
    )


def test_mqtt_connection_and_disconnection_state() -> None:
    consumer, _ = _create_consumer()
    mock_client = MagicMock()

    assert consumer.is_connected is False

    # Simulate failed connection (reason_code != 0)
    consumer._on_connect(mock_client, None, MagicMock(), 1, None)
    assert consumer.is_connected is False
    mock_client.subscribe.assert_not_called()

    # Simulate successful connection (reason_code == 0)
    consumer._on_connect(mock_client, None, MagicMock(), 0, None)
    assert consumer.is_connected is True
    mock_client.subscribe.assert_called_once_with(
        [("iot/devices/+/telemetry", 1), ("iot/devices/+/status", 1)]
    )

    # Simulate unexpected disconnection
    consumer._on_disconnect(mock_client, None, MagicMock(), 7, None)
    assert consumer.is_connected is False
