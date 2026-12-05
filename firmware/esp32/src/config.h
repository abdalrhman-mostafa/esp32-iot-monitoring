#pragma once

// =============================================================================
// ESP32 IoT Node Configuration
// Override these via PlatformIO build_flags or a local untracked secrets header.
// Never commit real Wi-Fi or MQTT credentials to version control.
// =============================================================================

#ifndef DEVICE_ID
#define DEVICE_ID "esp32-01"
#endif

#ifndef WIFI_SSID
#define WIFI_SSID "Orange-Ahmed"
#endif

#ifndef WIFI_PASSWORD
#define WIFI_PASSWORD "0243115292"
#endif

#ifndef MQTT_BROKER_HOST
#define MQTT_BROKER_HOST "192.168.1.100"
#endif

#ifndef MQTT_BROKER_PORT
#define MQTT_BROKER_PORT 1883
#endif

#ifndef MQTT_USERNAME
#define MQTT_USERNAME ""
#endif

#ifndef MQTT_PASSWORD
#define MQTT_PASSWORD ""
#endif

#ifndef MQTT_TOPIC_PREFIX
#define MQTT_TOPIC_PREFIX "iot/devices"
#endif

// Sensor pin configuration (adjust for your wiring)
#ifndef PIR_SENSOR_PIN
#define PIR_SENSOR_PIN 27
#endif

#ifndef I2C_SDA_PIN
#define I2C_SDA_PIN 21
#endif

#ifndef I2C_SCL_PIN
#define I2C_SCL_PIN 22
#endif

// Telemetry publish interval in milliseconds
#ifndef PUBLISH_INTERVAL_MS
#define PUBLISH_INTERVAL_MS 5000
#endif

// NTP server for UTC timestamps
#ifndef NTP_SERVER
#define NTP_SERVER "pool.ntp.org"
#endif
