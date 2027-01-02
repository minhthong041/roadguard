// Mẫu cấu hình bí mật. Chép file này thành secrets.h rồi điền giá trị thật.
// secrets.h đã được .gitignore, KHÔNG đưa lên Git.
#pragma once

#define WIFI_SSID     "ten-wifi"          // chỉ dùng được WiFi 2,4 GHz
#define WIFI_PASSWORD "mat-khau-wifi"

#define SERVER_URL    "http://192.168.1.100:8000"  // máy chạy run_local.py --lan, không có / ở cuối

#define DEVICE_ID     "RG01"              // trùng với ESP32 trên cùng xe
#define DEVICE_TOKEN  "token-cua-RG01"    // source/server/data/RG01.token
