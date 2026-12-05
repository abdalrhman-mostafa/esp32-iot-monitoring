#include <Arduino.h>
#include <WiFi.h>
#include <Wire.h>
#include <time.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>

#include "config.h"

// Standalone ESP32 board test (no PIR or MLX90614 sensors required).
// Blinks onboard LED, scans I2C bus, connects to Wi-Fi & MQTT, and publishes
// heartbeat telemetry marked simulated=true so you can verify it in Grafana.

#ifndef LED_BUILTIN
#define LED_BUILTIN 2
#endif

WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);

static unsigned long lastPublishMs = 0;
static unsigned long sequenceNumber = 0;

static String telemetryTopic() {
    return String(MQTT_TOPIC_PREFIX) + "/" + String(DEVICE_ID) + "/telemetry";
}

static String statusTopic() {
    return String(MQTT_TOPIC_PREFIX) + "/" + String(DEVICE_ID) + "/status";
}

static String getUtcIsoTimestamp() {
    struct tm timeinfo;
    if (!getLocalTime(&timeinfo, 1000)) {
        return "1970-01-01T00:00:00Z";
    }
    char buf[25];
    strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &timeinfo);
    return String(buf);
}

static void scanI2C() {
    Serial.println("Scanning I2C bus (SDA/SCL)...");
    byte found = 0;
    for (byte addr = 1; addr < 127; addr++) {
        Wire.beginTransmission(addr);
        if (Wire.endTransmission() == 0) {
            Serial.printf("  Found I2C device at 0x%02X\n", addr);
            found++;
        }
    }
    if (found == 0) {
        Serial.println("  No I2C devices found (expected if MLX90614 is not connected yet).");
    }
}

static void connectWifi() {
    if (WiFi.status() == WL_CONNECTED) {
        return;
    }
    Serial.printf("Connecting to Wi-Fi: %s\n", WIFI_SSID);
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    unsigned long start = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - start < 15000) {
        digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
        delay(250);
        Serial.print(".");
    }
    if (WiFi.status() == WL_CONNECTED) {
        digitalWrite(LED_BUILTIN, HIGH);
        Serial.printf("\nWi-Fi connected! IP=%s RSSI=%d dBm\n",
                      WiFi.localIP().toString().c_str(), WiFi.RSSI());
        configTime(0, 0, NTP_SERVER);
    } else {
        Serial.println("\nWi-Fi connection failed; will retry.");
    }
}

static void connectMqtt() {
    if (mqttClient.connected() || WiFi.status() != WL_CONNECTED) {
        return;
    }
    Serial.printf("Connecting to MQTT broker %s:%d...\n", MQTT_BROKER_HOST, MQTT_BROKER_PORT);
    if (mqttClient.connect(DEVICE_ID)) {
        Serial.println("MQTT connected!");
        JsonDocument statusDoc;
        statusDoc["device_id"] = DEVICE_ID;
        statusDoc["timestamp"] = getUtcIsoTimestamp();
        statusDoc["online"] = true;
        statusDoc["simulated"] = true;
        char buf[192];
        size_t len = serializeJson(statusDoc, buf, sizeof(buf));
        mqttClient.publish(statusTopic().c_str(), reinterpret_cast<const uint8_t*>(buf), len, true);
    } else {
        Serial.printf("MQTT connect failed, rc=%d\n", mqttClient.state());
    }
}

void setup() {
    Serial.begin(115200);
    delay(500);
    pinMode(LED_BUILTIN, OUTPUT);
    pinMode(PIR_SENSOR_PIN, INPUT);

    Serial.println("\n=== ESP32 Board + PIR Test (No MLX90614 Mode) ===");
    Serial.printf("Chip Model: %s, MAC: %s\n", ESP.getChipModel(), WiFi.macAddress().c_str());
    Serial.printf("PIR Sensor Pin: GPIO %d\n", PIR_SENSOR_PIN);

    Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
    scanI2C();

    mqttClient.setServer(MQTT_BROKER_HOST, MQTT_BROKER_PORT);
    mqttClient.setBufferSize(512);

    connectWifi();
    connectMqtt();
}

void loop() {
    if (WiFi.status() != WL_CONNECTED) {
        connectWifi();
    }
    if (!mqttClient.connected()) {
        connectMqtt();
    }
    mqttClient.loop();

    unsigned long now = millis();
    bool motionDetected = digitalRead(PIR_SENSOR_PIN) == HIGH;

    if (mqttClient.connected() && (now - lastPublishMs >= PUBLISH_INTERVAL_MS)) {
        lastPublishMs = now;
        sequenceNumber++;

        // Light LED when PIR detects motion
        digitalWrite(LED_BUILTIN, motionDetected ? HIGH : LOW);

        JsonDocument doc;
        doc["device_id"] = DEVICE_ID;
        doc["timestamp"] = getUtcIsoTimestamp();
        doc["sequence"] = sequenceNumber;
        doc["simulated"] = true;

        JsonObject sensors = doc["sensors"].to<JsonObject>();
        sensors["motion"] = motionDetected;
        sensors["temperature_celsius"] = 25.0;

        JsonObject statusObj = doc["status"].to<JsonObject>();
        statusObj["wifi_rssi_dbm"] = WiFi.RSSI();
        statusObj["uptime_seconds"] = millis() / 1000;

        char buf[384];
        size_t len = serializeJson(doc, buf, sizeof(buf));
        bool ok = mqttClient.publish(telemetryTopic().c_str(), buf, len);
        Serial.printf("Heartbeat seq=%lu ok=%s payload=%s\n",
                      sequenceNumber, ok ? "true" : "false", buf);
    }
}
