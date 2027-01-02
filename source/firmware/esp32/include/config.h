// Các hằng số thời gian
#pragma once
#include <stdint.h>

constexpr uint32_t MQTT_RETRY_MS = 5000;   // thử nối lại MQTT
constexpr uint32_t WIFI_RETRY_MS = 15000;  // mất WiFi lâu hơn mức này thì gọi nối lại
constexpr uint16_t MQTT_KEEPALIVE_S = 15;  // mất điện thì broker phát Last Will sau khoảng 1,5 lần

// Gửi lại "online" định kỳ: board khởi động lại nhanh thì Last Will của phiên cũ
// có thể tới sau "online" mới, làm server tưởng board đã offline
constexpr uint32_t STATUS_REPEAT_MS = 30000;

constexpr uint32_t BEAT_MOVING_MS = 1000;     // nhịp tim khi xe chạy
constexpr uint32_t BEAT_IDLE_MS = 10000;      // nhịp tim khi đứng yên
constexpr uint32_t BUTTON_DEBOUNCE_MS = 50;   // chống dội nút
constexpr float CAM_DISTANCE_M = 3.0f;        // camera nhìn đường cách xe: xe máy 3, ô tô 7
