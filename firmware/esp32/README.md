# ESP32 Firmware (Arduino / PlatformIO)

> **Note:** This firmware has been prepared to match the exact MQTT JSON schema used by the Python simulator (`simulated: false`), but it has **not** yet been compiled or tested against physical ESP32, PIR, or MLX90614 hardware.

## Hardware Wiring (Default Pins)

| Component | ESP32 Pin | Notes |
|---|---|---|
| PIR Motion Sensor (OUT) | `GPIO 27` | Configurable via `PIR_SENSOR_PIN` |
| MLX90614 SDA | `GPIO 21` | Configurable via `I2C_SDA_PIN` |
| MLX90614 SCL | `GPIO 22` | Configurable via `I2C_SCL_PIN` |
| Power | `3.3V` / `GND` | Verify module voltage regulator before connecting |

## Required Libraries (`platformio.ini`)

- `knolleary/PubSubClient@^2.8`
- `bblanchon/ArduinoJson@^7.2.1`
- `adafruit/Adafruit MLX90614 Library@^2.1.5`

## Building and Flashing with PlatformIO

1. Install [PlatformIO CLI](https://platformio.org/install/cli) or the PlatformIO IDE extension.
2. Override Wi-Fi and MQTT settings via `build_flags` in `platformio.ini` (or a local untracked header) so secrets are never committed:
   ```ini
   build_flags =
       -D DEVICE_ID=\"esp32-01\"
       -D WIFI_SSID=\"YourSSID\"
       -D WIFI_PASSWORD=\"YourPassword\"
       -D MQTT_BROKER_HOST=\"192.168.1.50\"
   ```
3. **Test the ESP32 board right now (without sensors):**
   ```bash
   cd firmware/esp32
   pio run -e esp32dev_board_test --target upload
   pio device monitor
   ```
   This blinks the onboard LED, scans the I2C bus, connects to Wi-Fi and Mosquitto, and publishes heartbeat telemetry (`simulated: true`) so you can verify your physical ESP32 in Grafana.

4. **Build and upload production firmware (once PIR + MLX90614 are connected):**
   ```bash
   cd firmware/esp32
   pio run -e esp32dev --target upload
   pio device monitor
   ```
