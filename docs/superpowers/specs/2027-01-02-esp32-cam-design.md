# ESP32-CAM gửi ảnh theo sự kiện (việc 24)

## Mục đích
Khi có ổ gà, server nhận được 1-3 ảnh chụp trước cú xóc, đúng sự kiện, để AI ảnh xác nhận.

## Phạm vi (Thủy chọn ngày 02/01/2027)
- Làm: camera, bộ đệm vòng, UART, gửi ảnh, lưu và gửi lại từ thẻ SD, ESP32 gửi `CAP`.
- Không làm: chế độ thu dữ liệu (ghi mọi ảnh kèm giờ ESP32, thuộc việc 12), HTTPS (việc 26), TinyML.

## Các cách đã cân nhắc
1. Làm trọn phần CAM: thử được cả đường từ nút bấm tới dashboard, nhiều code, cần báo Thông. **Đã chọn.**
2. Chỉ phần gửi ảnh: đúng phạm vi, nhưng không thử thật được khi chưa có camera.
3. Chờ Thông: không viết trùng, nhưng chậm.

## Giao thức UART (115200, mỗi dòng kết thúc `\n`)
- ESP32 → CAM: `CAP,EV0123,1110,710` (lấy ảnh chụp cách đây 1110 ms đến 710 ms).
- CAM → ESP32: `READY`, `OK,EV0123`, `FAIL,EV0123`. Dòng khác (log bắt đầu bằng `#`) bị bỏ qua.

## Quy tắc
- VGA JPEG, 5 ảnh/giây, giữ 15 ảnh trong PSRAM. Gửi tối đa 3 ảnh trong khoảng yêu cầu.
- `POST /api/events/<id>/images`: 2xx là xong; 401, 408, 409, 425, 429, 5xx, mất mạng thì gửi lại; 4xx khác thì bỏ.
- Thử 3 lần (cách 1 s, 3 s), chưa được thì lưu thẻ `/queue/<id>/` (tối đa 50 sự kiện), báo `FAIL`, gửi lại mỗi 10 s.
- Không có thẻ nhớ: ảnh gửi lỗi bị mất.

## Kiểm tra
Logic thuần kiểm bằng `static_assert` (trình biên dịch ESP32); build hai dự án PlatformIO; Thông thử trên board theo `source/firmware/README.md`.
