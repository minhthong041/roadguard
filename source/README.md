# Mã nguồn RoadGuard

| Thư mục | Nội dung |
|---|---|
| `server/` | Máy chủ FastAPI, CSDL PostgreSQL, dashboard |
| `virtual_car/` | Xe ảo gửi MQTT và ảnh giống thiết bị thật |
| `simulation/` | Mô phỏng thuật toán dùng trong báo cáo |

## Chạy trên laptop

Cần Python 3.12 và PostgreSQL 16 trở lên đã cài trên máy (chỉ dùng chương trình, không đụng tới CSDL có sẵn). Mở PowerShell tại thư mục `source/server`:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python run_local.py
```

Mở http://127.0.0.1:8000 để xem dashboard. Ở cửa sổ PowerShell thứ hai, chạy xe ảo (xe máy XE01, ô tô OTO01, xe máy XE02; khoảng 3 phút):

```powershell
.venv\Scripts\python ..\virtual_car\xe_ao.py demo
```

Lệnh `run_local.py` tự bật một PostgreSQL riêng ở cổng 55432 và một broker MQTT ở cổng 1883. Dữ liệu nằm trong `server/data/`; tắt chương trình rồi xóa thư mục này để làm lại từ đầu.

Bản đồ nền tải từ OpenStreetMap nên cần Internet. Khi mất mạng, các điểm và xe vẫn hiện nhưng không có nền.

## Nối ESP32 thật

1. Chạy `run_local.py --lan`. Tài khoản MQTT và mật khẩu dashboard nằm trong `server/data/secrets.json` (tên đăng nhập dashboard điền gì cũng được).
2. Trong lúc máy chủ chạy, cấp token cho ESP32-CAM: `.venv\Scripts\python -m app.add_device RG01`. Thiết bị gắn trên ô tô thì thêm `car`: `.venv\Scripts\python -m app.add_device RG02 car`. Không ghi loại xe thì thiết bị mới là xe máy, thiết bị cũ giữ nguyên.
3. ESP32 gửi MQTT tới địa chỉ IP của laptop, cổng 1883, theo topic và bản tin trong báo cáo (mục 2.1, Chương III). Nội dung topic `status` là chuỗi `online` hoặc `offline`.
4. ESP32-CAM gửi `POST /api/events/<event_id>/images` dạng `multipart/form-data`: trường `device_id`, 1–3 tệp `images`, header `X-Device-Token`. Gặp mã 409 thì chờ rồi gửi lại, vì ảnh đã tới trước sự kiện.

Chế độ này không mã hóa đường truyền, chỉ dùng trong mạng riêng của nhóm.

## Trang cảnh báo trên điện thoại

Mở `/driver` rồi bấm **Bắt đầu**. Điện thoại đóng vai một xe (mã `DT-…`): gửi vị trí mỗi giây, đổi màu, kêu và rung (iPhone không rung) khi tới gần điểm nguy hiểm. Nó không có cảm biến nên đi qua một điểm không làm giảm độ tin cậy. Quá 5 giây không có vị trí mới thì trang ngừng gửi và báo **Mất GPS**.

Trình duyệt chỉ cho định vị khi mở bằng **HTTPS hoặc localhost**: trên laptop dùng http://127.0.0.1:8000/driver. Mở bằng `http://<IP laptop>:8000` trên điện thoại sẽ **không** lấy được vị trí; muốn thử ngoài đường cần máy chủ có HTTPS (bản cloud).

## Bot Telegram

Máy chủ nhắn một tin khi một xe tới gần điểm nguy hiểm; cùng xe, cùng điểm thì 10 phút mới nhắn lại.

1. Trong Telegram, nhắn `@BotFather`, gõ `/newbot`, đặt tên và lấy token.
2. Thêm `"telegram_token": "..."` vào `server/data/secrets.json` (tệp này không đưa lên Git).
3. Nhắn một tin bất kỳ cho bot vừa tạo, rồi chạy trong thư mục `server`: `.venv\Scripts\python -m app.telegram` để lấy chat id.
4. Thêm `"telegram_chat_id": "..."` vào cùng tệp, rồi chạy lại `run_local.py`.

Trên cloud thì đặt biến môi trường `TELEGRAM_TOKEN` và `TELEGRAM_CHAT_ID`.

## AI ảnh

| Lựa chọn | Ý nghĩa |
|---|---|
| `--ai fake` (mặc định) | Kết quả **giả lập**, không nhận diện ảnh; dashboard có ghi rõ |
| `--ai none` | Tắt |
| `--ai roboflow` | Gọi mô hình thật, cần biến môi trường `AI_URL` và `AI_KEY` |

## Kiểm thử và thử tải

Tắt `run_local.py` trước khi thử tải, rồi chạy lại nó với `--db roadguard_tai` để không lẫn dữ liệu demo.

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python ..\virtual_car\xe_ao.py tai --xe 50 --giay 40
```

Kết quả ngày 25/12/2026, mọi chương trình cùng chạy trên một laptop:

| Số xe ảo | Thời gian | Nhịp tim gửi / lưu | Sự kiện gửi / lưu | Số cảnh báo | Trễ trung vị | Trễ p95 | Trễ lớn nhất |
|---|---|---|---|---|---|---|---|
| 50 | 40 giây | 2.008 / 2.008 | 76 / 76 | 100 | 4,6 ms | 8,0 ms | 28,4 ms |
| 100 | 30 giây | 3.006 / 3.006 | 107 / 107 | 170 | 6,3 ms | 10,1 ms | 16,1 ms |

Độ trễ tính từ lúc xe ảo gửi nhịp tim đến lúc chính xe đó nhận cảnh báo. Số này **chưa gồm** trễ WiFi/4G, broker cloud hay thiết bị thật.

## Chưa có

- Dữ liệu và mô hình rung cho ô tô thật; ô tô hiện chỉ có trong máy chủ, dashboard và xe ảo.
- Lưu ảnh lên Supabase Storage và triển khai Railway.
- Phân quyền theo từng xe trên MQTT: ai có tài khoản MQTT chung đều gửi được dữ liệu dưới tên xe khác.
- Mức tăng theo số xe (0,5) và mức giảm khi xe đi qua mà không báo (0,9; ô tô đi qua ổ gà 0,95) là giá trị khởi đầu trong `server/app/config.py`, chưa hiệu chỉnh.
