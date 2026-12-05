"""FastAPI application for the ESP32 telemetry collector."""

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.config import CollectorSettings
from app.metrics import MetricsRecorder
from app.mqtt_consumer import MQTTTelemetryConsumer

logger = logging.getLogger(__name__)


def create_app(
    settings: CollectorSettings | None = None,
    metrics: MetricsRecorder | None = None,
    consumer: MQTTTelemetryConsumer | None = None,
    enable_mqtt: bool = True,
) -> FastAPI:
    """Create and configure the FastAPI telemetry collector application."""
    cfg = settings or CollectorSettings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    recorder = metrics or MetricsRecorder()
    mqtt_consumer = consumer or MQTTTelemetryConsumer(cfg, recorder)
    start_time = time.monotonic()

    async def _staleness_loop() -> None:
        while True:
            await asyncio.sleep(cfg.staleness_check_interval_seconds)
            stale = recorder.mark_stale_devices_offline(cfg.device_offline_timeout_seconds)
            for dev_id in stale:
                logger.warning(
                    "Device %s marked offline after %.0fs without telemetry",
                    dev_id,
                    cfg.device_offline_timeout_seconds,
                )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        staleness_task: asyncio.Task[None] | None = None
        if enable_mqtt:
            mqtt_consumer.start()
            staleness_task = asyncio.create_task(_staleness_loop())
        try:
            yield
        finally:
            if staleness_task is not None:
                staleness_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await staleness_task
            if enable_mqtt:
                mqtt_consumer.stop()

    app = FastAPI(
        title="ESP32 IoT Telemetry Collector",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.metrics = recorder
    app.state.consumer = mqtt_consumer

    @app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "healthy",
            "uptime_seconds": round(time.monotonic() - start_time, 2),
        }

    @app.get("/ready")
    def ready(response: Response) -> dict[str, object]:
        connected = mqtt_consumer.is_connected
        if not connected:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "not_ready", "mqtt_connected": False}
        return {"status": "ready", "mqtt_connected": True}

    @app.get("/metrics")
    def metrics_endpoint() -> Response:
        payload = generate_latest(recorder.registry)
        return Response(content=payload, media_type=CONTENT_TYPE_LATEST)

    @app.get("/devices")
    def list_devices() -> dict[str, object]:
        return {"devices": recorder.get_devices_snapshot()}

    return app


app = create_app()
