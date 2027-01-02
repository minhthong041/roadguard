# AI và dữ liệu

| Thư mục | Nội dung |
|---|---|
| `data/` | Dữ liệu, không đưa lên Git |
| `vibration/` | Xử lý dữ liệu rung |
| `image/` | Xử lý ảnh mặt đường |
| `tests/` | Kiểm thử bằng tín hiệu giả lập |

## Ghép ảnh với lần bấm nút ổ gà

```powershell
python image/pair_images.py data/raw/device/<tuyến>/<lượt>.csv <thư mục ảnh của lượt đó>
```

Ảnh đặt tên `esp32_<ms>.jpg` theo đồng hồ ESP32. Người đi xe bấm nút sau khi qua ổ gà, nên với mỗi lần bấm, script tìm cú xóc mạnh nhất trong 2 giây trước đó rồi chép các ảnh chụp trước cú xóc 0,2 đến 0,6 giây vào `data/processed/pairs/images`, ghi bảng ghép `<tuyến>_<lượt>.csv` và báo những lần bấm không có ảnh. Tốc độ và vị trí lấy từ lần GPS gần nhất trước cú xóc (tối đa 2 giây). Hai lần bấm cùng rơi vào một cú xóc thì tìm cú xóc rõ sau lần bấm trước, không có thì coi là bấm lặp. Lần bấm có chỗ hở dữ liệu quá 50 ms trước đó bị bỏ và báo ra. Camera nên chụp từ 3 ảnh/giây để khoảng 0,4 giây này luôn có ảnh, và ảnh mỗi lượt để riêng một thư mục.

## Xử lý dữ liệu rung

Mở PowerShell tại thư mục `source/ai`:

```powershell
python -m pip install -r requirements.txt
python vibration/make_windows.py pvs    # cắt cửa sổ, khoảng 1 phút
python vibration/split_by_run.py pvs    # chia train/val/test theo lượt chạy
python -m pytest tests
```

Với dữ liệu tự thu, đặt file của thiết bị vào `data/raw/device/<tuyến>/<lượt>.csv` rồi thay `pvs` bằng `device`. Mỗi file là một lượt chạy, cột theo mục 9.2 của tài liệu tổng quan, `label` là 0 bình thường, 1 ổ gà, 2 gờ giảm tốc, 3 đường xấu. Script cảnh báo nếu gia tốc trung bình lệch xa 9,8 m/s², thường do ghi sai đơn vị.

Các bước:

1. **Làm sạch** (`clean.py`): đưa về đúng 100 Hz, cắt đoạn ở chỗ hở quá 50 ms, lọc thông cao 0,5 Hz, bỏ lúc xe chạy dưới 5 km/h hoặc mất GPS quá 2 giây. Bộ lọc chỉ dùng mẫu quá khứ để ESP32 tính lại được y hệt.
2. **Bù trễ bấm nút** (chỉ với `device`): người đi xe bấm sau khi đã xóc, nên nhãn ổ gà và gờ được dời về cú xóc mạnh nhất trong 2 giây trước lúc bấm, kể cả khi nhãn đường xấu đang bật. Nếu trong khoảng đó có chỗ hở quá 50 ms thì bỏ lần bấm và 2 giây trước nó. Nhãn đường xấu giữ nguyên, vì vậy cột `label` phải bằng 3 trong suốt đoạn đường xấu, không chỉ một mẫu lúc bấm.
3. **Cắt cửa sổ** (`make_windows.py`): 150 mẫu, trượt 50 mẫu, 7 kênh `ax, ay, az, gx, gy, gz, speed_kmh`. Cửa sổ nhận nhãn ổ gà hoặc gờ khi chứa ít nhất nửa sự kiện (hoặc nửa cửa sổ, nếu sự kiện dài hơn), nhãn đường xấu khi ít nhất nửa cửa sổ là đường xấu. Cửa sổ có nhãn không rõ ràng bị bỏ.
4. **Chia tập** (`split_by_run.py`): gần 70/15/15 nhất mà vẫn giữ nguyên từng lượt chạy. Thêm `--by route` để giữ nguyên từng tuyến.

Đọc kết quả:

```python
data = np.load("data/processed/pvs_windows.npz")
plan = json.load(open("data/processed/pvs_split_run.json", encoding="utf-8"))
train = np.isin(data["run"], plan["train"])
X, y = data["X"][train], data["y"][train]
```

### Kết quả với PVS

Cảm biến `dashboard`, số cửa sổ:

| Tập | Lượt | `binh_thuong` | `o_ga` | `go_giam_toc` | `duong_xau` |
|---|---|---|---|---|---|
| train | 1, 3, 4, 5, 6, 8 | 5.043 | 0 | 230 | 2.569 |
| val | 2 | 973 | 0 | 41 | 609 |
| test | 7, 9 | 1.561 | 0 | 70 | 414 |

PVS không có ổ gà. Các lượt trong tập test đi cùng tuyến với lượt trong tập train, nên số đo trên tập này cao hơn so với khi gặp đường mới. PVS chỉ có 3 tuyến nên `--by route` chia mỗi tập đúng một tuyến.

## Chuẩn bị ảnh công khai

```powershell
python image/prepare_public.py    # khoảng 30 giây
```

Script gộp 3 bộ ảnh công khai thành một bộ YOLO một lớp `o_ga` tại `data/processed/images_yolo/`, có sẵn `data.yaml`. Ảnh vết nứt, vết vá và nắp cống không có ổ gà được giữ với nhãn rỗng để giảm báo nhầm.

**Ảnh ra chưa che biển số và khuôn mặt, không tải lên Roboflow khi chưa che.**

| Tập | Nguồn | Ảnh có ổ gà | Ảnh không có | Số khung |
|---|---|---|---|---|
| train | Annotated Potholes | 535 | 0 | 1.313 |
| train | RDD2022 China_MotorBike | 52 | 580 | 52 |
| train | Potholes, Cracks and Manholes | 581 | 588 | 895 |
| val | Annotated Potholes | 57 | 0 | 236 |
| val | Potholes, Cracks and Manholes | 107 | 147 | 226 |
| test | Annotated Potholes | 73 | 0 | 190 |
| test | Potholes, Cracks and Manholes | 107 | 139 | 140 |

Cách chia:

- **Annotated Potholes:** 285 ảnh 720×720 phần lớn là một loạt đường đất chụp cùng kiểu, nên đưa hết vào train, kể cả 60 ảnh thuộc tập test của tác giả. Các ảnh còn lại giữ tập test của tác giả, val lấy ngẫu nhiên từ phần train. Vì vậy số đo không so trực tiếp được với bài báo gốc. Một số ảnh có watermark của kho ảnh, không đưa vào báo cáo hay slide.
- **RDD2022:** chỉ dùng để train. Ảnh cùng một chỗ đường nằm ở các số thứ tự cách xa nhau, nên không tách sạch được; nhãn `D40` cũng có chỗ chưa chắc đúng. Mặc định bỏ 112/164 ảnh ổ gà có khung cạnh ngắn dưới 24 px, vì phần lớn là vết bong nông hoặc mẻ nhỏ; bỏ cả ảnh để chỗ hư không bị coi là nền. Dùng `--rdd-min-side 0` để giữ hết và so sánh khi huấn luyện.
- **Potholes, Cracks and Manholes:** ảnh cắt từ video nên chia theo cụm chụp liền nhau, rồi gộp các cụm có ảnh gần giống nhau vì có đoạn video được cắt ảnh hai lần. 212 ảnh không ghi giờ và 136 ảnh buổi 16/3/2025 chụp cùng những đoạn phố nên chỉ dùng để train.
- Tập train chỉ giữ 1 ảnh không có ổ gà cho mỗi ảnh có ổ gà, ưu tiên ảnh nắp cống. Đổi bằng `--empty-ratio`.

Tập test này không có ảnh chụp từ xe máy. Số đo cuối cùng phải lấy trên ảnh tự thu bằng ESP32-CAM.
