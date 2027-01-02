"""Cấu hình đọc từ biến môi trường: chuyển từ laptop lên cloud chỉ cần đổi các giá trị này."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
env = os.environ.get

DATABASE_URL = env("DATABASE_URL", "postgresql://roadguard@127.0.0.1:55432/roadguard")
MQTT_HOST = env("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(env("MQTT_PORT", "1883"))
MQTT_USER = env("MQTT_USER", "")
MQTT_PASSWORD = env("MQTT_PASSWORD", "")
MQTT_TLS = env("MQTT_TLS", "0") == "1"          # HiveMQ Cloud: đặt 1 và cổng 8883
IMAGE_DIR = Path(env("IMAGE_DIR", str(ROOT / "data" / "images")))
ADMIN_PASSWORD = env("ADMIN_PASSWORD", "")      # để trống: chỉ máy đang chạy server mở được dashboard

# AI ảnh: none | fake (kết quả giả lập, chỉ để trình diễn) | roboflow
AI_MODE = env("AI_MODE", "none")
AI_URL = env("AI_URL", "")                      # ví dụ https://serverless.roboflow.com/<mô hình>/<phiên bản>
AI_KEY = env("AI_KEY", "")
AI_TIMEOUT_S = 5.0

# Bot Telegram: để trống một trong hai thì không gửi
TELEGRAM_TOKEN = env("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID", "")
TELEGRAM_API = env("TELEGRAM_API", "https://api.telegram.org")

# Giá trị khởi đầu, chưa hiệu chỉnh bằng dữ liệu thật
IMAGE_WEIGHT = 0.5      # hệ số ảnh trong công thức kết hợp
VEHICLE_WEIGHT = 0.5    # mức tăng khi có thêm một xe khác báo
PASS_DECAY = 0.9        # mức giảm mỗi lượt xe đi qua mà không báo
CAR_PASS_DECAY = 0.95   # ô tô đi qua ổ gà: giảm ít hơn vì ổ gà có thể nằm giữa hai vệt bánh
EXPIRE_BELOW = 0.3      # thấp hơn mức này thì thôi cảnh báo

CLUSTER_M = 10.0
BOX_DEG = 0.003
OFFLINE_AFTER_S = 30
HEARTBEAT_KEEP_DAYS = 7
