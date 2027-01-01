// Mẫu cấu hình bí mật. Chép file này thành secrets.h rồi điền giá trị thật.
// secrets.h đã được .gitignore, KHÔNG đưa lên Git.
#pragma once

#define WIFI_SSID     "ten-wifi"          // ESP32 chỉ dùng được WiFi 2,4 GHz
#define WIFI_PASSWORD "mat-khau-wifi"

#define MQTT_HOST     "192.168.1.100"     // IP LAN của máy chạy server (run_local.py --lan)
#define MQTT_PORT     1883
#define MQTT_USER     "roadguard"
#define MQTT_PASSWORD "mat-khau-mqtt"     // mật khẩu MQTT của server

#define DEVICE_ID     "RG01"
