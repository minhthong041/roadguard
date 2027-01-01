// Các hằng số thời gian
#pragma once
#include <stdint.h>

constexpr uint32_t MQTT_RETRY_MS = 5000;   // thử nối lại MQTT
constexpr uint32_t WIFI_RETRY_MS = 15000;  // mất WiFi lâu hơn mức này thì gọi nối lại
constexpr uint16_t MQTT_KEEPALIVE_S = 15;  // mất điện thì broker phát Last Will sau khoảng 1,5 lần
