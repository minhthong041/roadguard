# RoadGuard – Hệ thống IoT-AI phát hiện bất thường mặt đường và cảnh báo giao thông thời gian thực

> **Môn học:** IoT và ứng dụng – Đồ án cuối kỳ
> **Quy mô nhóm:** 3 thành viên
> **Phương án phần cứng:** ESP32 (chỉ huy) + ESP32-CAM (camera có bộ đệm vòng)
> **Phiên bản:** 2.7 – hỗ trợ cả xe máy và ô tô (mục 4.4)

### Các quyết định đã chốt

| Quyết định | Nội dung |
|---|---|
| **Backend** | **FastAPI** (Python) + **PostgreSQL**; bỏ Node-RED, InfluxDB, PostGIS. Haversine tính trong Python. Broker MQTT: **Mosquitto** khi chạy trên laptop, **HiveMQ Cloud** khi lên cloud |
| **Triển khai** | Đến tuần 5 chạy trên **laptop**; từ tuần 6 chuyển lên cloud: **Railway + Roboflow + HiveMQ Cloud + Supabase** (mục 8.1). Laptop giữ làm dự phòng |
| **Loại xe** | Hỗ trợ **xe máy và ô tô**, dùng chung bản đồ và cảnh báo. Thiết bị thật làm và đo trên **xe máy trước**; phần ô tô hiện mới chạy bằng xe ảo (mục 4.4) |
| **Ghép ảnh với sự kiện** | Khi chạy thật: ESP32 gửi **độ trễ tương đối** ("lấy ảnh cách đây 0,71–1,11 s"), ESP32-CAM tự trích từ bộ đệm vòng theo đồng hồ của chính nó. Khi thu dữ liệu: dùng **mốc thời gian chung định kỳ** |
| **Chiến lược tiến độ** | **Chắc MVP trước:** tuần 5 phải chạy thông ESP32 + TinyML → MQTT → Server → Bản đồ + Cảnh báo. Tuần 6–7 tích hợp ESP32-CAM (bộ đệm vòng + AI ảnh + fusion). Camera vẫn **ghi ảnh từ tuần 2–3** để có dataset |

---

## Mục lục

1. [Tổng quan ý tưởng](#1-tổng-quan-ý-tưởng)
2. [Mục tiêu dự án](#2-mục-tiêu-dự-án)
3. [Kiến trúc hệ thống](#3-kiến-trúc-hệ-thống)
4. [Phần cứng](#4-phần-cứng)
5. [Cách hoạt động của thiết bị](#5-cách-hoạt-động-của-thiết-bị)
6. [Nguyên lý kỹ thuật](#6-nguyên-lý-kỹ-thuật)
7. [Phần AI](#7-phần-ai)
8. [Phần mềm và Server](#8-phần-mềm-và-server)
9. [Dataset](#9-dataset)
10. [Xử lý sự cố và độ tin cậy](#10-xử-lý-sự-cố-và-độ-tin-cậy)
11. [Chức năng theo mức độ](#11-chức-năng-theo-mức-độ)
12. [Phân công nhóm](#12-phân-công-nhóm)
13. [Lộ trình thực hiện](#13-lộ-trình-thực-hiện)
14. [Kịch bản demo](#14-kịch-bản-demo)
15. [Chỉ số đánh giá](#15-chỉ-số-đánh-giá)
16. [Rủi ro và cách khắc phục](#16-rủi-ro-và-cách-khắc-phục)
17. [Câu hỏi vấn đáp thường gặp](#17-câu-hỏi-vấn-đáp-thường-gặp)
18. [Hạn chế và hướng phát triển](#18-hạn-chế-và-hướng-phát-triển)

---

## 1. Tổng quan ý tưởng

**RoadGuard** là thiết bị IoT gắn trên xe máy hoặc ô tô, có nhiệm vụ:

- **Cảm nhận** rung động, vị trí và tốc độ của xe.
- **Tự nhận biết** ổ gà, gờ giảm tốc, đường xấu bằng AI chạy ngay trên ESP32.
- **Xác nhận bằng hình ảnh:** ESP32-CAM luôn giữ sẵn ảnh khoảng 3 giây gần nhất (như camera hành trình); khi có sự kiện, gửi ảnh **chụp trước lúc va chạm** lên server cho AI nhận diện ảnh kiểm tra lại.
- **Tổng hợp** báo cáo từ nhiều xe để xác định chính xác điểm nguy hiểm.
- **Cảnh báo thời gian thực** cho xe khác đang chạy tới gần điểm nguy hiểm.

**Vòng khép kín:**

```
Cảm biến → Truyền thông → Xử lý / AI → Lưu trữ → Hiển thị → Cảnh báo ngược lại người dùng
```

**Một câu để nhớ:**

> **Rung động phát hiện, ảnh xác nhận, nhiều xe tổng hợp, xe đến gần được cảnh báo.**

---

## 2. Mục tiêu dự án

| Mục tiêu | Mô tả |
|---|---|
| Phát hiện | Phân loại 4 trạng thái: bình thường, ổ gà, gờ giảm tốc, đường xấu |
| Xác nhận | Kết hợp rung động và hình ảnh (sensor fusion) để giảm báo nhầm |
| Định vị | Gắn tọa độ GPS cho mỗi điểm bất thường |
| Trực quan | Hiển thị điểm nguy hiểm trên bản đồ web theo thời gian thực |
| Cảnh báo | Cảnh báo xe đang tiến gần điểm nguy hiểm (buzzer, OLED, Telegram) |
| Đo đạc | Có số liệu về độ chính xác, độ trễ, băng thông, điện năng |

---

## 3. Kiến trúc hệ thống

### 3.1. Sơ đồ tổng thể

```
[THIẾT BỊ TRÊN XE]                       [SERVER]                           [NGƯỜI DÙNG]

ESP32 + MPU6050 + GPS     ──MQTT──►  Broker MQTT (HiveMQ Cloud / Mosquitto)
 (TinyML phân loại rung)                 │
        │ UART (lệnh + độ trễ tương đối) ▼
        ▼                            Backend FastAPI (Railway / laptop)
ESP32-CAM                 ──HTTP──►   ├─ Roboflow API xác nhận ảnh (cloud)  ──►  Web dashboard (bản đồ Leaflet)
 (bộ đệm vòng ~3 s,                   ├─ Fusion + gom cụm DBSCAN            ──►  Telegram bot
  gửi ảnh trước va chạm)              ├─ Geofence (Haversine trong Python)  ──►  Buzzer / OLED trên xe
                                      └─ CSDL PostgreSQL + ảnh (Supabase)
```

### 3.2. Vai trò từng thành phần

| Thành phần | Nhiệm vụ |
|---|---|
| **ESP32** | Đọc cảm biến, chạy TinyML, xác định thời điểm va chạm theo đỉnh gia tốc, gửi độ trễ tương đối cho camera, gửi sự kiện MQTT, nhận cảnh báo, điều khiển buzzer/OLED |
| **ESP32-CAM** | Chụp liên tục vào bộ đệm vòng trong RAM (không gửi); khi có lệnh thì tự trích ảnh theo độ trễ tương đối và gửi lên server |
| **Broker MQTT** (HiveMQ Cloud / Mosquitto) | Trung chuyển dữ liệu giữa thiết bị và server |
| **Backend FastAPI** | Client MQTT (aiomqtt / paho-mqtt), nhận ảnh HTTP, gọi Roboflow API ở tác vụ nền, kết hợp kết quả, gom cụm, tính vùng cảnh báo, cung cấp API cho dashboard |
| **Roboflow** | Chạy mô hình nhận diện ổ gà trên cloud, trả về hộp bao và độ tin cậy |
| **CSDL PostgreSQL + kho ảnh** (Supabase) | Lưu sự kiện, ảnh (file trong Supabase Storage, đường dẫn trong CSDL), điểm nguy hiểm, lịch sử di chuyển |
| **Dashboard** | Bản đồ, biểu đồ thời gian thực, thống kê |
| **Telegram bot / web điện thoại** | Kênh cảnh báo người lái; đóng vai "xe thứ hai" khi demo |

### 3.3. Vì sao chọn thiết kế này

- **Chia vai rõ ràng:** ESP32 lo cảm biến và quyết định; ESP32-CAM chỉ lo hình ảnh.
- **Edge AI + Cloud AI:** phân loại rung (nhẹ) trên thiết bị; nhận diện ảnh (nặng) trên cloud.
- **Một ngôn ngữ cho server:** FastAPI giúp phần gọi AI ảnh, DBSCAN, Haversine và API nằm chung trong Python.
- **Không phụ thuộc đồng hồ chung:** ghép ảnh bằng độ trễ tương đối nên hai mạch không cần khớp giờ khi chạy thật.
- **Tiết kiệm băng thông:** camera chụp vào RAM nhưng **chỉ gửi khi có sự kiện**; không gửi dữ liệu rung thô lên cloud.
- **Giải quyết bài toán "cán qua rồi mới biết":** bộ đệm vòng giữ lại ảnh lúc ổ gà còn ở phía trước xe.
- **Sensor fusion:** hai nguồn dữ liệu khác nhau cùng quyết định, giảm báo nhầm.
- **Chi phí thấp**, dễ nhân rộng.

---

## 4. Phần cứng

### 4.1. Danh sách linh kiện (giá tham khảo, cần kiểm tra lại khi mua)

| Linh kiện | Vai trò | Giá ước lượng |
|---|---|---|
| ESP32 DevKit | Vi điều khiển chính, WiFi | 100–150k |
| ESP32-CAM (OV2640, có PSRAM) | Chụp ảnh, bộ đệm vòng | 150–200k |
| Đế nạp ESP32-CAM-MB | Nạp code qua USB | 30–50k |
| MPU6050 | Gia tốc + con quay | 40–60k |
| GPS NEO-6M | Vị trí, tốc độ, hướng | 120–180k |
| Buzzer + LED | Cảnh báo tại xe | 20k |
| OLED 0.96" (I2C) | Hiển thị trạng thái | 50–70k |
| Thẻ nhớ microSD | Lưu ảnh khi thu dữ liệu / mất mạng | 50–80k |
| 3 nút bấm | Gán nhãn khi thu dữ liệu | 10k |
| Pin sạc dự phòng 5V/2A + hộp + dây | Nguồn, vỏ | 150k |
| **Dự phòng:** 1 MPU6050 | Thay thế khi hỏng | 40–60k |
| **Tổng cộng** | | **~770k – 1 triệu** |

### 4.2. Sơ đồ kết nối

```
                    ┌──────────── Nguồn 5V / 2A (pin sạc dự phòng) ────────────┐
                    │                                                           │
            ┌───────▼────────┐        UART (TX/RX)        ┌─────────▼────────┐
 MPU6050 ──►│                │◄─────────────────────────► │                  │
 (I2C)      │     ESP32      │ "CAP,EV0123,1110,710"      │    ESP32-CAM     │
 GPS ──────►│   (chỉ huy)    │  "OK,EV0123" / "FAIL"      │  (bộ đệm vòng)   │
 (UART2)    │                │                             │                  │
 Buzzer ◄───│                │                             │   microSD        │
 OLED ◄─────│                │                             │                  │
 Nút bấm ──►│                │                             │                  │
            └───────┬────────┘                             └─────────┬────────┘
                    │ MQTT                                           │ HTTP
                    └─────────────────► WiFi / 4G ◄──────────────────┘
```

| Kết nối | Giao tiếp | Ghi chú |
|---|---|---|
| ESP32 ↔ MPU6050, OLED | I2C | Dùng chung bus |
| ESP32 ↔ GPS | UART2 | |
| ESP32 ↔ ESP32-CAM | UART | Nối chéo TX–RX, **nối chung GND**; chân phía ESP32-CAM xem bảng dưới |
| ESP32 → Buzzer, LED; Nút bấm → ESP32 | GPIO | |

**Sơ đồ chân ESP32-CAM (bản AI-Thinker):**

| Chức năng | Chân | Ghi chú |
|---|---|---|
| microSD (chế độ 1-bit) | GPIO 14, 15, 2 | Chế độ 1-bit giải phóng GPIO 4, 12, 13 |
| UART nhận lệnh từ ESP32 (RX) | GPIO 13 | |
| UART gửi trả ESP32 (TX) | GPIO 1 | Tắt log debug; ESP32 chỉ xử lý dòng bắt đầu bằng `OK`, `FAIL`, `READY` |
| **Không dùng** | GPIO 4, 12, 16 | Đèn flash / ảnh hưởng lúc khởi động / PSRAM |

> Cần thử camera, microSD và UART chạy đồng thời trên mạch thật ngay tuần 1–2, trước khi đóng hộp.

### 4.3. Lưu ý lắp đặt

Phần này viết cho xe máy, ô tô xem mục 4.4.

- **Cố định cảm biến tại một vị trí duy nhất** trên khung xe (không gắn lên giỏ xe), giữ nguyên khi thu dữ liệu và khi demo.
- **Camera hướng về phía trước, chúc xuống**, nhìn mặt đường cách xe khoảng **2–4 m**.
- Nguồn ổn định (≥ 2A), tụ lọc gần ESP32-CAM vì mạch kéo dòng lớn khi chụp và phát WiFi.

### 4.4. Hỗ trợ xe máy và ô tô

Hai loại xe dùng **chung phần cứng, bản tin MQTT, máy chủ và bản đồ**: xe máy báo ổ gà thì ô tô phía sau được cảnh báo, và ngược lại. Những phần cần khác nhau:

| Phần | Xe máy | Ô tô |
|---|---|---|
| Vị trí gắn cảm biến | Khung xe | Sàn xe hoặc táp-lô, bắt chặt |
| Camera | Phía trước, nhìn cách xe 2–4 m (d = 3 m) | Sau kính lái, nắp capo che phần đường gần xe; **giả định** 5–9 m (d = 7 m), phải đo lại |
| Nguồn | Pin sạc dự phòng 5V/2A | Cổng sạc USB trên xe, 5V/2A |
| Mô hình rung | Huấn luyện bằng dữ liệu xe máy | **Mô hình riêng**, vì khối lượng và giảm xóc khác |
| Đi qua ổ gà mà không báo | Độ tin cậy nhân 0,9 | Nhân 0,95, vì ổ gà có thể nằm giữa hai vệt bánh |
| Đi qua gờ giảm tốc, đường xấu mà không báo | Nhân 0,9 | Nhân 0,9, vì cả hai loại xe đều phải đi qua |

- **Khai báo loại xe** khi đăng ký thiết bị, lưu ở cột `vehicle_type` của bảng `devices`: `python -m app.add_device RG02 car`. Bản tin MQTT không đổi.
- **Firmware** dùng chung mã nguồn; mô hình rung và khoảng cách d là cấu hình nạp theo loại xe. Mỗi xe một mã thiết bị, không chuyển thiết bị giữa hai loại xe mà giữ nguyên mã.
- **Mô phỏng cho ô tô** (với giả định 5–9 m): 5 ảnh/giây đủ ở 15–70 km/h, còn khoảng 90% ở 80 km/h. Ở 10 km/h chỉ còn khoảng 52%, vì ảnh cần lấy cũ hơn 3 giây của bộ đệm. Kết quả phụ thuộc nhiều vào khoảng nhìn thật của camera.
- **Đã có:** máy chủ, dashboard và xe ảo ô tô. **Chưa có:** dữ liệu rung, mô hình và thử nghiệm trên ô tô thật, nên chưa thể nói thiết bị đã dùng được trên ô tô.

---

## 5. Cách hoạt động của thiết bị

### Giai đoạn 1 – Khởi động (10–30 giây)

1. Hai mạch khởi động, ESP32 kết nối WiFi/4G và broker MQTT.
2. Hiệu chuẩn MPU6050 khi xe đứng yên; chờ GPS bắt sóng.
3. ESP32-CAM bật camera, bắt đầu chụp vào bộ đệm vòng (mỗi ảnh gắn thời gian theo `millis()` của chính nó), báo `READY`.
4. Khi chạy thật **không cần đồng bộ đồng hồ** giữa hai mạch (xem cơ chế độ trễ tương đối ở Giai đoạn 3).
5. OLED hiện "Sẵn sàng", ESP32 gửi trạng thái `online`.

### Giai đoạn 2 – Chạy bình thường

- **ESP32:** đọc MPU6050 **100 Hz**, GPS **1 Hz**; mỗi **0,5 giây** đưa cửa sổ **1,5 giây** vào TinyML; kết quả bình thường thì không gửi gì.
- **ESP32-CAM:** chụp khoảng **5 ảnh/giây** (VGA, JPEG), giữ **15 ảnh gần nhất (khoảng 3 giây)** trong PSRAM, ảnh cũ bị ghi đè; **không gửi đi**.
- ESP32 gửi gói "nhịp tim" (vị trí, tốc độ, hướng) lên server **mỗi 1 giây khi xe chạy trên 5 km/h**, mỗi 10 giây khi đứng yên hoặc đi rất chậm.

### Giai đoạn 3 – Phát hiện bất thường

| Bước | Thiết bị | Việc diễn ra | Thời gian ước tính |
|---|---|---|---|
| 1 | ESP32 | TinyML ra kết quả "ổ gà, độ tin cậy 0,78" (khoảng 0,5 giây sau va chạm) | 20–50 ms xử lý |
| 2 | ESP32 | Tìm **vị trí đỉnh gia tốc lớn nhất trong cửa sổ** để biết chính xác va chạm xảy ra cách đây bao lâu (ví dụ 550 ms) | vài ms |
| 3 | ESP32 | Tính khoảng ảnh cần lấy quanh tâm = độ trễ va chạm + d / v (công thức ở mục 6.3), gửi `CAP,EV0123,1110,710` qua UART (nghĩa là "lấy các ảnh chụp cách đây 1110 ms đến 710 ms") | vài ms |
| 4 | ESP32 | Gửi sự kiện qua MQTT | 100–300 ms |
| 5 | ESP32-CAM | **Tự trích 2–3 ảnh** trong khoảng đó theo đồng hồ của chính nó, gửi HTTP kèm mã `EV0123` | 0,5–2 giây |
| 6 | ESP32-CAM | Báo `OK,EV0123` hoặc `FAIL,EV0123` | vài ms |
| 7 | ESP32 | OLED hiện "Đã ghi nhận", buzzer kêu ngắn | |

- Sau mỗi sự kiện, nghỉ **2–3 giây** để tránh báo trùng.
- **Vì sao dùng độ trễ tương đối:** hai mạch có đồng hồ riêng, dễ lệch nhau. Chỉ gửi "cách đây bao lâu" thì ESP32-CAM tự tính theo đồng hồ của nó, nên không cần khớp giờ. Sai số còn lại chỉ là độ trễ UART (vài ms) và độ chính xác khi xác định đỉnh va chạm; gửi 2–3 ảnh để bù phần này.

### Giai đoạn 4 – Server xử lý

1. Lọc trùng theo cặp `device_id` + `event_id` (mục 6.4), rồi lưu sự kiện với trạng thái "chờ xác nhận".
2. Gửi 2–3 ảnh tới Roboflow API, lấy kết quả tốt nhất. Quá 5 giây không có kết quả thì coi như "không có ảnh".
3. Kết hợp theo quy tắc ở mục 6.3: ảnh có ổ gà → tăng độ tin cậy, "đã xác nhận"; không có ảnh hoặc ảnh không thấy ổ gà → giữ nguyên độ tin cậy rung, chờ thêm xe.
4. Gom với báo cáo cũ trong bán kính ~10 m, cập nhật bản đồ.

### Giai đoạn 5 – Cảnh báo

1. Server so vị trí và hướng đi của từng xe với danh sách điểm nguy hiểm.
2. Xe **đủ gần (trong bán kính R tính theo tốc độ, tối thiểu 100 m – mục 6.6)** và **đang đi về phía điểm đó** → gửi MQTT xuống topic riêng của xe.
3. Buzzer kêu ngắt quãng, OLED hiện "⚠ Ổ gà 100 m" (điểm chưa xác nhận thì ghi "Có thể có ổ gà"), Telegram gửi thông báo.
4. Xe đi qua điểm đó → tắt cảnh báo.

### Bản tin MQTT

**Topic:** `roadguard/<device_id>/event`

```json
{
  "event_id": "EV0123",
  "device_id": "RG01",
  "type": "pothole",
  "confidence": 0.78,
  "lat": 10.8471,
  "lon": 106.7865,
  "speed_kmh": 24.5,
  "heading_deg": 87,
  "impact_time": 1734800000123
}
```

| Topic | Hướng | Nội dung |
|---|---|---|
| `roadguard/<id>/status` | Thiết bị → Server | online/offline (Last Will) |
| `roadguard/<id>/heartbeat` | Thiết bị → Server | vị trí, tốc độ, hướng; 1 giây/lần khi chạy, 10 giây/lần khi đứng yên |
| `roadguard/<id>/event` | Thiết bị → Server | sự kiện bất thường |
| `roadguard/<id>/alert` | Server → Thiết bị | cảnh báo điểm nguy hiểm phía trước |

### Lập trình ESP32 bằng FreeRTOS

| Tác vụ | Nhân | Chu kỳ |
|---|---|---|
| Đọc MPU6050 | Nhân 1 | 10 ms |
| Chạy TinyML | Nhân 1 | 500 ms |
| Đọc GPS | Nhân 0 | 1 giây |
| MQTT gửi/nhận | Nhân 0 | liên tục |
| UART với ESP32-CAM | Nhân 0 | khi có sự kiện |
| OLED, buzzer | Nhân 0 | 200 ms |

---

## 6. Nguyên lý kỹ thuật

### 6.1. Cảm nhận

**MPU6050 (MEMS):** bên trong có khối vật liệu rất nhỏ treo trên "lò xo" silicon. Khi xe rung, khối này dịch chuyển làm thay đổi điện dung, chip đổi thành giá trị gia tốc. Đứng yên, trục Z đo khoảng 1 g do trọng lực; khi bánh xe rơi xuống ổ gà rồi bật lên, gia tốc thay đổi đột ngột.

**Mỗi loại bất thường có hình dạng tín hiệu riêng:**

```
Bình thường:   ~~~~~~~~~~~~~~~~~~~~~~~~~~~~      dao động nhỏ, đều
Ổ gà:          ~~~~~~~~~\/\~~~~~~~~~~~~~~~~~     tụt xuống rồi bật lên, 1 cú sốc nhọn
Gờ giảm tốc:   ~~~~~/\~~~~~/\~~~~~~~~~~~~~~~     2 cú nảy (bánh trước, bánh sau)
Đường xấu:     /\/\/\/\/\/\/\/\/\/\/\/\/\/\     rung mạnh, liên tục
```

Khoảng cách giữa 2 cú nảy của gờ giảm tốc phụ thuộc tốc độ, nên **tốc độ GPS được đưa vào mô hình**.

**GPS NEO-6M:** tính vị trí từ thời gian tín hiệu đi từ ít nhất 4 vệ tinh; cho vị trí, tốc độ, hướng đi (chuẩn NMEA, 1 Hz); sai số thường 2,5–5 m.

### 6.2. Nhận biết (Edge AI)

1. **Lọc thông cao** bỏ trọng lực và dao động chậm.
2. **Cửa sổ trượt** 1,5 giây, xét mỗi 0,5 giây, không bỏ sót cú sốc.
3. **Trích đặc trưng:** đỉnh-đỉnh, độ lệch chuẩn, RMS, năng lượng FFT, số đỉnh vượt ngưỡng, tốc độ.
4. **Phân loại:** mạng nơ-ron nhỏ trả về xác suất 4 lớp; lớp vượt ngưỡng (ví dụ 0,7) là kết quả.

Xử lý trên thiết bị giúp **chỉ gửi khi có sự kiện**, giảm băng thông hàng trăm lần và phản ứng nhanh hơn.

### 6.3. Xác nhận bằng hình ảnh – bộ đệm vòng

**Vấn đề:** TinyML cần khoảng 0,5 giây sau va chạm mới ra kết quả. Ở 30 km/h (≈ 8,3 m/s), xe đã đi thêm 4–6 m; nếu lúc đó mới chụp thì ổ gà đã ở sau xe.

**Giải pháp:** ESP32-CAM chụp liên tục vào bộ đệm vòng giống camera hành trình. Khi có sự kiện, gửi ảnh **trước thời điểm va chạm**.

```
Thời gian:    -1,2s   -1,0s   -0,8s   -0,6s   -0,4s   -0,2s    0s (va chạm)   +0,5s (AI báo)
Ảnh đệm:      [ 1 ]   [ 2 ]   [ 3 ]   [ 4 ]   [ 5 ]   [ 6 ]       💥              │
                                       └── ổ gà còn ở phía trước ──┘               ▼
                                                             Gửi ảnh 4, 5, 6 lên server
```

**Chọn ảnh chứa ổ gà:** camera nhìn mặt đường cách xe khoảng d mét, xe chạy v m/s thì ổ gà xuất hiện trong ảnh khoảng

```
t = d / v     Ví dụ: d = 3 m, v = 8,3 m/s  →  t ≈ 0,36 giây trước va chạm
```

**Công thức lệnh `CAP`** (đơn vị ms, tính ngược từ hiện tại):

```
tâm = độ trễ va chạm + d / v
từ  = tâm + 200
đến = max(tâm − 200, độ trễ va chạm)      (không lấy ảnh sau va chạm)

Ví dụ: độ trễ 550 ms, d / v = 360 ms  →  tâm = 910  →  CAP,EV0123,1110,710
```

Ở 5 ảnh/giây, khoảng 400 ms này thường chứa 2 ảnh.

**Tài nguyên:** mỗi ảnh VGA khoảng 20–40 KB, 15 ảnh tối đa khoảng 600 KB, nằm gọn trong 4 MB PSRAM. Giữ 3 giây là để đủ cho xe chạy chậm: ở 5 km/h, d = 3 m thì cần ảnh từ khoảng 2,7 giây trước.

**YOLO:** chia ảnh thành lưới, mỗi ô dự đoán có vật thể hay không, vị trí hộp bao và độ tin cậy.

**Sensor fusion:** hai nguồn bù điểm yếu cho nhau.

| | Rung động | Hình ảnh |
|---|---|---|
| Ban đêm, trời mưa | Vẫn hoạt động | Kém |
| Nhầm với vật khác | Xe xóc vì lý do khác | Nắp cống, bóng cây |

**Quy tắc kết hợp** (chỉ áp dụng cho **ổ gà**, vì mô hình ảnh không được huấn luyện để nhận gờ giảm tốc và đường xấu):

| Trường hợp | Độ tin cậy | Trạng thái |
|---|---|---|
| Ảnh có ổ gà | `rung + (1 − rung) × 0,5 × ảnh` | Đã xác nhận |
| Không có ảnh hoặc ảnh mờ | giữ nguyên `rung` | Chờ thêm xe |
| Ảnh rõ, không thấy ổ gà | giữ nguyên `rung` | Nghi ngờ, chờ thêm xe |

Ví dụ: rung 0,78 và ảnh 0,8 → 0,78 + 0,22 × 0,5 × 0,8 ≈ **0,87**.

- Có từ **2 xe khác nhau** cùng báo → chuyển thành "đã xác nhận", kể cả khi không có ảnh.
- Điểm chưa xác nhận **vẫn cảnh báo**, nhưng ghi "có thể có ổ gà"; nhờ vậy MVP chưa có camera vẫn hoạt động.
- Ảnh chỉ dùng để **tăng độ tin cậy**, không phải điều kiện bắt buộc. Hệ số 0,5 là giá trị khởi đầu, điều chỉnh theo kết quả thử nghiệm.

### 6.4. Truyền thông MQTT

- Mô hình **publish / subscribe** qua broker: thiết bị và server chỉ cần biết tên topic, thêm xe không cần sửa server.
- Bản tin nhẹ (phần đầu 2 byte), phù hợp vi điều khiển và mạng yếu.
- **QoS 1** cho sự kiện và cảnh báo: bên gửi giữ bản tin và gửi lại cho đến khi được xác nhận. ESP32 dùng `espMqttClient` vì PubSubClient chỉ gửi được QoS 0.
- **Lọc trùng:** QoS 1 có thể giao một bản tin nhiều lần, nên server đặt ràng buộc `UNIQUE (device_id, event_id)` và bỏ qua sự kiện đã có (`INSERT ... ON CONFLICT DO NOTHING`). Nhờ vậy một lần va chạm không bị đếm thành nhiều báo cáo.
- **`event_id` không được lặp lại trên cùng thiết bị:** ESP32 lưu bộ đếm vào bộ nhớ flash (NVS) để khởi động lại không đếm lại từ đầu; nếu không, sự kiện mới sẽ bị lọc nhầm là trùng.
- **Last Will** báo offline khi thiết bị mất kết nối đột ngột.
- Ảnh gửi bằng **HTTP** vì kích thước lớn.

### 6.5. Tổng hợp (trí tuệ tập thể)

- **DBSCAN** gom báo cáo trong bán kính ~10 m thành một điểm (bù sai số GPS).
- Độ tin cậy **tăng** theo số xe báo và kết quả ảnh; **giảm dần** khi nhiều xe chạy qua mà không báo nữa (ổ gà có thể đã được sửa). Với ổ gà, ô tô đi qua làm giảm ít hơn xe máy (mục 4.4).

### 6.6. Cảnh báo (geofence)

**Điều kiện 1 – Đủ gần:** khoảng cách nhỏ hơn bán kính cảnh báo, tính bằng công thức Haversine:

```
a = sin²(Δφ/2) + cos φ1 · cos φ2 · sin²(Δλ/2)
d = 2R · atan2(√a, √(1−a))         (R ≈ 6.371 km; φ: vĩ độ, λ: kinh độ)
```

**Điều kiện 2 – Đang đi về phía điểm đó:** hướng đi của xe lệch dưới 30–45° so với hướng từ xe đến điểm nguy hiểm. Ổ gà ở phía sau hoặc làn ngược chiều thì không cảnh báo.

**Bán kính theo tốc độ:**

```
R = max(100 m, v × 12 s)      (10 giây phản ứng + 2 giây bù trễ nhịp tim và mạng)
```

Công thức dùng chung cho xe máy và ô tô. Ví dụ: ở 36 km/h (10 m/s) thì R = 120 m; ô tô chạy 60 km/h thì R = 200 m. Nhịp tim gửi mỗi 1 giây nên giữa hai lần cập nhật xe chỉ đi khoảng 10 m.

---

## 7. Phần AI

### 7.1. Edge AI – Phân loại rung động trên ESP32

| Thông số | Giá trị |
|---|---|
| Đầu vào | ax, ay, az, gx, gy, gz + tốc độ |
| Cửa sổ | 1,5 giây (150 mẫu), trượt 0,5 giây |
| Số lớp | 4: `binh_thuong`, `o_ga`, `go_giam_toc`, `duong_xau` |
| Công cụ | Edge Impulse (Spectral Analysis + Neural Network) → thư viện Arduino |
| Phương án thay thế | Tự trích đặc trưng + Random Forest |

### 7.2. Cloud AI – Xác nhận ảnh trên Roboflow

| Thông số | Giá trị |
|---|---|
| Mô hình chính | Huấn luyện và chạy trên **Roboflow** (ví dụ RF-DETR Nano), gọi qua Serverless API |
| Mô hình dự phòng | **YOLOv8n** chạy trên laptop, dùng khi mất mạng hoặc hết credit |
| Dữ liệu | Dataset ổ gà công khai + ảnh tự thu bằng ESP32-CAM |
| Huấn luyện | Roboflow (mô hình chính); Google Colab 50–100 epoch (YOLOv8n) |
| Đầu vào | 2–3 ảnh trước va chạm, lấy kết quả tốt nhất |

### 7.3. Trí tuệ tập thể

DBSCAN gom cụm, độ tin cậy tăng theo số xe và kết quả ảnh, giảm dần theo thời gian.

---

## 8. Phần mềm và Server

| Thành phần | Công nghệ đề xuất |
|---|---|
| Firmware ESP32 | Arduino / ESP-IDF, FreeRTOS, `espMqttClient` (gửi được QoS 1), TinyGPS++ |
| Firmware ESP32-CAM | Arduino, esp_camera (bộ đệm vòng trong PSRAM), HTTPClient, SD_MMC (chế độ 1-bit) |
| Broker | **Mosquitto** (laptop) → **HiveMQ Cloud Serverless** (cloud, kết nối TLS cổng 8883) |
| Backend | **FastAPI** (Python): client MQTT bằng `aiomqtt` / `paho-mqtt` khởi động trong `lifespan`; endpoint nhận ảnh; **gọi AI ảnh ở background task** để không chặn xử lý nhịp tim và cảnh báo |
| AI ảnh | **Roboflow Serverless API**; dự phòng YOLOv8n trên laptop |
| Lưu ảnh | Thư mục trên laptop → **Supabase Storage** (cloud) |
| CSDL | **PostgreSQL** (không dùng PostGIS): cài trên laptop → **Supabase** (cloud). Truy vấn điểm gần: **lọc thô bằng khung vĩ độ/kinh độ** (±0,003°, khoảng 300 m) trong SQL, rồi tính Haversine trong Python |
| Gom cụm | scikit-learn DBSCAN (metric haversine) |
| Dashboard | Web + Leaflet + Chart.js |
| Cảnh báo | Telegram Bot API, web điện thoại dùng Geolocation API |
| Giả lập | Script Python tạo xe ảo gửi MQTT, phát lại tuyến GPS đã ghi |
| Bảo mật | MQTT username/password, TLS khi dùng HiveMQ Cloud; ESP32-CAM gửi ảnh kèm token thiết bị; mọi khóa API để trong biến môi trường, không đưa lên Git |

### 8.1. Triển khai cloud

```
ESP32 ──MQTT/TLS──► HiveMQ Cloud ◄──────► FastAPI (Railway) ──► Roboflow (AI ảnh)
ESP32-CAM ──HTTPS (ảnh)─────────────────►        │
                                                 ├──► Supabase (PostgreSQL + Storage)
                                                 └──► Dashboard, Telegram
```

| Dịch vụ | Vai trò | Gói miễn phí (tra cứu 12/2026, cần kiểm tra lại khi đăng ký) |
|---|---|---|
| **Railway** | Chạy FastAPI, cấp tên miền HTTPS | Dùng thử 30 ngày với 5 USD, 1 GB RAM; sau đó gói Free 0,5 GB RAM, 5 USD credit/tháng (một số trang cũ ghi 1 USD, cần xem trong tài khoản) |
| **Roboflow** | Huấn luyện và chạy AI ảnh | 10 credit/tháng, khoảng 80.000 ảnh với RF-DETR Nano; không cần thẻ |
| **HiveMQ Cloud Serverless** | Broker MQTT | 100 kết nối, 10 GB/tháng |
| **Supabase** | CSDL + lưu ảnh | 500 MB CSDL, 1 GB ảnh (khoảng 8.000 sự kiện) |

**Chi phí dự kiến:** 0đ; nếu hết credit Railway thì trả **5 USD cho một tháng gói Hobby** ở tuần 7–8.

**Lưu ý khi triển khai:**

- **Chuyển từ laptop lên cloud chủ yếu bằng cấu hình:** địa chỉ broker, chuỗi kết nối CSDL, nơi lưu ảnh và cách chạy AI ảnh đều đọc từ biến môi trường (`.env`).
- **Railway:** chỉ đăng ký khi bước vào tuần 6 để không phí thời gian dùng thử; liên kết GitHub để xác minh, vì tài khoản chưa xác minh bị giới hạn cổng mạng (có thể chặn cổng 8883).
- **Railway – credit:** dịch vụ chạy 24/7 tiêu credit liên tục; hết credit thì dịch vụ **dừng** đến chu kỳ sau. Tháng demo nên dùng gói Hobby.
- **Railway – chế độ ngủ:** gói dùng thử và Hobby không ngủ. Gói Free ngủ sau 5–10 phút **không có gói tin đi ra**; kết nối MQTT còn sống thì gói ping định kỳ giữ dịch vụ thức (theo tài liệu Railway, cần thử thực tế). Nếu mất kết nối MQTT mà không tự nối lại, dịch vụ sẽ ngủ và tin MQTT mới **không đánh thức được**. Cách phòng:
  - FastAPI có vòng lặp tự kết nối lại MQTT (`aiomqtt` không tự làm), `keepalive` 30 giây.
  - Có endpoint `/health` báo trạng thái MQTT, dùng dịch vụ giám sát gọi mỗi 5 phút.
  - ESP32-CAM gửi lại ảnh khi gặp lỗi 502, vì yêu cầu đầu tiên lúc dịch vụ vừa thức có thể lỗi.
  - Cách thử (khi đã sang gói Free): tắt thiết bị, dashboard và dịch vụ giám sát 30 phút, rồi gửi một sự kiện MQTT xem server có nhận không.
- **Supabase:** kết nối bằng chuỗi **pooler** (Railway mặc định tắt IPv6 chiều ra). Dự án miễn phí bị tạm dừng nếu ít hoạt động khoảng một tuần, nên kiểm tra trước ngày demo.
- **Roboflow:** dự án miễn phí mặc định **công khai**, phải che biển số và khuôn mặt trước khi tải ảnh lên.
- **ESP32:** kết nối TLS tốn thêm RAM, cần kiểm tra cùng TinyML ngay tuần 4 (mục 8.2).
- **Dự phòng:** toàn bộ hệ thống vẫn chạy được trên laptop (Mosquitto + PostgreSQL + YOLOv8n).

### 8.2. Kiểm tra RAM của ESP32 (TLS + TinyML)

ESP32 thường còn khoảng 280–300 KB RAM dùng được khi chưa bật WiFi. **Các số dưới đây là ước tính, cần thay bằng số đo thật:**

| Thành phần | RAM ước tính |
|---|---|
| WiFi | 50–70 KB |
| TLS (một kết nối MQTT) | 40–50 KB, cao nhất lúc bắt tay |
| TinyML (Spectral Analysis + mạng nhỏ) | 10–30 KB |
| Stack các tác vụ FreeRTOS | 25–40 KB |
| Bộ đệm MPU6050, OLED, GPS, hàng đợi MQTT | 10–20 KB |
| **Tổng** | **khoảng 135–210 KB** (còn dư khoảng 70–150 KB) |

**Rủi ro chính:** TLS cần khối RAM liền nhau khoảng 16 KB, nên bộ nhớ bị **phân mảnh** có thể làm kết nối lại thất bại dù tổng RAM còn nhiều.

**Quy tắc lập trình:**

- Chỉ mở **một** kết nối TLS trên ESP32; Telegram do server gửi.
- Cấp phát bộ đệm cố định từ đầu, hạn chế dùng `String` trong vòng lặp; không bật Bluetooth; xuất mô hình **int8** từ Edge Impulse.
- MQTT/TLS chạy ở nhân 0, MPU6050 và TinyML ở nhân 1, để lúc bắt tay TLS (khoảng 1–3 giây) không mất mẫu rung.
- Đồng bộ giờ qua NTP trước khi kết nối, vì TLS cần giờ đúng để kiểm tra chứng chỉ.

**Cách kiểm tra (tuần 4):** cho mọi tác vụ cùng chạy, kết nối HiveMQ Cloud, in ba giá trị sau mỗi 10 giây trong ít nhất 1–2 giờ và tắt/bật WiFi khoảng 10 lần.

```cpp
Serial.printf("free=%u min=%u block=%u\n",
              ESP.getFreeHeap(),      // RAM còn lại
              ESP.getMinFreeHeap(),   // mức thấp nhất từng có
              ESP.getMaxAllocHeap()); // khối liền lớn nhất
```

| Tiêu chí đạt | Ngưỡng |
|---|---|
| `min` | luôn trên 30 KB |
| `block` khi đang kết nối | trên 20 KB |
| Kết nối lại sau khi mất WiFi | thành công cả 10 lần |

**Nếu không đạt:** giảm kích thước mô hình và stack trước; phương án cuối là dùng Mosquitto trên laptop không TLS, chỉ trong mạng riêng của nhóm.

---

## 9. Dataset

### 9.1. Ba bộ dữ liệu cần có

| Bộ dữ liệu | Dùng để | Nguồn |
|---|---|---|
| **1. Rung động** | Huấn luyện TinyML | Tự thu + dataset công khai + bổ sung |
| **2. Ảnh mặt đường** | Huấn luyện AI ảnh | Dataset công khai + ảnh ESP32-CAM tự thu |
| **3. Sự kiện ghép cặp (rung + ảnh)** | Đánh giá fusion | Có sẵn từ lần thu dữ liệu |

Điểm mạnh của phương án: **thu rung động và ảnh trong cùng một lần chạy xe**.

### 9.2. Chế độ thu dữ liệu của thiết bị

- **ESP32:** ghi **toàn bộ** dữ liệu rung 100 Hz + GPS vào CSV.
- **ESP32-CAM:** lưu **tất cả** ảnh vào thẻ nhớ (2–5 ảnh/giây), tên file là thời gian chụp, ví dụ `1734800000123.jpg`.
- **Mốc thời gian chung (chỉ dùng cho chế độ thu dữ liệu):** cơ chế độ trễ tương đối không dùng được ở đây vì phải ghép file CSV với ảnh **sau khi chạy xong**. Cách làm: ESP32 gửi thời gian của mình qua UART **định kỳ mỗi 1–2 giây**, ESP32-CAM đặt tên ảnh theo thời gian ESP32 (ví dụ `esp32_1734800000123.jpg`). Phương án thay thế: mỗi lần chụp, ESP32-CAM gửi số thứ tự ảnh qua UART để ESP32 ghi vào CSV.
- **Mốc kiểm tra:** đầu mỗi lượt chạy **vỗ mạnh vào hộp thiết bị** để có một cú sốc rõ, dùng kiểm tra lại việc ghép.
- **Nút bấm gán nhãn:** nút 1 = ổ gà, nút 2 = gờ giảm tốc, nút 3 = đường xấu.

**Định dạng CSV:**

```
timestamp_ms, ax, ay, az, gx, gy, gz, speed_kmh, lat, lon, label
1734800000123, 0.02, -0.11, 9.85, 0.5, -1.2, 0.3, 24.5, 10.8471, 106.7865, 0
```

### 9.3. Đi thu dữ liệu

- 2–3 tuyến đường quanh trường, biết trước vị trí ổ gà và gờ giảm tốc.
- Nhiều lượt ở 15, 25, 35 km/h; đổi người lái; chạy cả sáng lẫn chiều.
- Cố định thiết bị **đúng vị trí dùng khi demo**.
- Chia ca: mỗi thành viên 2–3 buổi, mỗi buổi 30–45 phút.

**Ô tô (làm sau phần xe máy):** thu bộ dữ liệu riêng với cùng quy trình và số mẫu tối thiểu như mục 9.4. Người ngồi ghế phụ bấm nút, người lái không thao tác.

### 9.4. Bộ dữ liệu rung động

1. Làm sạch: bỏ đoạn < 5 km/h, dắt xe, mất GPS.
2. Lọc thông cao 0,5–1 Hz.
3. Cắt cửa sổ 1,5 giây, trượt 0,5 giây, nhãn theo nút bấm.
4. Cân bằng lớp (không chênh quá 3:1), tăng cường cho lớp thiếu.

| Lớp | Tối thiểu | Tốt |
|---|---|---|
| Bình thường | 300 | 600+ |
| Ổ gà | 150 | 300+ |
| Gờ giảm tốc | 150 | 300+ |
| Đường xấu | 150 | 300+ |

5. Chia **70 / 15 / 15 theo tuyến hoặc theo lượt chạy**, không xáo ngẫu nhiên (tránh rò rỉ dữ liệu do cửa sổ chồng lấn).
6. Huấn luyện trên Edge Impulse, xuất thư viện Arduino.

### 9.5. Các nguồn bổ sung dữ liệu rung động

| Nguồn | Cách dùng | Lưu ý |
|---|---|---|
| **Dataset công khai:** RSC-IoT, RSC (IEEE DataPort); Harnessing Smartphone Sensors (Scientific Data 2025, GitHub); PVS; RoadSens-4M | Huấn luyện trước từ tuần 1–2, sau đó tinh chỉnh bằng dữ liệu tự thu; hoặc dùng để so sánh | Phần lớn thu trên ô tô bằng điện thoại → hợp hơn cho mô hình ô tô; phải lấy mẫu lại về 100 Hz, đổi đơn vị, xoay trục; kiểm tra giấy phép và trích dẫn nguồn |
| **Điện thoại (Phyphox)** | 3 thành viên thu song song khi đi lại hằng ngày | Khác MPU6050, chỉ bổ sung; nên đo đối chiếu một đoạn với cả hai thiết bị gắn cạnh nhau |
| **Sa bàn / xe mô hình** | Tập riêng giúp mô hình nhận đúng khi demo | Không dùng làm dataset chính |
| **Dữ liệu tổng hợp** | Mô phỏng xung ổ gà, gờ giảm tốc; nâng cao dùng mô hình 1/4 xe (quarter-car) | Chỉ bổ sung cho lớp thiếu |
| **Gán nhãn bán tự động** | Ngưỡng đỉnh-đỉnh tự đánh dấu đoạn nghi ngờ, người xem lại kèm ảnh | Giảm mạnh công gán nhãn |

**Kế hoạch kết hợp:**

| Giai đoạn | Nguồn | Mục đích |
|---|---|---|
| Tuần 1–2 | Dataset công khai | Dựng pipeline, mô hình đầu tiên |
| Tuần 2–4 | Tự thu + Phyphox | Dataset chính |
| Khi thiếu mẫu | Tăng cường + tổng hợp | Cân bằng lớp |
| Trước demo | Sa bàn | Đảm bảo demo chạy đúng |

Báo cáo nên có bảng so sánh: *chỉ công khai* / *chỉ tự thu* / *kết hợp*, để thể hiện nhóm hiểu vấn đề **khác biệt miền dữ liệu (domain shift)**.

### 9.6. Bộ dữ liệu ảnh

- **Có sẵn:** dataset ổ gà trên Roboflow Universe, Kaggle (từ khóa *pothole detection*).
- **Tự thu:** ảnh ESP32-CAM cùng camera, cùng góc nhìn với lúc chạy thật.
- **Lọc nhanh:** chỉ lấy ảnh chụp **0,2–0,6 giây trước** thời điểm bấm nút "ổ gà".
- Gán nhãn hộp trên Roboflow / Label Studio; thêm ảnh không có ổ gà (đường phẳng, nắp cống, bóng cây, vũng nước).
- Mục tiêu: **150–300 ảnh tự thu** + dataset có sẵn; huấn luyện mô hình chính trên Roboflow, fine-tune YOLOv8n trên Colab làm dự phòng.

### 9.7. Bộ sự kiện ghép cặp (đánh giá fusion)

Mỗi sự kiện trong **tập test** gồm kết quả rung, ảnh trước va chạm và nhãn thật. So sánh:

| Cách quyết định | Báo đúng | Báo nhầm | Bỏ sót |
|---|---|---|---|
| Chỉ rung động | | | |
| Chỉ ảnh | | | |
| **Rung + ảnh** | | | |

### 9.8. Trình bày trong báo cáo

- Thống kê: số giờ chạy, số km, số tuyến, số mẫu mỗi lớp, số ảnh, nguồn dữ liệu.
- Biểu đồ gia tốc trục Z từng lớp đặt cạnh ảnh ESP32-CAM tương ứng.
- Bản đồ các tuyến đã thu.
- Confusion matrix TinyML, độ chính xác AI ảnh, bảng so sánh fusion và so sánh nguồn dữ liệu.
- Nhấn mạnh **recall lớp ổ gà**.

---

## 10. Xử lý sự cố và độ tin cậy

| Tình huống | Cách xử lý |
|---|---|
| Mất mạng | ESP32 lưu sự kiện vào bộ đệm; ESP32-CAM lưu ảnh vào thẻ nhớ; có mạng thì gửi bù |
| Roboflow lỗi, chậm quá 5 giây hoặc hết credit | Coi như "không có ảnh", giữ nguyên độ tin cậy rung (mục 6.3) |
| ESP32-CAM không phản hồi | Sau ~3 giây không nhận `OK` thì vẫn gửi sự kiện không ảnh; lỗi nhiều lần thì khởi động lại ESP32-CAM |
| Ảnh không rõ (đêm, mưa, nhòe) | Dựa vào rung động và báo cáo từ nhiều xe |
| GPS mất tín hiệu | Dùng vị trí cuối, đánh dấu "không chắc chắn" |
| Xe đứng yên / đi rất chậm | Tạm dừng phát hiện khi < 5 km/h |
| Thiết bị treo | Watchdog tự khởi động lại |
| Mất kết nối đột ngột | MQTT Last Will báo offline |

---

## 11. Chức năng theo mức độ

| Mức | Chức năng | Điểm dự kiến |
|---|---|---|
| **Cơ bản** | Ghép 2 mạch, đọc cảm biến, gửi ảnh, dashboard hiện điểm | 7–7,5 |
| **Khá** | TinyML 4 lớp trên ESP32, CSDL, cảnh báo thời gian thực | 8–8,5 |
| **Giỏi – Xuất sắc** | Bộ đệm vòng + AI ảnh xác nhận, **số liệu so sánh fusion**, gom cụm và độ tin cậy, đo độ trễ, xử lý mất mạng, thử tải bằng xe ảo | **9+** |

---

## 12. Phân công nhóm

| Thành viên | Phụ trách chính | Sản phẩm bàn giao |
|---|---|---|
| **A – Phần cứng & Firmware** | ESP32, ESP32-CAM (bộ đệm vòng), cảm biến, UART (độ trễ tương đối, mốc chung khi thu dữ liệu), MQTT, FreeRTOS, chế độ thu dữ liệu, đóng hộp | Thiết bị ổn định, sơ đồ mạch, firmware 2 mạch |
| **B – AI & Dữ liệu** | Dataset công khai, làm sạch, gán nhãn, Edge Impulse, Roboflow (AI ảnh), YOLOv8n dự phòng, đánh giá fusion và domain shift | Dataset, 2 mô hình, bảng số liệu |
| **C – Backend & Ứng dụng** | Mosquitto / HiveMQ Cloud, FastAPI, PostgreSQL / Supabase, triển khai Railway, dashboard, Telegram bot, geofence, script ghép CSV–ảnh, giả lập xe ảo | Web, API, bot, script giả lập |
| **Cả nhóm** | Thu dữ liệu (chia ca, Phyphox song song), báo cáo, video, tập thuyết trình | |

> Mỗi thành viên cần nắm toàn hệ thống để trả lời câu hỏi chéo khi vấn đáp.

---

## 13. Lộ trình thực hiện (khoảng 8 tuần)

**Chiến lược "chắc MVP trước":** luồng MVP là ưu tiên số một. Nếu phần camera gặp sự cố, nhóm vẫn có hệ thống hoàn chỉnh mức 8–8,5 điểm để nộp. Camera không nằm không đến tuần 6: nó **ghi ảnh từ các buổi thu dữ liệu tuần 2–3** để có dataset cho AI ảnh.

| Tuần | Luồng MVP (ưu tiên) | Luồng camera (song song) |
|---|---|---|
| 1 | Chốt kiến trúc, mua linh kiện; dựng Mosquitto, FastAPI, PostgreSQL, khung web; tải dataset rung công khai | Tải dataset ảnh công khai; thử chân ESP32-CAM (camera + microSD + UART cùng lúc) ngay khi có linh kiện |
| 2–3 | ESP32 đọc MPU6050 + GPS, MQTT; chế độ thu dữ liệu; **thu dữ liệu rung** (thiết bị + Phyphox) | ESP32-CAM **chỉ ghi ảnh vào thẻ nhớ** khi đi thu, kèm mốc thời gian chung |
| 4 | Gán nhãn, huấn luyện TinyML, nạp lên ESP32; **kiểm tra RAM khi chạy TLS + TinyML** (mục 8.2); dashboard bản đồ | B gán nhãn ảnh tự thu trên Roboflow, huấn luyện mô hình đầu tiên |
| **5** | **MỐC CỨNG:** ESP32 + TinyML → MQTT → FastAPI → PostgreSQL → Bản đồ + Cảnh báo (geofence, Telegram, buzzer) **chạy thông** | |
| 6 | **Chuyển lên cloud** (Railway, HiveMQ Cloud, Supabase); script giả lập xe ảo; xử lý mất mạng; đo đạc MVP | Bộ đệm vòng, UART độ trễ tương đối, endpoint nhận ảnh |
| 7 | Gom cụm DBSCAN, độ tin cậy; **đo đạc toàn bộ số liệu** | Gọi Roboflow API từ FastAPI, fusion, đánh giá fusion; chuẩn bị YOLOv8n dự phòng |
| 8 | Chạy thử thực tế, quay video, viết báo cáo, làm slide, tập demo | |

---

## 14. Kịch bản demo (12–15 phút)

### 14.1. Chuẩn bị

- Thiết bị đóng hộp, pin đầy + pin dự phòng, MPU6050 dự phòng.
- Server chạy trên Railway; laptop mở dashboard và cài sẵn bản server dự phòng; điện thoại (vai "xe thứ hai") mở sẵn Telegram / web cảnh báo.
- **4G riêng**, không phụ thuộc WiFi phòng học.
- **Sa bàn mini** (~1 m) có gờ giảm tốc và ổ gà.
- Video chạy thực tế (1–2 phút); script giả lập GPS và xe ảo; dashboard có sẵn dữ liệu thật.

### 14.2. Trình tự

| Thời gian | Nội dung | Người trình bày |
|---|---|---|
| 0–2 phút | Đặt vấn đề | C |
| 2–4 phút | Kiến trúc, MQTT, Edge AI, bộ đệm vòng | A |
| 4–9 phút | **Demo trực tiếp** | Cả nhóm |
| 9–11 phút | Dataset, kết quả AI, fusion | B |
| 11–12 phút | Video chạy thực tế | B |
| 12–13 phút | Hạn chế và hướng phát triển | C |
| Còn lại | Hỏi đáp | Cả nhóm |

### 14.3. Các bước demo trực tiếp

1. **Hệ thống hoạt động:** bật thiết bị, dashboard online, lắc thiết bị thấy biểu đồ thay đổi.
2. **Phát hiện:** đẩy qua mặt phẳng → gờ giảm tốc → ổ gà; OLED hiện kết quả, điểm đỏ xuất hiện trên bản đồ.
3. **Xác nhận ảnh:** dashboard hiện ảnh **chụp trước va chạm** có ổ gà và kết quả AI ảnh; giải thích cơ chế bộ đệm vòng.
4. **Cảnh báo xe khác:** xe B (điện thoại / xe ảo) tiến về điểm ổ gà → điện thoại rung, Telegram báo, buzzer kêu; đọc độ trễ đo được.
5. **Trí tuệ tập thể:** xe ảo báo thêm, độ tin cậy tăng dần.
6. **Mở rộng:** 30–50 xe ảo, server vẫn chịu tải.

### 14.4. Phương án dự phòng

| Sự cố | Cách xử lý |
|---|---|
| Mất kết nối | 4G điện thoại; phát lại dữ liệu đã ghi |
| Cảm biến hỏng | Thay MPU6050 dự phòng (đã tập, dưới 2 phút) |
| Railway / dịch vụ cloud lỗi | Chuyển sang bản server trên laptop (nạp sẵn cấu hình broker dự phòng cho ESP32) |
| Laptop cũng lỗi | Chiếu video quay lại phần demo |
| AI phân loại sai | Giải thích độ chính xác và vai trò fusion, nhiều xe xác nhận |

---

## 15. Chỉ số đánh giá

| Nhóm chỉ số | Chỉ số | Cách đo |
|---|---|---|
| AI rung động | Accuracy, precision, recall từng lớp, confusion matrix | Tập test chia theo tuyến |
| AI ảnh | Precision, recall, mAP@0.5 | Tập test ảnh |
| Fusion | Tỉ lệ báo nhầm, bỏ sót: chỉ rung / chỉ ảnh / kết hợp | Bộ sự kiện ghép cặp |
| Nguồn dữ liệu | Accuracy khi dùng dữ liệu công khai / tự thu / kết hợp | Cùng tập test tự thu |
| Bộ đệm vòng | Tỉ lệ sự kiện có ảnh thấy được ổ gà | Đếm trên tập sự kiện |
| Độ trễ | Va chạm → AI báo → MQTT → server → cảnh báo xe khác | Timestamp từng chặng |
| Băng thông | Dung lượng mỗi sự kiện, mỗi ảnh, mỗi phút | Log server |
| Năng lượng | Dòng tiêu thụ khi chờ / khi gửi; thời gian chạy bằng pin | Đồng hồ đo USB |
| Mở rộng | Số xe ảo đồng thời server chịu được | Script giả lập |

> Nhấn mạnh **recall lớp ổ gà**: bỏ sót nguy hiểm hơn báo nhầm.

---

## 16. Rủi ro và cách khắc phục

| Rủi ro | Cách khắc phục |
|---|---|
| Chụp sau khi cán qua, ảnh không có ổ gà | **Bộ đệm vòng**, gửi ảnh trước va chạm; camera hướng về phía trước 2–4 m |
| Lệch đồng hồ giữa 2 mạch | Chạy thật: dùng **độ trễ tương đối**, không cần khớp giờ. Thu dữ liệu: mốc thời gian chung định kỳ 1–2 giây + mốc vỗ tay. Gửi 2–3 ảnh để bù sai lệch |
| Không biết chính xác thời điểm va chạm | Xác định theo vị trí đỉnh gia tốc lớn nhất trong cửa sổ |
| ESP32 thiếu hoặc phân mảnh RAM khi chạy TLS + TinyML | Một kết nối TLS, bộ đệm cố định, mô hình int8; kiểm tra từ tuần 4 theo mục 8.2 |
| Gọi AI ảnh làm server chậm | Gọi Roboflow ở background task, giới hạn chờ 5 giây |
| Gói miễn phí cloud thay đổi hoặc hết credit | Theo dõi mức dùng, trả 5 USD một tháng Railway Hobby khi cần; giữ bản chạy trên laptop |
| Lộ biển số, khuôn mặt trên Roboflow công khai | Che trước khi tải ảnh lên |
| Phần camera trễ tiến độ | Chiến lược "chắc MVP trước": tuần 5 đã có hệ thống hoàn chỉnh không cần camera |
| ESP32-CAM nóng, tốn điện do chụp liên tục | Độ phân giải VGA, ~5 ảnh/giây, không bật gửi WiFi khi không có sự kiện, vỏ hộp thoáng |
| ESP32-CAM khởi động lại khi gửi | Nguồn 5V ≥ 2A, tụ lọc, nối chung GND |
| Ảnh nhòe khi xe rung | Gắn camera chắc, chỉnh thông số phơi sáng |
| Nạp code ESP32-CAM khó | Đế nạp ESP32-CAM-MB |
| Xung đột chân ESP32-CAM (UART, microSD, đèn flash) | microSD chế độ 1-bit, UART dùng GPIO 13 / GPIO 1 (mục 4.2); thử sớm tuần 1–2 |
| Rung động cơ gây nhiễu | Lọc thông cao, chỉ xét khi > 5 km/h |
| Mô hình xe máy dùng cho ô tô bị sai | Mỗi loại xe một mô hình; chưa có dữ liệu ô tô thì chỉ demo ô tô bằng xe ảo |
| Tốc độ khác nhau làm sai tín hiệu | Đưa tốc độ vào đặc trưng |
| Dữ liệu công khai khác môi trường | Lấy mẫu lại, xoay trục, chỉ dùng huấn luyện trước rồi tinh chỉnh |
| GPS không bắt sóng trong phòng | Chế độ giả lập GPS |
| WiFi ngoài đường | 4G điện thoại, lưu đệm khi mất mạng |
| Thu dữ liệu chậm (1 bộ thiết bị) | Dataset công khai từ tuần 1, Phyphox song song, gán nhãn bán tự động |
| Hỏng thiết bị trước demo | Linh kiện dự phòng, video demo dự phòng |

---

## 17. Câu hỏi vấn đáp thường gặp

1. Vì sao chọn MQTT mà không dùng HTTP? QoS mức mấy, tại sao?
2. Vì sao xử lý AI trên thiết bị mà không gửi hết lên cloud?
3. Vì sao dùng 2 mạch mà không dùng 1 ESP32-CAM làm tất cả?
4. **Xe đã cán qua ổ gà rồi thì làm sao chụp được ổ gà?** (Trả lời: bộ đệm vòng như dashcam, gửi ảnh trước va chạm.)
5. Hai mạch có đồng hồ riêng, làm sao ghép đúng ảnh với sự kiện? (Trả lời: ESP32 gửi độ trễ tương đối, ESP32-CAM tự trích ảnh theo đồng hồ của nó; khi thu dữ liệu thì dùng mốc thời gian chung định kỳ.)
6. Vì sao chọn FastAPI + PostgreSQL mà không dùng PostGIS? Nếu số điểm tăng lên rất nhiều thì sao?
7. Rung động cơ, tốc độ khác nhau có làm mô hình nhầm không?
8. Dataset lấy từ đâu, bao nhiêu mẫu, gán nhãn thế nào? Dữ liệu công khai thu trên ô tô thì dùng cho xe máy được không?
9. Chia train/test thế nào để tránh rò rỉ dữ liệu?
10. Fusion cải thiện bao nhiêu so với chỉ dùng rung động?
11. Mất mạng giữa đường thì dữ liệu đi đâu?
12. Bảo mật thế nào? Người khác gửi dữ liệu giả lên broker được không?
13. Chi phí một thiết bị bao nhiêu? Triển khai 1.000 xe thì sao?
14. **Thiết bị dùng được cho ô tô không?** (Trả lời: máy chủ và cảnh báo đã hỗ trợ và chạy được với ô tô ảo; muốn dùng trên ô tô thật thì cần đo lại góc camera, thu dữ liệu và huấn luyện mô hình rung riêng.)

---

## 18. Hạn chế và hướng phát triển

**Hạn chế:**

- Camera kém khi ban đêm, trời mưa, đường ngập.
- Chỉ phát hiện bất thường trên đường xe đã đi qua.
- ESP32-CAM không đủ mạnh để chạy AI ảnh tại chỗ; chụp liên tục làm tăng điện năng.
- Chưa thử trên ô tô thật; phần ô tô mới có ở máy chủ, dashboard và xe ảo.
- Dataset tự thu còn nhỏ, phạm vi hẹp; dữ liệu công khai khác môi trường xe máy Việt Nam.

**Hướng phát triển:**

- Truyền thông **LoRa / NB-IoT** cho vùng phủ rộng, tiết kiệm điện.
- Nâng cấp **ESP32-S3** hoặc thiết bị có NPU để chạy AI ảnh ngay trên xe.
- Thêm cảm biến khoảng cách (ToF/LiDAR) để **đo độ sâu ổ gà**.
- Tích hợp vào ứng dụng bản đồ, chia sẻ dữ liệu cho **cơ quan quản lý đường bộ**.
- Triển khai trên xe công nghệ, xe buýt để thu dữ liệu quy mô lớn.

---

*Tài liệu tổng quan ý tưởng dự án RoadGuard – Đồ án môn IoT và ứng dụng (phiên bản 2.7).*
