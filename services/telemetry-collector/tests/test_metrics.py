"""Tests for Prometheus metrics recording and device state tracking."""

from prometheus_client import CollectorRegistry

from app.metrics import MetricsRecorder
from app.schemas import DeviceStatusMessage, TelemetryMessage


def _make_telemetry(
    device_id: str = "esp32-01",
    sequence: int = 1,
    motion: bool = False,
    temp: float = 25.5,
    rssi: int = -58,
    simulated: bool = True,
) -> TelemetryMessage:
    return TelemetryMessage.model_validate(
        {
            "device_id": device_id,
            "timestamp": "2026-12-04T15:30:00Z",
            "sequence": sequence,
            "simulated": simulated,
            "sensors": {
                "motion": motion,
                "temperature_celsius": temp,
            },
            "status": {
                "wifi_rssi_dbm": rssi,
                "uptime_seconds": 120,
            },
        }
    )


def test_temperature_and_rssi_metric_updates() -> None:
    registry = CollectorRegistry()
    recorder = MetricsRecorder(registry=registry)

    recorder.record_telemetry(_make_telemetry(temp=27.3, rssi=-61), received_epoch=1000.0)

    assert (
        registry.get_sample_value(
            "iot_temperature_celsius", {"device_id": "esp32-01", "simulated": "true"}
        )
        == 27.3
    )
    assert registry.get_sample_value("iot_device_wifi_rssi_dbm", {"device_id": "esp32-01"}) == -61.0
    assert (
        registry.get_sample_value("iot_device_last_seen_timestamp", {"device_id": "esp32-01"})
        == 1000.0
    )
    assert registry.get_sample_value("iot_device_online", {"device_id": "esp32-01"}) == 1.0


def test_motion_gauge_and_rising_edge_counter() -> None:
    registry = CollectorRegistry()
    recorder = MetricsRecorder(registry=registry)

    # Initial idle
    recorder.record_telemetry(_make_telemetry(sequence=1, motion=False), received_epoch=100.0)
    assert (
        registry.get_sample_value(
            "iot_motion_detected", {"device_id": "esp32-01", "simulated": "true"}
        )
        == 0.0
    )
    assert (
        registry.get_sample_value(
            "iot_motion_events_total", {"device_id": "esp32-01", "simulated": "true"}
        )
        is None
    )

    # Rising edge False -> True increments counter once
    recorder.record_telemetry(_make_telemetry(sequence=2, motion=True), received_epoch=105.0)
    assert (
        registry.get_sample_value(
            "iot_motion_detected", {"device_id": "esp32-01", "simulated": "true"}
        )
        == 1.0
    )
    assert (
        registry.get_sample_value(
            "iot_motion_events_total", {"device_id": "esp32-01", "simulated": "true"}
        )
        == 1.0
    )

    # Sustained True does not increment again
    recorder.record_telemetry(_make_telemetry(sequence=3, motion=True), received_epoch=110.0)
    assert (
        registry.get_sample_value(
            "iot_motion_events_total", {"device_id": "esp32-01", "simulated": "true"}
        )
        == 1.0
    )

    # Return to False, then True again -> counter becomes 2
    recorder.record_telemetry(_make_telemetry(sequence=4, motion=False), received_epoch=115.0)
    recorder.record_telemetry(_make_telemetry(sequence=5, motion=True), received_epoch=120.0)
    assert (
        registry.get_sample_value(
            "iot_motion_events_total", {"device_id": "esp32-01", "simulated": "true"}
        )
        == 2.0
    )


def test_multiple_devices_tracked_independently() -> None:
    registry = CollectorRegistry()
    recorder = MetricsRecorder(registry=registry)

    recorder.record_telemetry(
        _make_telemetry(device_id="esp32-01", temp=22.0, motion=True), received_epoch=500.0
    )
    recorder.record_telemetry(
        _make_telemetry(device_id="esp32-02", temp=29.5, motion=False, simulated=False),
        received_epoch=505.0,
    )

    assert (
        registry.get_sample_value(
            "iot_temperature_celsius", {"device_id": "esp32-01", "simulated": "true"}
        )
        == 22.0
    )
    assert (
        registry.get_sample_value(
            "iot_temperature_celsius", {"device_id": "esp32-02", "simulated": "false"}
        )
        == 29.5
    )
    assert (
        registry.get_sample_value("iot_device_last_seen_timestamp", {"device_id": "esp32-01"})
        == 500.0
    )
    assert (
        registry.get_sample_value("iot_device_last_seen_timestamp", {"device_id": "esp32-02"})
        == 505.0
    )


def test_device_last_seen_and_staleness_offline() -> None:
    registry = CollectorRegistry()
    recorder = MetricsRecorder(registry=registry)

    recorder.record_telemetry(_make_telemetry(device_id="esp32-01"), received_epoch=1000.0)
    assert recorder.mark_stale_devices_offline(timeout_seconds=60.0, now_epoch=1050.0) == []
    assert registry.get_sample_value("iot_device_online", {"device_id": "esp32-01"}) == 1.0

    stale = recorder.mark_stale_devices_offline(timeout_seconds=60.0, now_epoch=1061.0)
    assert stale == ["esp32-01"]
    assert registry.get_sample_value("iot_device_online", {"device_id": "esp32-01"}) == 0.0


def test_status_message_marks_device_offline() -> None:
    registry = CollectorRegistry()
    recorder = MetricsRecorder(registry=registry)

    recorder.record_telemetry(_make_telemetry(device_id="esp32-01"), received_epoch=1000.0)
    recorder.record_status(
        DeviceStatusMessage.model_validate(
            {
                "device_id": "esp32-01",
                "timestamp": "2026-12-04T15:31:00Z",
                "online": False,
                "simulated": True,
            }
        ),
        received_epoch=1060.0,
    )
    assert registry.get_sample_value("iot_device_online", {"device_id": "esp32-01"}) == 0.0
