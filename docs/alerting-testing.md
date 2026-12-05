# Testing Prometheus Alerts with the Simulator

All alert rules are defined in [monitoring/prometheus/alert_rules.yml](../monitoring/prometheus/alert_rules.yml) and evaluated every 10 seconds by Prometheus.

View active/pending alerts at:
- **Prometheus Alerts:** `http://localhost:9090/alerts`
- **Alertmanager:** `http://localhost:9093`

## 1. `HighDeviceTemperature` (`iot_temperature_celsius > 35` for `30s`)

Set `SIM_FORCE_TEMP_C=38.5` in `.env` (or pass it inline) and restart only the simulator:

```bash
SIM_FORCE_TEMP_C=38.5 docker compose up -d simulator
```

Within ~30–40 seconds, `HighDeviceTemperature` transitions from `Pending` to `Firing`. Unset `SIM_FORCE_TEMP_C` and restart the simulator to resolve.

## 2. `DeviceOffline` & `DeviceNotReportingTelemetry`

Stop the simulator container while leaving Mosquitto, Collector, and Prometheus running:

```bash
docker compose stop simulator
```

- The simulator publishes an offline status message (`online: false`) on graceful shutdown, which immediately sets `iot_device_online` to `0`.
- After `1m`, `DeviceOffline` fires.
- After `60s` + `1m`, `DeviceNotReportingTelemetry` fires.
- Start the simulator again to resolve: `docker compose start simulator`.

## 3. `WeakWifiSignal` (`iot_device_wifi_rssi_dbm < -80` for `2m`)

Set `SIM_RSSI_MIN_DBM=-92` and `SIM_RSSI_MAX_DBM=-85` in `.env` and restart the simulator:

```bash
SIM_RSSI_MIN_DBM=-92 SIM_RSSI_MAX_DBM=-85 docker compose up -d simulator
```

After 2 minutes, `WeakWifiSignal` fires.

## 4. `ExcessiveInvalidMqttMessages`

Publish malformed payloads directly to Mosquitto (using `mosquitto_pub` inside the Mosquitto container):

```bash
for i in $(seq 1 20); do
  docker compose exec -T mosquitto mosquitto_pub -t "iot/devices/esp32-01/telemetry" -m "{invalid-json"
done
```

This increments `iot_messages_invalid_total{reason="invalid_json"}` without crashing the collector and triggers `ExcessiveInvalidMqttMessages` once the 5-minute rate exceeds `0.1/s` for `1m`.
