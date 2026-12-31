# Dữ liệu

Dữ liệu nằm trong `raw/` và `processed/`, không đưa lên Git. Tải lại bộ công khai (khoảng 680 MB) bằng lệnh:

```powershell
python source/ai/data/download_public.py
```

Thêm `--list` để chỉ xem danh sách, `--only pvs` hoặc `--only potholes` để tải một bộ.

## Nguồn và giấy phép

Tải ngày 31/12/2026. Giấy phép ghi theo trang Kaggle của từng bộ.

| Bộ | Thư mục | Nguồn | Giấy phép |
|---|---|---|---|
| Rung: PVS – Passive Vehicular Sensors | `raw/pvs/` | [Kaggle, jefmenegazzo](https://www.kaggle.com/datasets/jefmenegazzo/pvs-passive-vehicular-sensors-datasets) | CC BY-NC-ND 4.0 |
| Ảnh: Annotated Potholes | `raw/potholes/` | [Kaggle, chitholian](https://www.kaggle.com/datasets/chitholian/annotated-potholes-dataset) | Open Database License (ODbL) |

PVS không cho dùng thương mại và không cho chia sẻ bản đã chỉnh sửa. Không đưa dữ liệu PVS, kể cả bản đã cắt cửa sổ, lên Git hay dự án Edge Impulse công khai.

Trích dẫn PVS trong báo cáo:

> J. Menegazzo and A. von Wangenheim, "Multi-Contextual and Multi-Aspect Analysis for Road Surface Type Classification Through Inertial Sensors and Deep Learning," 2020 X Brazilian Symposium on Computing Systems Engineering (SBESC), 2020, pp. 1-8, doi: 10.1109/SBESC51047.2020.9277846.

## Bộ rung PVS

Thu trên 3 ô tô bằng cảm biến MPU-9250, 100 Hz. Có 9 lượt chạy, tổng 1.080.905 mẫu (khoảng 3 giờ), không có khoảng hở quá 0,05 giây. Mỗi lượt `PVS 1` đến `PVS 9` có hai file cùng số dòng, ghép theo thứ tự dòng:

- `dataset_gps_mpu_left.csv`: gia tốc (m/s²), tốc độ quay (độ/giây), vị trí, `speed` tính bằng **m/s**. Cảm biến đặt ở 3 chỗ: `dashboard`, `above_suspension`, `below_suspension`.
- `dataset_labels.csv`: nhãn 0/1 cho từng mẫu.

| Lớp của RoadGuard | Nhãn PVS có thể dùng | Có trong bộ |
|---|---|---|
| `go_giam_toc` | `speed_bump_asphalt`, `speed_bump_cobblestone` | 60 lần đi qua gờ, 17.109 mẫu |
| `duong_xau` | `bad_road_left` | 193.174 mẫu |
| `binh_thuong` | `good_road_left` và `no_speed_bump` | 457.369 mẫu `good_road_left`, chưa trừ đoạn có gờ |
| `o_ga` | không có | phải tự thu |

Lưu ý khi dùng:

- Ba xe chạy lại cùng ba tuyến: lượt 1, 4, 7 là tuyến 1; lượt 2, 5, 8 là tuyến 2; lượt 3, 6, 9 là tuyến 3. Muốn thử trên tuyến chưa gặp thì để cả nhóm ba lượt đó vào tập test.
- Tuyến 3 chỉ có 2 gờ mỗi lượt, nên không đủ làm tập test cho lớp gờ giảm tốc.
- Dữ liệu ô tô khác xe máy. Dùng để dựng và chạy thử code, không thay cho dữ liệu tự thu.

## Bộ ảnh Annotated Potholes

665 ảnh JPG trong `annotated-images/`, mỗi ảnh một file XML (Pascal VOC), tổng 1.740 khung, một lớp `pothole`. `splits.json` chia sẵn 532 ảnh train và 133 ảnh test.

- Mọi ảnh đều có ổ gà, nên cần thêm ảnh đường không có ổ gà khi huấn luyện.
- `img-415.xml` có 1 khung lỗi rộng 0 pixel, cần bỏ khung này khi đổi sang định dạng YOLO.
- Che biển số và khuôn mặt trước khi tải lên Roboflow.
