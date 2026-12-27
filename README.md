# RoadGuard

Hệ thống IoT-AI phát hiện bất thường mặt đường và cảnh báo giao thông theo thời gian thực. Thiết bị gắn trên xe máy hoặc ô tô nhận ra ổ gà, gờ giảm tốc và đường xấu qua rung động, dùng ảnh để xác nhận ổ gà, rồi máy chủ cảnh báo các xe đang đi tới.

Đồ án cuối kỳ môn IoT và ứng dụng.

## Tình trạng

Cập nhật ngày 27/12/2026.

| Phần | Tình trạng |
|---|---|
| Máy chủ, dashboard, xe ảo | Chạy được trên laptop |
| Mô phỏng thuật toán | Đã có kết quả |
| Firmware ESP32 và ESP32-CAM | Mới có khung, các file còn trống |
| Xử lý dữ liệu, huấn luyện và đánh giá AI | Mới có khung, các file còn trống |
| Telegram, trang cảnh báo trên điện thoại, triển khai cloud | Mới có khung, các file còn trống |
| Thử nghiệm trên thiết bị thật | Chưa thực hiện |

Khi chạy demo, vị trí ổ gà, kết quả rung, ảnh và kết quả AI ảnh đều là **dữ liệu giả lập**.

## Cách hoạt động

```mermaid
flowchart LR
    S[MPU6050 + GPS] --> E[ESP32]
    E -->|lệnh CAP qua UART| C[ESP32-CAM]
    E <-->|MQTT: sự kiện, nhịp tim, cảnh báo| B[Broker]
    B <--> F[Máy chủ FastAPI]
    C -->|HTTP: ảnh trước va chạm| F
    F <--> A[AI ảnh]
    F <--> D[(PostgreSQL)]
    F --> W[Dashboard]
```

1. **Phát hiện:** ESP32 phân loại rung động ngay trên xe và gửi sự kiện qua MQTT.
2. **Lấy ảnh:** ESP32-CAM luôn giữ khoảng 3 giây ảnh gần nhất, nên gửi được ảnh chụp trước lúc xe cán qua ổ gà.
3. **Tổng hợp:** máy chủ gom các báo cáo trong bán kính khoảng 10 m thành một điểm. Điểm được xác nhận khi ảnh có ổ gà hoặc khi từ 2 xe khác nhau cùng báo.
4. **Cảnh báo:** xe được cảnh báo khi đang đi về phía điểm nguy hiểm và ở trong bán kính 100 m, hoặc quãng đường đi trong 12 giây nếu dài hơn.

## Chạy thử trên laptop

Cần Python 3.12 và PostgreSQL 16 trở lên. Mở PowerShell tại thư mục gốc của dự án:

```powershell
cd source/server
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python run_local.py
```

Mở http://127.0.0.1:8000 để xem dashboard. Sau đó mở cửa sổ PowerShell thứ hai, cũng tại thư mục gốc, để chạy xe ảo:

```powershell
cd source/server
.venv\Scripts\python ..\virtual_car\xe_ao.py demo
```

Cách nối ESP32 thật, bật AI ảnh, chạy kiểm thử và thử tải nằm trong [source/README.md](source/README.md).

## Cấu trúc thư mục

```
RoadGuard/
├─ docs/                 tài liệu tổng quan
└─ source/
   ├─ firmware/
   │  ├─ common/         công thức CAP và giao thức UART dùng chung
   │  ├─ esp32/          cảm biến, TinyML, MQTT, OLED và còi
   │  ├─ esp32_cam/      bộ đệm vòng, gửi ảnh, thẻ nhớ
   │  └─ tests/          kiểm thử phần dùng chung
   ├─ ai/
   │  ├─ data/           dữ liệu thô và dữ liệu đã xử lý
   │  ├─ vibration/      xử lý dữ liệu rung
   │  ├─ image/          xử lý ảnh, huấn luyện YOLOv8n dự phòng
   │  └─ evaluation/     đánh giá mô hình và fusion
   ├─ server/            FastAPI, PostgreSQL, dashboard
   ├─ simulation/        mô phỏng thuật toán
   └─ virtual_car/       xe ảo để demo và thử tải
```

## Phân công

| Thành viên | Phụ trách | Thư mục chính |
|---|---|---|
| Cao Minh Thông (trưởng nhóm) | Phần cứng và firmware | `source/firmware` |
| Hồ A Nhật Lưu | AI và dữ liệu | `source/ai` |
| Đỗ Thị Thanh Thủy | Máy chủ và ứng dụng | `source/server`, `source/virtual_car` |

Cả nhóm cùng thu dữ liệu, viết báo cáo và chuẩn bị thuyết trình.

## Bảo mật và riêng tư

- Không đưa mật khẩu, token và khóa API lên Git. Các file `.env.example` và `secrets.example.h` chỉ chứa giá trị mẫu.
- Che biển số và khuôn mặt trước khi tải ảnh lên Roboflow, vì dự án miễn phí ở đó mặc định công khai.
- Các xe đang dùng chung một tài khoản MQTT, nên chỉ chạy trong mạng riêng của nhóm cho tới khi có phân quyền theo từng xe.

## Tài liệu

- [Tổng quan dự án](docs/RoadGuard_Tong_quan_du_an.md): thiết kế chi tiết, lộ trình và kịch bản demo
- [Hướng dẫn mã nguồn](source/README.md)

Dữ liệu bản đồ © OpenStreetMap contributors.
