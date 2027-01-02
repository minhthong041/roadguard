# Thiết kế: firmware MQTT cho ESP32 (việc 11)

**Mục tiêu:** ESP32 hiện online trên dashboard, gửi được sự kiện thử, nhận được cảnh báo, rút điện thì hiện offline.

**Không làm:** cảm biến, GPS thật, TinyML, camera, OLED, gửi lại khi mất mạng (việc 27), TLS/cloud (việc 26).

## Cách đã cân nhắc
- **PlatformIO + Arduino (chọn):** khớp cấu trúc repo, dùng `espMqttClient` (QoS 1). Mất: phải cài, build lần đầu lâu.
- Arduino IDE: dễ bấm nạp, nhưng phải sắp lại file sau này.

## Thiết kế
- `src/mqtt_link.{h,cpp}`: WiFi, MQTT, tự nối lại; `status` (Last Will `offline`, khi nối gửi `online`), `heartbeat`, `event`, nhận `alert`.
- `src/main.cpp`: chỉ để thử. Nút BOOT gửi một sự kiện ổ gà; lệnh Serial cho xe giả chạy tới một tọa độ (20 km/h, nhịp tim 1 s; đứng yên 10 s); cảnh báo thì in Serial và nháy LED.
- `impact_time` lấy từ NTP (ms); chưa có giờ thì không gửi sự kiện. `event_id` đếm và lưu NVS.
- WiFi, IP broker, tài khoản MQTT, mã thiết bị ở `include/secrets.h` (đã có trong .gitignore); mẫu ở `secrets.example.h`.

## Để người viết quyết
Tên hàm, chu kỳ thử lại, định dạng lệnh Serial.
