#include <Arduino.h>
#include <WiFi.h>
#include <Wire.h>
#include <time.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Adafruit_MLX90614.h>

#include "config.h"

WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);
Adafruit_MLX90614 mlx = Adafruit_MLX90614();

static unsigned long lastPublishMs = 0;
static unsigned long sequenceNumber = 0;
static bool mlxAvailable = false;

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

static void connectWifi() {
    if (WiFi.status() == WL_CONNECTED) {
        return;
    }
    Serial.printf("Connecting to Wi-Fi SSID: %s\n", WIFI_SSID);
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    unsigned long startAttempt = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - startAttempt < 15000) {
        delay(250);
        Serial.print(".");
    }
    if (WiFi.status() == WL_CONNECTED) {
        Serial.printf("\nWi-Fi connected. IP=%s RSSI=%d dBm\n",
                      WiFi.localIP().toString().c_str(), WiFi.RSSI());
        configTime(0, 0, NTP_SERVER);
    } else {
        Serial.println("\nWi-Fi connection timeout; will retry.");
    }
}

static void publishStatus(bool online) {
    JsonDocument doc;
    doc["device_id"] = DEVICE_ID;
    doc["timestamp"] = getUtcIsoTimestamp();
    doc["online"] = online;
    doc["simulated"] = false;

    char buffer[192];
    size_t len = serializeJson(doc, buffer, sizeof(buffer));
    mqttClient.publish(statusTopic().c_str(), reinterpret_cast<const uint8_t*>(buffer), len, true);
}

static void connectMqtt() {
    if (mqttClient.connected() || WiFi.status() != WL_CONNECTED) {
        return;
    }

    JsonDocument lwtDoc;
    lwtDoc["device_id"] = DEVICE_ID;
    lwtDoc["timestamp"] = getUtcIsoTimestamp();
    lwtDoc["online"] = false;
    lwtDoc["simulated"] = false;
    char lwtBuffer[192];
    serializeJson(lwtDoc, lwtBuffer, sizeof(lwtBuffer));

    Serial.printf("Connecting to MQTT broker %s:%d...\n", MQTT_BROKER_HOST, MQTT_BROKER_PORT);
    bool connected = false;
    if (strlen(MQTT_USERNAME) > 0) {
        connected = mqttClient.connect(
            DEVICE_ID,
            MQTT_USERNAME,
            MQTT_PASSWORD,
            statusTopic().c_str(),
            1,
            true,
            lwtBuffer
        );
    } else {
        connected = mqttClient.connect(
            DEVICE_ID,
            statusTopic().c_str(),
            1,
            true,
            lwtBuffer
        );
    }

    if (connected) {
        Serial.println("MQTT connected.");
        publishStatus(true);
    } else {
        Serial.printf("MQTT connect failed, rc=%d\n", mqttClient.state());
    }
}

static void publishTelemetry() {
    bool motionDetected = digitalRead(PIR_SENSOR_PIN) == HIGH;
    double objectTempC = mlxAvailable ? mlx.readObjectTempC() : NAN;

    if (isnan(objectTempC)) {
        Serial.println("Warning: MLX90614 reading NaN; skipping telemetry publish.");
        return;
    }

    sequenceNumber++;

    JsonDocument doc;
    doc["device_id"] = DEVICE_ID;
    doc["timestamp"] = getUtcIsoTimestamp();
    doc["sequence"] = sequenceNumber;
    doc["simulated"] = false;

    JsonObject sensors = doc["sensors"].to<JsonObject>();
    sensors["motion"] = motionDetected;
    sensors["temperature_celsius"] = round(objectTempC * 100.0) / 100.0;

    JsonObject statusObj = doc["status"].to<JsonObject>();
    statusObj["wifi_rssi_dbm"] = WiFi.RSSI();
    statusObj["uptime_seconds"] = millis() / 1000;

    char buffer[384];
    size_t len = serializeJson(doc, buffer, sizeof(buffer));
    bool ok = mqttClient.publish(telemetryTopic().c_str(), buffer, len);
    Serial.printf("Published telemetry seq=%lu ok=%s payload=%s\n",
                  sequenceNumber, ok ? "true" : "false", buffer);
}

void setup() {
    Serial.begin(115200);
    pinMode(PIR_SENSOR_PIN, INPUT);

    Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
    mlxAvailable = mlx.begin();
    if (!mlxAvailable) {
        Serial.println("ERROR: Could not find MLX90614 sensor on I2C bus.");
    }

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
    if (mqttClient.connected() && (now - lastPublishMs >= PUBLISH_INTERVAL_MS)) {
        lastPublishMs = now;
        publishTelemetry();
    }
}
