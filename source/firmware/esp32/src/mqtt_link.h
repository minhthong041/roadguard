// Kết nối WiFi + MQTT. Topic: roadguard/<DEVICE_ID>/<kind>
#pragma once
#include <stddef.h>
#include <stdint.h>

// json kết thúc bằng '\0'. Hàm được gọi từ tác vụ MQTT (không phải loop()),
// nên xử lý ngắn và chép dữ liệu ra nếu cần dùng sau.
using AlertHandler = void (*)(const char* json, size_t len);

void mqttBegin(AlertHandler onAlert);
void mqttLoop();  // gọi liên tục trong loop(), không chặn; tự nối lại
bool mqttConnected();
bool mqttPublish(const char* kind, const char* payload, uint8_t qos);  // false nếu chưa nối
