"""Tests for FastAPI health, readiness, metrics, and devices endpoints."""

from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry

from app.config import CollectorSettings
from app.main import create_app
from app.metrics import MetricsRecorder
from app.mqtt_consumer import MQTTTelemetryConsumer
from app.schemas import TelemetryMessage


def _build_test_client() -> tuple[TestClient, MQTTTelemetryConsumer, MetricsRecorder]:
    settings = CollectorSettings(mqtt_broker_host="localhost")
    registry = CollectorRegistry()
    recorder = MetricsRecorder(registry=registry)
    consumer = MQTTTelemetryConsumer(settings=settings, metrics=recorder)
    app = create_app(settings=settings, metrics=recorder, consumer=consumer, enable_mqtt=False)
    return TestClient(app), consumer, recorder


def test_health_endpoint() -> None:
    client, _, _ = _build_test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert "uptime_seconds" in body


def test_ready_endpoint_reflects_mqtt_state() -> None:
    client, consumer, _ = _build_test_client()

    resp = client.get("/ready")
    assert resp.status_code == 503
    assert resp.json()["mqtt_connected"] is False

    consumer._connected = True
    resp = client.get("/ready")
    assert resp.status_code == 200
    assert resp.json()["mqtt_connected"] is True


def test_metrics_and_devices_endpoints() -> None:
    client, _, recorder = _build_test_client()
    recorder.record_telemetry(
        TelemetryMessage.model_validate(
            {
                "device_id": "esp32-01",
                "timestamp": "2026-12-04T15:30:00Z",
                "sequence": 1,
                "simulated": True,
                "sensors": {"motion": True, "temperature_celsius": 26.7},
                "status": {"wifi_rssi_dbm": -54, "uptime_seconds": 3600},
            }
        ),
        received_epoch=2000.0,
    )

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    text = metrics_resp.text
    assert "iot_temperature_celsius" in text
    assert 'device_id="esp32-01"' in text
    assert "iot_motion_events_total" in text

    devices_resp = client.get("/devices")
    assert devices_resp.status_code == 200
    devices = devices_resp.json()["devices"]
    assert "esp32-01" in devices
    assert devices["esp32-01"]["temperature_celsius"] == 26.7
