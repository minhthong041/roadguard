# Dữ liệu

Dữ liệu nằm trong `raw/` và `processed/`, không đưa lên Git. Tải lại các bộ công khai (khoảng 1,2 GB, giải nén xong khoảng 1,5 GB) bằng lệnh:

```powershell
python source/ai/data/download_public.py
```

Thêm `--list` để chỉ xem danh sách, `--only <tên thư mục>` để tải một bộ, ví dụ `--only roadsens4m`. Bộ đã có thì script bỏ qua.

## Nguồn và giấy phép

Hai bộ đầu tải ngày 31/12/2026, ba bộ sau ngày 01/01/2027. Giấy phép ghi theo trang nguồn của từng bộ.

| Bộ | Thư mục | Nguồn | Giấy phép |
|---|---|---|---|
| Rung: PVS – Passive Vehicular Sensors | `raw/pvs/` | [Kaggle, jefmenegazzo](https://www.kaggle.com/datasets/jefmenegazzo/pvs-passive-vehicular-sensors-datasets) | CC BY-NC-ND 4.0 |
| Ảnh: Annotated Potholes | `raw/potholes/` | [Kaggle, chitholian](https://www.kaggle.com/datasets/chitholian/annotated-potholes-dataset) | Open Database License (ODbL) |
| Rung: RoadSens-4M, phần Isolated Data | `raw/roadsens4m/` | [Figshare](https://doi.org/10.6084/m9.figshare.30341143) | **Trang nguồn không ghi** |
| Ảnh: RDD2022, phần China_MotorBike | `raw/rdd2022_china_motorbike/` | [Figshare](https://figshare.com/articles/dataset/RDD2022_-_The_multi-national_Road_Damage_Dataset_released_through_CRDDC_2022/21431547) | CC BY-SA 4.0, theo [GitHub của tác giả](https://github.com/sekilab/RoadDamageDetector) |
| Ảnh: Potholes, Cracks and Manholes | `raw/potholes_cracks_manholes/` | [Zenodo](https://doi.org/10.5281/zenodo.17834373) | CC BY 4.0 |

PVS không cho dùng thương mại và không cho chia sẻ bản đã chỉnh sửa. Không đưa dữ liệu PVS, kể cả bản đã cắt cửa sổ, lên Git hay dự án Edge Impulse công khai.

RoadSens-4M chưa rõ giấy phép: chỉ dùng nội bộ, không chia sẻ lại dữ liệu, cho đến khi hỏi được tác giả.

Trích dẫn trong báo cáo:

> J. Menegazzo and A. von Wangenheim, "Multi-Contextual and Multi-Aspect Analysis for Road Surface Type Classification Through Inertial Sensors and Deep Learning," 2020 X Brazilian Symposium on Computing Systems Engineering (SBESC), 2020, pp. 1-8, doi: 10.1109/SBESC51047.2020.9277846.
>
> A. Khandakar et al., "RoadSens-4M: A Multimodal Smartphone & Camera Dataset for Holistic Road-way Analysis," arXiv:2510.25211, 2025.
>
> D. Arya, H. Maeda, S. K. Ghosh, D. Toshniwal and Y. Sekimoto, "RDD2022: A multi-national image dataset for automatic Road Damage Detection," arXiv:2209.08538, 2022.
>
> E. Giordani, L. Arcioni, M. Gil-Martín and M. R. Marini, "Road Damage Dataset: Potholes, Cracks and Manholes," Zenodo, doi: 10.5281/zenodo.17834373.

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

## Bộ rung RoadSens-4M

Thu bằng điện thoại gắn trên kính lái ô tô, đã đưa về 100 Hz. Script chỉ tải phần Isolated Data, trong đó các đoạn ổ gà, gờ và đường thường được tách thành file riêng. Giải nén ra 393 file CSV trong `data/`.

| Lớp của RoadGuard | File | Có trong bộ (đã bỏ file trùng) |
|---|---|---|
| `o_ga` | `*isolated_potholes.csv` | 146 đoạn, 54 phiên |
| `go_giam_toc` | `*isolated_bumps.csv` | 203 đoạn, 75 phiên |
| `binh_thuong` | `* - Normal Road.csv` | 5 bản ghi, khoảng 7 phút |
| `duong_xau` | không có | |

Một đoạn là các dòng liền nhau, tách khi `seconds_elapsed` nhảy quá 0,1 giây.

Lưu ý khi dùng:

- Nhãn rộng hơn cú xóc thật: đoạn ổ gà thường dài khoảng 4 giây, dài nhất 187 giây. Phải tìm lại đỉnh xóc trước khi cắt cửa sổ 1,5 giây.
- Một số phiên có file giống hệt nhau, ví dụ 30 và 31. Bỏ bản trùng trước khi chia train/test.
- Trục thẳng đứng là `y`, không phải `z`. Cột `accelerometer_*` đã trừ trọng lực, `totalAcceleration_*` thì chưa.
- Không có cột tốc độ. `vibration/clean.py` chưa đọc được bộ này.
- Thu trên ô tô nên chỉ dùng huấn luyện trước, không thay cho dữ liệu tự thu.

## Bộ ảnh Annotated Potholes

665 ảnh JPG trong `annotated-images/`, mỗi ảnh một file XML (Pascal VOC), tổng 1.740 khung, một lớp `pothole`. `splits.json` chia sẵn 532 ảnh train và 133 ảnh test.

- Mọi ảnh đều có ổ gà, nên cần thêm ảnh đường không có ổ gà khi huấn luyện.
- `img-415.xml` có 1 khung lỗi rộng 0 pixel, cần bỏ khung này khi đổi sang định dạng YOLO.
- Che biển số và khuôn mặt trước khi tải lên Roboflow.

## Bộ ảnh RDD2022, phần China_MotorBike

Ảnh 512×512 chụp từ xe máy, nằm trong `data/China_MotorBike/`. Tập train có 1.977 ảnh kèm nhãn Pascal VOC, 500 ảnh test không có nhãn.

| Nhãn | Nghĩa | Số khung | Số ảnh |
|---|---|---|---|
| `D40` | ổ gà | 235 | 164 |
| `D00` | nứt dọc | 2.678 | 1.419 |
| `D10` | nứt ngang | 1.096 | 738 |
| `D20` | nứt mạng lưới | 641 | 486 |
| `Repair` | vết vá | 277 | 223 |

- 1.813 ảnh không có `D40`, dùng làm ảnh không có ổ gà được. Ảnh nào cũng có vết nứt hoặc vết vá, nên vẫn cần thêm ảnh đường phẳng hoàn toàn.
- Một số khung `D40` trông giống vết nứt dài. Xem lại 164 ảnh này trước khi huấn luyện.
- Nhiều ảnh chụp liên tiếp cùng một chỗ. Chia tập theo đoạn đường, không xáo ngẫu nhiên.
- Vẫn thấy biển số xe trong ảnh. Che trước khi tải lên Roboflow.

## Bộ ảnh Potholes, Cracks and Manholes

2.009 ảnh chụp ở Ý bằng camera trên ô tô và điện thoại, nằm trong `data/data/images/`, nhãn cùng tên trong `data/data/labels/`.

| Mã lớp | Nghĩa | Số khung | Số ảnh |
|---|---|---|---|
| 0 | ổ gà | 1.261 | 795 |
| 1 | vết nứt | 2.519 | 1.375 |
| 2 | nắp cống | 957 | 759 |

- 1.214 ảnh không có ổ gà, trong đó ảnh nắp cống giúp giảm báo nhầm.
- Nhãn ghi tọa độ 4 góc (`lớp x1 y1 x2 y2 x3 y3 x4 y4`), không phải `lớp x y rộng cao` của YOLO. Cần đổi trước khi dùng YOLOv8n.
- 45 khung vượt ra ngoài mép ảnh, cần cắt về khoảng 0 đến 1.
- Che biển số và khuôn mặt trước khi tải lên Roboflow.
