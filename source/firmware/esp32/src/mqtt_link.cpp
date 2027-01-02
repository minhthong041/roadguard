#include "mqtt_link.h"

#include <Arduino.h>
#include <WiFi.h>
#include <espMqttClient.h>

#include "config.h"
#include "secrets.h"

#define TOPIC_PREFIX "roadguard/" DEVICE_ID "/"

namespace {

// Thư viện chạy tác vụ riêng, nên nối TCP tới máy chủ không làm đứng loop()
espMqttClient client;
AlertHandler alertHandler = nullptr;

uint32_t lastMqttTry = 0;
uint32_t lastWifiOk = 0;
uint32_t lastOnline = 0;  // mốc gửi "online" gần nhất
bool wifiWasUp = false;

char alertBuf[1024];

void publishOnline() {
    client.publish(TOPIC_PREFIX "status", 1, false, "online");
}

void onConnect(bool /*sessionPresent*/) {
    Serial.println("MQTT: đã kết nối");
    client.subscribe(TOPIC_PREFIX "alert", 1);
    publishOnline();
}

void onDisconnect(espMqttClientTypes::DisconnectReason reason) {
    Serial.printf("MQTT: mất kết nối hoặc bị từ chối: %s\n",
                  espMqttClientTypes::disconnectReasonToString(reason));
}

// Bản tin dài có thể đến thành nhiều mảnh, ghép lại rồi mới gọi handler
void onMessage(const espMqttClientTypes::MessageProperties& /*props*/, const char* /*topic*/,
               const uint8_t* payload, size_t len, size_t index, size_t total) {
    if (total >= sizeof(alertBuf)) {
        if (index == 0) Serial.printf("MQTT: bỏ qua cảnh báo quá dài (%u byte)\n", (unsigned)total);
        return;
    }
    memcpy(alertBuf + index, payload, len);
    if (index + len < total) return;
    alertBuf[total] = '\0';
    if (alertHandler) alertHandler(alertBuf, total);
}

}  // namespace

void mqttBegin(AlertHandler onAlert) {
    alertHandler = onAlert;

    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    lastWifiOk = millis();
    Serial.printf("WiFi: đang nối tới %s\n", WIFI_SSID);

    client.setServer(MQTT_HOST, MQTT_PORT);
    client.setCredentials(MQTT_USER, MQTT_PASSWORD);
    client.setClientId(DEVICE_ID);
    client.setKeepAlive(MQTT_KEEPALIVE_S);
    client.setWill(TOPIC_PREFIX "status", 1, false, "offline");
    client.onConnect(onConnect);
    client.onDisconnect(onDisconnect);
    client.onMessage(onMessage);
}

void mqttLoop() {
    const uint32_t now = millis();

    if (WiFi.status() != WL_CONNECTED) {
        if (wifiWasUp) Serial.println("WiFi: mất kết nối");
        wifiWasUp = false;
        if (now - lastWifiOk >= WIFI_RETRY_MS) {
            lastWifiOk = now;
            Serial.println("WiFi: chưa nối được, thử lại");
            WiFi.disconnect();
            WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
        }
        return;
    }

    lastWifiOk = now;
    if (!wifiWasUp) {
        wifiWasUp = true;
        Serial.printf("WiFi: đã nối, IP %s\n", WiFi.localIP().toString().c_str());
        lastMqttTry = now - MQTT_RETRY_MS;  // nối MQTT ngay
    }

    if (client.disconnected() && now - lastMqttTry >= MQTT_RETRY_MS) {
        lastMqttTry = now;
        Serial.printf("MQTT: đang nối tới %s:%d\n", MQTT_HOST, MQTT_PORT);
        client.connect();
    }

    if (!client.connected()) {
        lastOnline = now;
    } else if (now - lastOnline >= STATUS_REPEAT_MS) {
        lastOnline = now;
        publishOnline();
    }
}

bool mqttConnected() {
    return WiFi.status() == WL_CONNECTED && client.connected();
}

bool mqttPublish(const char* kind, const char* payload, uint8_t qos) {
    if (!mqttConnected()) return false;
    char topic[64];
    snprintf(topic, sizeof(topic), TOPIC_PREFIX "%s", kind);
    return client.publish(topic, qos, false, payload) != 0;
}
