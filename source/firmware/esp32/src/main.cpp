// Chương trình thử kết nối: lên mạng, báo online, in cảnh báo nhận được
#include <Arduino.h>

#include "mqtt_link.h"

static void onAlert(const char* json, size_t /*len*/) {
    Serial.printf("Cảnh báo: %s\n", json);
}

void setup() {
    Serial.begin(115200);
    mqttBegin(onAlert);
}

void loop() {
    mqttLoop();
    delay(10);
}
