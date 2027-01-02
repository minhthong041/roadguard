# Firmware MQTT (việc 11) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ESP32 hiện online trên dashboard, gửi sự kiện thử, nhận cảnh báo, rút điện hiện offline.

**Architecture:** `mqtt_link` lo WiFi và MQTT; `main.cpp` chỉ để thử (nút BOOT, lệnh Serial, xe giả). Server không đổi.

**Tech Stack:** PlatformIO, Arduino (esp32dev), `bertmelis/espMqttClient@^1.7`, `bblanchon/ArduinoJson@^7`.

**Spec:** `docs/superpowers/specs/2027-01-01-firmware-mqtt-design.md`

## Global Constraints

- Topic `roadguard/<DEVICE_ID>/{status,heartbeat,event,alert}`; payload `status` là chuỗi `online` / `offline`.
- QoS: `event`, `alert`, `status` = 1; `heartbeat` = 0. Keepalive 15 s.
- Mật khẩu chỉ ở `include/secrets.h` (đã ignore). Repo công khai.
- Không đụng `source/server`, `esp32_cam`, và các file cảm biến / TinyML còn trống.
- Không có framework test trên máy: mỗi task kiểm bằng build và quan sát trên server.

## Review Focus

- WiFi hoặc server tắt rồi bật lại: tự nối lại và gửi lại `online` (Task 2, bước 3).
- Sai mật khẩu MQTT: Serial in lý do bị từ chối, không treo (Task 1, bước 3).
- Chưa lấy được giờ NTP: bấm nút thì báo "chưa có giờ", không gửi (Task 2).
- Giữ hoặc dội nút BOOT: một lần bấm chỉ một sự kiện (Task 2).
- Khởi động lại board: `event_id` không lặp (Task 2, bước 3).

---

### Task 1: Nối WiFi/MQTT, online và offline

**Files:**
- Create nội dung: `source/firmware/esp32/platformio.ini`, `include/secrets.example.h`, `include/pins.h`, `include/config.h`, `src/mqtt_link.h`, `src/mqtt_link.cpp`, `src/main.cpp` (đều trong `source/firmware/esp32/`)
- Local, không commit: `include/secrets.h`

**Interfaces (Produces):**
- `secrets.h`: `WIFI_SSID`, `WIFI_PASSWORD`, `MQTT_HOST`, `MQTT_PORT` (1883), `MQTT_USER`, `MQTT_PASSWORD`, `DEVICE_ID` ("RG01")
- `pins.h`: `PIN_BUTTON = 0`, `PIN_LED = 2`
- `mqtt_link.h`:
  - `using AlertHandler = void (*)(const char* json, size_t len);`
  - `void mqttBegin(AlertHandler onAlert);`
  - `void mqttLoop();` (không chặn; tự nối lại mỗi 5 s)
  - `bool mqttConnected();`
  - `bool mqttPublish(const char* kind, const char* payload, uint8_t qos);`

- [ ] **Step 1:** Cài PlatformIO: `python -m pip install --user platformio`; `python -m platformio --version` in ra phiên bản.
- [ ] **Step 2:** Viết các file trên. Last Will `status` = `offline`; khi nối được thì subscribe `alert` và gửi `online`. Build: `python -m platformio run -d source/firmware/esp32` → `SUCCESS`.
- [ ] **Step 3:** Có board: chạy `run_local.py --lan`, điền `secrets.h`, `python -m platformio run -d source/firmware/esp32 -t upload`. Dashboard thấy RG01 online; rút điện → offline trong 30 s. Đặt sai mật khẩu → Serial in lý do.
- [ ] **Step 4:** `git status` không có `secrets.h`; commit "Firmware ESP32: WiFi, MQTT, online/offline (việc 11)".

### Task 2: Nhịp tim, sự kiện thử, cảnh báo

**Files:**
- Modify: `source/firmware/esp32/src/main.cpp`
- Create nội dung: `source/firmware/README.md` (cách điền `secrets.h`, nạp, lệnh Serial)

**Interfaces (Consumes):** các hàm của Task 1.

**Giá trị chốt:**
- Heartbeat: `{lat, lon, speed_kmh, heading_deg, sent_at}`; 1 s khi chạy, 10 s khi đứng.
- Event: `{event_id, device_id, type:"pothole", confidence:0.8, lat, lon, speed_kmh, heading_deg, impact_time}`; `event_id` = `EV%04u`, đếm trong NVS (`roadguard`/`evt`), tăng trước khi gửi; `impact_time` = epoch ms từ NTP.
- Vị trí mặc định 10.8471, 106.7865.
- Serial 115200: `go <lat> <lon>` đặt xe cách đích 200 m về phía nam, hướng 0°, 20 km/h, chạy quá đích 50 m thì dừng; `stop` dừng. Dòng khác → in hướng dẫn.
- Alert: in `message`; `action=warn` nháy LED, `action=clear` tắt.

- [ ] **Step 1:** Viết phần trên; build → `SUCCESS`.
- [ ] **Step 2:** Có board: bấm BOOT một lần → một sự kiện mới trên dashboard. Đợi hơn 30 s (server không cảnh báo xe vừa báo), gõ `go <tọa độ điểm đó>` → Serial in cảnh báo, LED nháy, đi qua thì tắt.
- [ ] **Step 3:** Khởi động lại board, bấm nút → `event_id` lớn hơn lần trước. Tắt server rồi bật lại → RG01 tự online.
- [ ] **Step 4:** Commit "Firmware ESP32: nhịp tim, sự kiện thử, cảnh báo (việc 11)".
