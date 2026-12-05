"""Unit tests for the Python ESP32 simulator."""

import random

from app.config import SimulatorSettings
from app.device import SimulatedESP32Device


def test_telemetry_payload_matches_expected_schema() -> None:
    settings = SimulatorSettings(sim_devices="esp32-01")
    device = SimulatedESP32Device("esp32-01", settings, rng=random.Random(42), start_epoch=1000.0)

    payload = device.generate_telemetry(now_epoch=1065.0)
    assert payload["device_id"] == "esp32-01"
    assert payload["timestamp"] == "1970-01-01T00:17:45Z"
    assert payload["sequence"] == 1
    assert payload["simulated"] is True
    assert isinstance(payload["sensors"]["motion"], bool)
    assert isinstance(payload["sensors"]["temperature_celsius"], float)
    assert -120 <= payload["status"]["wifi_rssi_dbm"] <= 0
    assert payload["status"]["uptime_seconds"] == 65


def test_motion_hold_interval_prevents_flicker() -> None:
    settings = SimulatorSettings(
        sim_motion_probability=1.0,
        sim_motion_hold_min_seconds=15.0,
        sim_motion_hold_max_seconds=15.0,
    )
    device = SimulatedESP32Device("esp32-01", settings, rng=random.Random(1), start_epoch=100.0)

    p1 = device.generate_telemetry(now_epoch=100.0)
    assert p1["sensors"]["motion"] is True
    assert device.total_motion_events == 1

    # Still within 15s hold window -> motion stays True, event counter does not increment
    p2 = device.generate_telemetry(now_epoch=110.0)
    assert p2["sensors"]["motion"] is True
    assert device.total_motion_events == 1

    # Past 15s hold window -> motion clears
    p3 = device.generate_telemetry(now_epoch=116.0)
    assert p3["sensors"]["motion"] is False
    assert device.total_motion_events == 1


def test_force_overrides_for_alert_testing() -> None:
    settings = SimulatorSettings(sim_force_temp_c=41.5, sim_force_motion=True)
    device = SimulatedESP32Device("esp32-test", settings, start_epoch=0.0)

    payload = device.generate_telemetry(now_epoch=10.0)
    assert payload["sensors"]["temperature_celsius"] == 41.5
    assert payload["sensors"]["motion"] is True


def test_device_ids_parsing() -> None:
    settings = SimulatorSettings(sim_devices=" esp32-01 , esp32-02, , esp32-03 ")
    assert settings.device_ids() == ["esp32-01", "esp32-02", "esp32-03"]


def test_empty_string_optional_overrides_become_none() -> None:
    settings = SimulatorSettings(sim_force_temp_c="", sim_force_motion="")  # type: ignore[arg-type]
    assert settings.sim_force_temp_c is None
    assert settings.sim_force_motion is None
