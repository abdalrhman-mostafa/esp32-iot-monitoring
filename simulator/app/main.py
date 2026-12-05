"""Entrypoint for running multiple simulated ESP32 devices."""

import logging
import signal
import threading

from app.config import SimulatorSettings
from app.device import SimulatedESP32Device
from app.mqtt_publisher import DeviceMQTTPublisher

logger = logging.getLogger(__name__)


def main() -> None:
    settings = SimulatorSettings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    device_ids = settings.device_ids()
    if not device_ids:
        raise ValueError("SIM_DEVICES must contain at least one device ID")

    publishers = [
        DeviceMQTTPublisher(SimulatedESP32Device(device_id, settings), settings)
        for device_id in device_ids
    ]

    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("Received signal %s; shutting down simulator", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info(
        "Starting ESP32 simulator for devices=%s (interval=%.1fs)",
        device_ids,
        settings.sim_publish_interval_seconds,
    )
    for pub in publishers:
        pub.start()

    try:
        while not stop_event.is_set():
            for pub in publishers:
                pub.publish_telemetry()
            stop_event.wait(settings.sim_publish_interval_seconds)
    finally:
        for pub in publishers:
            pub.stop()
        logger.info("Simulator stopped")


if __name__ == "__main__":
    main()
