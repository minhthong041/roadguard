# Firmware RoadGuard: thử kết nối MQTT (việc 11)

Bản này mới kiểm tra đường truyền giữa ESP32 và máy chủ, **chưa dùng cảm biến, GPS, camera, OLED**. Vị trí và vận tốc là **giả lập**. Board cần dùng: ESP32 DevKit (`esp32dev`), nút BOOT ở GPIO0, module LED ở GPIO4 (LED có sẵn trên board ở GPIO2 không nháy). Sơ đồ chân đầy đủ: `esp32/include/pins.h`.

Hướng dẫn dưới đây làm từ đầu trên Windows, dùng PowerShell. Máy tính chạy máy chủ, ESP32 kết nối tới máy tính qua WiFi.

## 1. Cần chuẩn bị

- **Git** và **Python 3.12** (bản cài từ python.org). Kiểm tra: `py -3.12 --version`.
- **PostgreSQL 16 trở lên**, cài bằng bộ cài Windows vào chỗ mặc định. Máy chủ tự bật một CSDL riêng ở cổng 55432, nên không cần mật khẩu đã đặt lúc cài và không đụng dữ liệu sẵn có.
  - Máy chủ tìm PostgreSQL theo thứ tự: biến môi trường `PG_BIN`, rồi `C:\Program Files\PostgreSQL\<phiên bản>\bin`, rồi `PATH`.
  - Nếu cài chỗ khác, trỏ `PG_BIN` tới thư mục chứa `pg_ctl.exe` trước khi chạy máy chủ: `$env:PG_BIN = "<thư mục cài>\bin"`.
- Cáp USB **truyền được dữ liệu** (cáp chỉ sạc sẽ không thấy cổng COM) và driver của chip USB trên board (thường là CP210x hoặc CH340).
- WiFi **2,4 GHz** có Internet (ESP32 không dùng được 5 GHz; Internet để lấy giờ NTP và tải bản đồ).

## 2. Lấy mã nguồn

Chưa có repo:

```powershell
git clone https://github.com/minhthong041/roadguard.git
cd roadguard
git switch main
```

Đã có repo (mở PowerShell tại thư mục gốc):

```powershell
git fetch origin
git switch main
git pull
```

Khi PR của việc 11 chưa được merge thì thay `main` bằng `thuy/firmware-mqtt`.

Từ đây, mọi lệnh đều bắt đầu từ **thư mục gốc** của repo.

## 3. Chạy máy chủ

Lần đầu:

```powershell
cd source\server
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

Mỗi lần chạy (trong `source\server`):

```powershell
.venv\Scripts\python run_local.py --lan
```

- Khi Windows hỏi tường lửa cho Python, chọn **Allow** (tích cả mạng Private và Public).
- Thấy dòng `Dashboard: http://127.0.0.1:8000` là được. Giữ nguyên cửa sổ này; dừng bằng Ctrl+C.
- Lần chạy đầu tạo file `source\server\data\secrets.json`. Mở cửa sổ PowerShell thứ hai tại thư mục gốc để xem:

  ```powershell
  Get-Content source\server\data\secrets.json
  ```

  | Trường | Dùng để |
  |---|---|
  | `mqtt_user`, `mqtt_password` | điền vào `secrets.h` của ESP32 |
  | `admin_password` | đăng nhập dashboard (tên đăng nhập gõ gì cũng được) |
  | `demo_token` | cho xe ảo, không cần ở bài thử này |

- Mở http://127.0.0.1:8000 và đăng nhập. Để trang này mở suốt lúc thử, vì danh sách cảnh báo chỉ hiện những cái đến sau khi mở trang.

File `secrets.json` chỉ nằm trên máy, không đưa lên Git, không gửi cho người khác.

## 4. Tìm IP LAN của máy tính

```powershell
ipconfig
```

Lấy dòng **IPv4 Address** của card đang dùng (`Wireless LAN adapter Wi-Fi` hoặc `Ethernet adapter`), không lấy card ảo (VirtualBox, WSL, VPN). Máy tính và ESP32 phải cùng một mạng.

Thử nhanh bằng điện thoại cùng WiFi: mở `http://<IP máy tính>:8000`, thấy hỏi đăng nhập là mạng và tường lửa ổn cho dashboard. WiFi khách hoặc WiFi trường thường chặn thiết bị nói chuyện với nhau; khi đó dùng router riêng hoặc điểm phát của điện thoại (bật 2,4 GHz).

## 5. Điền `secrets.h`

```powershell
Copy-Item source\firmware\esp32\include\secrets.example.h source\firmware\esp32\include\secrets.h
notepad source\firmware\esp32\include\secrets.h
```

| Dòng | Điền |
|---|---|
| `WIFI_SSID`, `WIFI_PASSWORD` | WiFi 2,4 GHz |
| `MQTT_HOST` | IP LAN ở mục 4 (không phải `127.0.0.1`) |
| `MQTT_PORT` | `1883` |
| `MQTT_USER`, `MQTT_PASSWORD` | `mqtt_user`, `mqtt_password` trong `secrets.json` |
| `DEVICE_ID` | `RG01` |

`secrets.h` đã được `.gitignore`. Đừng đưa lên Git. IP máy tính có thể đổi sau khi khởi động lại router; khi đó sửa `MQTT_HOST` và nạp lại.

## 6. Cài PlatformIO, build, nạp

Cài một lần, ở môi trường riêng để không lẫn với máy chủ (hoặc dùng extension PlatformIO IDE của VS Code cũng được):

```powershell
py -3.12 -m venv "$env:USERPROFILE\pio-venv"
& "$env:USERPROFILE\pio-venv\Scripts\python.exe" -m pip install platformio
```

Mở PowerShell mới tại thư mục gốc, cắm board:

```powershell
$pio = "$env:USERPROFILE\pio-venv\Scripts\pio.exe"
$env:PYTHONUTF8 = "1"
& $pio run -d source\firmware\esp32              # build
& $pio run -d source\firmware\esp32 -t upload    # nạp
& $pio device monitor -d source\firmware\esp32   # xem Serial, 115200; thoát: Ctrl+C
```

- Build lần đầu tải bộ công cụ vài trăm MB, mất nhiều phút.
- Nếu tên người dùng Windows hoặc đường dẫn dự án có dấu hay khoảng trắng và build báo lỗi đường dẫn, thử cách sau (chưa kiểm chứng ở đây): tạo thư mục `C:\.platformio` trước (PlatformIO sẽ dùng thư mục này), rồi đặt repo và môi trường `pio-venv` ở đường dẫn đơn giản, ví dụ trong `C:\rg` (khi đó sửa `$pio` cho đúng chỗ).
- Không thấy cổng: `& $pio device list`. Kiểm tra cáp và driver.
- Nạp đứng ở `Connecting....`: giữ nút BOOT cho tới khi bắt đầu ghi.
- Trong cửa sổ monitor, gõ cả dòng lệnh rồi bấm Enter.
- Không thấy gì sau khi mở monitor: bấm nút EN (reset) một lần. Lúc reset đừng giữ BOOT.

## 7. Nút bấm và lệnh Serial

| Thao tác | Tác dụng |
|---|---|
| Bấm nút BOOT | Gửi một sự kiện ổ gà (độ tin cậy 80%) tại vị trí hiện tại của xe giả |
| `go <lat> <lon>` | Đặt xe giả cách điểm đó 200 m về phía nam, chạy về hướng bắc 20 km/h, quá điểm 50 m thì dừng (khoảng 45 giây) |
| `stop` | Dừng xe giả tại chỗ |

Gõ dòng khác thì Serial in lại hướng dẫn. Vị trí mặc định sau khi khởi động là `10.8471 106.7865`. Nhịp tim gửi mỗi 1 giây khi xe chạy, 10 giây khi đứng yên. Nếu `stop` lúc LED đang nháy, LED còn nháy cho tới lần `go` sau hoặc khi reset. Nếu mất kết nối giữa lúc đang cảnh báo, bản tin `clear` có thể bị mất, LED còn nháy cho tới lần `go` sau hoặc khi reset.

Có nhiều điểm cảnh báo cùng lúc thì LED nháy cho tới khi qua hết. Cách thử: tạo hai điểm cách nhau khoảng 40 m theo hướng bắc nam (chênh vĩ độ `0.00036`), rồi `go` tới điểm phía bắc; qua điểm đầu LED vẫn phải nháy.

## 8. Bốn bước kiểm tra

Trong suốt lúc thử, **không chạy xe ảo hay chương trình MQTT nào với mã `RG01`**, và chỉ bật một board mang mã `RG01`. Hai bên cùng mã sẽ đẩy nhau khỏi máy chủ.

### Bước 1: online

Khởi động board (bấm EN). Serial cần có:

```
WiFi: đã nối, IP ...
MQTT: đã kết nối
```

Dashboard: mục **Xe** hiện `RG01`, `Xe máy, 0 km/h` (không phải `offline`).

### Bước 2: sự kiện thử

Bấm BOOT **một lần**. Serial in `Đã gửi sự kiện EV0001 tại 10.847100 106.786500` (số tăng dần mỗi lần). Dashboard có điểm **Ổ gà**, `Chờ thêm xe`, 80%, và số sự kiện trong 24 giờ tăng 1.

### Bước 3: cảnh báo

Đợi **hơn 30 giây** sau bước 2 (máy chủ không cảnh báo xe vừa tự báo điểm đó trong 30 giây), rồi gõ:

```
go 10.8471 106.7865
```

Một xe báo là đủ để được cảnh báo. Diễn biến đúng:

| Khoảng giây thứ | Serial | LED |
|---|---|---|
| 0 | `Xe giả: chạy tới ...` | tắt |
| 18 (còn 100 m) | `CẢNH BÁO: Có thể có ổ gà 100 m` | nháy |
| 42 (đã qua hơn 30 m) | `Đã tắt cảnh báo` | tắt |
| 45 | `Xe giả: dừng tại ...` | tắt |

Dashboard: xe chạy trên bản đồ và mục **Cảnh báo vừa gửi** có dòng của `RG01`.

Mỗi lượt đi qua mà không bấm nút, độ tin cậy của điểm giảm 10%; giảm dưới 30% thì hết cảnh báo. Khi đó bấm EN, rồi bấm BOOT để báo lại và làm lại bước 3.

### Bước 4: rút điện

Rút cáp USB. Trong khoảng 35 giây, dashboard chuyển `RG01` sang `offline`. Cắm lại, `RG01` online trở lại; bấm BOOT thì số `EV...` phải lớn hơn lần trước.

Nên thử thêm: tắt máy chủ (Ctrl+C) rồi chạy lại, board tự nối lại và `RG01` online mà không cần reset.

### Gửi lại cho nhóm

- Từng bước 1 đến 4 (và lần tắt, bật máy chủ): đạt hay không đạt.
- Bước 3: giây cảnh báo hiện và tắt, LED có nháy không. Bước 4: mất bao lâu thì `offline`.
- Nếu không đạt: đoạn Serial quanh lỗi, dòng lỗi ở cửa sổ máy chủ, ảnh chụp dashboard, loại board. Xóa tên WiFi, mật khẩu trước khi gửi.

## 9. Lỗi thường gặp

| Hiện tượng | Xử lý |
|---|---|
| `WiFi: chưa nối được, thử lại` lặp mãi | Sai tên hoặc mật khẩu WiFi, hoặc WiFi 5 GHz |
| `MQTT: đang nối...` rồi mất kết nối | Sai `MQTT_HOST`, máy chủ chưa chạy với `--lan`, hoặc tường lửa chặn Python (cho phép trong Windows Firewall, hoặc đặt mạng WiFi là Private) |
| `MQTT: ... bị từ chối` kèm lý do đăng nhập | `MQTT_USER`, `MQTT_PASSWORD` khác `secrets.json` |
| `chưa có giờ (NTP), không gửi` | WiFi không có Internet hoặc mạng chặn NTP; đợi vài chục giây rồi bấm lại |
| Serial báo đã gửi nhưng dashboard không có gì mới | Xem cửa sổ máy chủ có `Bản tin sai định dạng` không. Nếu vừa xóa flash board (`-t erase`), số `EV...` đếm lại từ đầu và máy chủ bỏ qua số đã nhận |
| Gõ `go` mà không có cảnh báo | Chưa đủ 30 giây sau khi báo, chưa nối MQTT, hoặc gõ tọa độ khác điểm đã báo |
| `Cổng 1883 đang có chương trình khác dùng` | Tắt bản RoadGuard đang chạy hoặc dịch vụ MQTT khác (ví dụ Mosquitto) |

## 10. Chế độ thu dữ liệu (việc 9)

Chương trình riêng, ghi rung 100 Hz, GPS và nhãn vào thẻ nhớ. Không dùng WiFi nên không cần `secrets.h`. Cần đủ MPU6050, OLED, GPS, còi, LED, 3 nút và module microSD (thẻ FAT32) nối theo `esp32/include/pins.h`.

```powershell
& $pio run -d source\firmware\esp32 -e logger -t upload
```

Không giữ nút nào lúc thiết bị khởi động.

| Thao tác | Tác dụng |
|---|---|
| GPS có vị trí lần đầu | Tự bắt đầu ghi |
| Giữ nút 3 trong 3 giây | Dừng ghi và đóng file, hoặc ghi lượt mới (kể cả khi chưa có GPS, để thử trong nhà) |
| Bấm nút 1 / nút 2 | Gán nhãn ổ gà / gờ giảm tốc, bấm ngay sau cú xóc |
| Bấm nút 3 | Bắt đầu đoạn đường xấu, bấm lần nữa để kết thúc |

- LED nháy ngắn mỗi giây là đang ghi, sáng liên tục là đang đánh dấu đường xấu.
- OLED: `DANG GHI`, `DUNG`, `CHO GPS` hoặc `LOI THE`. `MAT MAU` là số mẫu rung bị mất, phải bằng 0.
- Dừng xe rồi mới giữ nút 3 để đóng file, vì 3 giây giữ nút bị ghi nhãn đường xấu (`clean.py` tự bỏ đoạn dưới 5 km/h). Luôn đóng file trước khi tắt điện. Mất điện đột ngột thì mất nhiều nhất khoảng 1 giây cuối.
- Mỗi lượt là một file `RG_<ngày>_<giờ>.csv` theo giờ Việt Nam. Ghi khi chưa có GPS thì tên là `RG_chua_co_gio.csv` và thời gian tính từ lúc khởi động.
- Cột GPS chỉ có giá trị khi có vị trí mới (1 lần mỗi giây), các dòng giữa để trống. `vibration/clean.py` đọc được định dạng này.

Chép file vào `source/ai/data/raw/device/<tên tuyến>/` để xử lý bằng `make_windows.py device`.

Kiểm tra phần đọc GPS, nút và CSV trên máy tính, trong `source\firmware`:

```powershell
g++ -std=gnu++17 tests/test_data_logger.cpp esp32/src/gps.cpp -o test_data_logger
```
