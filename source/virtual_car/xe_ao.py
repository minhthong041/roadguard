"""Xe ảo RoadGuard: gửi MQTT và ảnh giống thiết bị thật.

  python xe_ao.py demo              xe máy, ô tô, xe máy lần lượt chạy qua một ổ gà và một gờ giảm tốc
  python xe_ao.py tai --xe 50       thử tải, in số liệu đo được

Vị trí ổ gà, kết quả rung và ảnh đều là GIẢ LẬP; độ trễ và số bản tin là đo thật trên máy đang chạy.
"""
import argparse
import io
import json
import math
import os
import random
import statistics
import sys
import threading
import time
import uuid
from pathlib import Path

import httpx
import paho.mqtt.client as mqtt

SERVER = Path(__file__).resolve().parent.parent / "server"
# Tuyến Man Thiện – Trương Văn Thành (dữ liệu đường © OpenStreetMap contributors, qua OSRM); thứ tự kinh độ, vĩ độ
ROUTE = [(106.786907, 10.847015), (106.786813, 10.846582), (106.786466, 10.846574), (106.78597, 10.846524),
         (106.785585, 10.846463), (106.785239, 10.846431), (106.7849, 10.846445), (106.784621, 10.846436),
         (106.78446, 10.846419), (106.784277, 10.846388), (106.784017, 10.846307), (106.783896, 10.846384),
         (106.783757, 10.846504), (106.783689, 10.846559), (106.783394, 10.846454), (106.783106, 10.846389),
         (106.782796, 10.84643), (106.782523, 10.846287), (106.782384, 10.846505), (106.782167, 10.846886),
         (106.781882, 10.847266), (106.781691, 10.847538), (106.781595, 10.847765), (106.781956, 10.84821),
         (106.78215, 10.848491), (106.782137, 10.849092), (106.782065, 10.849349), (106.781697, 10.849826),
         (106.781523, 10.850184), (106.781308, 10.850759), (106.781122, 10.851364), (106.780849, 10.85178),
         (106.7806, 10.852168), (106.780295, 10.852719), (106.780089, 10.85305)]
M_LAT = 111_195.0
M_LON = M_LAT * math.cos(math.radians(10.848))


class Route:
    def __init__(self, points):
        self.p = [((lon - points[0][0]) * M_LON, (lat - points[0][1]) * M_LAT) for lon, lat in points]
        self.origin = points[0]
        self.at = [0.0]
        for a, b in zip(self.p, self.p[1:]):
            self.at.append(self.at[-1] + math.dist(a, b))
        self.length = self.at[-1]

    def position(self, s: float) -> tuple[float, float, float]:
        """Vĩ độ, kinh độ, hướng tại quãng đường s mét."""
        i = max(0, min(len(self.p) - 2, sum(1 for a in self.at if a <= s) - 1))
        (x1, y1), (x2, y2) = self.p[i], self.p[i + 1]
        k = (s - self.at[i]) / (self.at[i + 1] - self.at[i])
        lat = self.origin[1] + (y1 + k * (y2 - y1)) / M_LAT
        lon = self.origin[0] + (x1 + k * (x2 - x1)) / M_LON
        return lat, lon, math.degrees(math.atan2(x2 - x1, y2 - y1)) % 360


def connection() -> dict:
    """Ưu tiên biến môi trường; nếu không có thì dùng mật khẩu do run_local.py tạo."""
    path = SERVER / "data" / "secrets.json"
    key = json.loads(path.read_text()) if path.exists() else {}
    return {"host": os.environ.get("MQTT_HOST", "127.0.0.1"), "port": int(os.environ.get("MQTT_PORT", "1883")),
            "user": os.environ.get("MQTT_USER", key.get("mqtt_user", "")),
            "password": os.environ.get("MQTT_PASSWORD", key.get("mqtt_password", "")),
            "tls": os.environ.get("MQTT_TLS") == "1",
            "http": os.environ.get("SERVER_URL", "http://127.0.0.1:8000"),
            "token": os.environ.get("DEVICE_TOKEN", key.get("demo_token", ""))}


def fake_photo(device_id: str) -> bytes:
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (640, 480), "#8E979B")
    d = ImageDraw.Draw(img)
    d.polygon([(230, 0), (410, 0), (640, 480), (0, 480)], fill="#4A5357")
    d.line([(320, 0), (320, 480)], fill="#E9E4CF", width=8)
    d.ellipse([360, 230, 500, 300], fill="#1C2226", outline="#6E777B", width=6)
    d.rectangle([0, 0, 640, 44], fill="#F5B800")
    d.text((14, 8), f"ANH GIA LAP - {device_id}", fill="#20272B", font_size=26)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=70)
    return out.getvalue()


class Car:
    def __init__(self, device_id: str, conn: dict, verbose: bool = False):
        self.id, self.conn, self.verbose = device_id, conn, verbose
        self.delays_ms: list[float] = []    # nhịp tim gửi đi -> cảnh báo nhận về, cùng một đồng hồ
        self.alerts: list[dict] = []
        self.events: list[str] = []
        self.heartbeats = 0
        self.ready = threading.Event()
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=device_id)
        if conn["user"]:
            self.c.username_pw_set(conn["user"], conn["password"])
        if conn["tls"]:
            self.c.tls_set()
        self.c.will_set(f"roadguard/{device_id}/status", "offline", qos=1)
        self.c.on_connect = lambda c, u, f, r, p: c.subscribe(f"roadguard/{device_id}/alert", qos=1)
        self.c.on_subscribe = lambda *a: self.ready.set()
        self.c.on_message = self._on_alert

    def log(self, text: str) -> None:
        if self.verbose:
            print(f"{time.strftime('%H:%M:%S')}  {self.id}  {text}", flush=True)

    def start(self) -> "Car":
        self.c.connect(self.conn["host"], self.conn["port"], keepalive=15)
        self.c.loop_start()
        if not self.ready.wait(10):
            raise RuntimeError("Không kết nối được broker MQTT, kiểm tra run_local.py đã chạy chưa")
        self.c.publish(f"roadguard/{self.id}/status", "online", qos=1)
        return self

    def stop(self) -> None:
        self.c.publish(f"roadguard/{self.id}/status", "offline", qos=1).wait_for_publish(5)
        self.c.disconnect()
        self.c.loop_stop()

    def _on_alert(self, c, u, m) -> None:
        a = json.loads(m.payload)
        if a["action"] == "warn":
            if a.get("heartbeat_sent_at"):
                self.delays_ms.append(time.time() * 1000 - a["heartbeat_sent_at"])
            self.alerts.append(a)
            self.log(f"NHẬN CẢNH BÁO: {a['message']}")
        else:
            self.log("đã qua điểm nguy hiểm, tắt cảnh báo")

    def heartbeat(self, lat, lon, speed_kmh, heading) -> None:
        self.c.publish(f"roadguard/{self.id}/heartbeat", json.dumps(
            {"lat": lat, "lon": lon, "speed_kmh": speed_kmh, "heading_deg": heading,
             "sent_at": int(time.time() * 1000)}), qos=0)
        self.heartbeats += 1

    def event(self, kind, lat, lon, speed_kmh, heading, confidence, impact_time=None, event_id=None) -> str:
        event_id = event_id or f"EV{uuid.uuid4().hex[:10]}"
        self.c.publish(f"roadguard/{self.id}/event", json.dumps(
            {"event_id": event_id, "device_id": self.id, "type": kind, "confidence": round(confidence, 2),
             "lat": lat, "lon": lon, "speed_kmh": speed_kmh, "heading_deg": heading,
             "impact_time": impact_time or int(time.time() * 1000)}), qos=1)
        self.events.append(event_id)
        return event_id

    def send_photo(self, event_id: str) -> None:
        for _ in range(5):          # 409: sự kiện MQTT chưa tới, gửi lại
            r = httpx.post(f"{self.conn['http']}/api/events/{event_id}/images", data={"device_id": self.id},
                           files=[("images", ("co_o_ga.jpg", fake_photo(self.id), "image/jpeg"))],
                           headers={"X-Device-Token": self.conn["token"]}, timeout=10)
            if r.status_code != 409:
                break
            time.sleep(0.5)
        self.log("đã gửi ảnh trước va chạm (ảnh giả lập)" if r.status_code == 202 else f"gửi ảnh lỗi {r.status_code}")

    def drive(self, route: Route, start, end, speed_kmh, hazards, gps_sigma=2.0, photo=False,
              rng: random.Random | None = None, stop_at: float = math.inf) -> None:
        """hazards: danh sách (quãng đường, loại). Nhịp tim 1 giây, sự kiện báo 0,55 giây sau va chạm."""
        rng = rng or random.Random()
        v, t0, beat = speed_kmh / 3.6, time.monotonic(), 0
        todo = sorted(h for h in hazards if start < h[0] < end)

        def gps(s):
            lat, lon, heading = route.position(s)
            return (lat + rng.gauss(0, gps_sigma) / M_LAT, lon + rng.gauss(0, gps_sigma) / M_LON,
                    (heading + rng.gauss(0, 5)) % 360)

        while (s := start + v * (time.monotonic() - t0)) < end and time.monotonic() < stop_at:
            if time.monotonic() - t0 >= beat:
                lat, lon, heading = gps(s)
                self.heartbeat(lat, lon, speed_kmh, heading)
                beat += 1
            if todo and s >= todo[0][0] + v * 0.55:
                where, kind = todo.pop(0)
                lat, lon, heading = gps(where)
                e = self.event(kind, lat, lon, speed_kmh, heading, rng.uniform(0.72, 0.9),
                               impact_time=int(time.time() * 1000 - 550))
                self.log("phát hiện " + {"pothole": "ổ gà", "speed_bump": "gờ giảm tốc"}[kind])
                if photo and kind == "pothole":
                    threading.Thread(target=self.send_photo, args=(e,)).start()
            time.sleep(0.02)


def demo(args) -> None:
    route, conn = Route(ROUTE), connection()
    hazards = [(330, "pothole"), (560, "speed_bump")]
    steps = [("XE01", args.kmh, False, "Xe máy chỉ có cảm biến rung: ổ gà chờ thêm xe"),
             ("OTO01", args.kmh_oto, False, "Ô tô được cảnh báo trước và báo thêm: ổ gà được xác nhận"),
             ("XE02", args.kmh, True, "Xe máy có camera: gửi thêm ảnh trước va chạm")]
    for device_id, kmh, photo, title in steps:
        print(f"\n--- {title}", flush=True)
        car = Car(device_id, conn, verbose=True).start()
        car.drive(route, 120, 700, kmh, hazards, photo=photo)
        time.sleep(1.5)
        car.stop()


def load(args) -> None:
    """Các xe rải đều trên tuyến, tốc độ khác nhau, chạy lặp lại đến hết giờ."""
    route, conn = Route(ROUTE), connection()
    hazards = [(s, "pothole") for s in range(200, int(route.length) - 50, 200)]
    cars = [Car(f"TAI{i:03}", conn).start() for i in range(args.xe)]
    stop_at = time.monotonic() + args.giay

    def run(i: int, car: Car) -> None:
        rng = random.Random(i)
        time.sleep(rng.random())        # nhịp tim các xe không trùng nhau
        start = route.length * i / len(cars)
        while time.monotonic() < stop_at:
            car.drive(route, start, route.length, rng.uniform(20, 45), hazards, rng=rng, stop_at=stop_at)
            start = 0

    threads = [threading.Thread(target=run, args=(i, c)) for i, c in enumerate(cars)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    time.sleep(3)
    delays = sorted(d for c in cars for d in c.delays_ms)
    result = {"xe": args.xe, "giay": args.giay, "nhip_tim_gui": sum(c.heartbeats for c in cars),
              "su_kien_gui": sum(len(c.events) for c in cars), "canh_bao_nhan": len(delays)}
    if len(delays) >= 2:
        result |= {"tre_trung_vi_ms": round(statistics.median(delays), 1),
                   "tre_p95_ms": round(statistics.quantiles(delays, n=20)[-1], 1), "tre_lon_nhat_ms": round(delays[-1], 1)}
    [c.stop() for c in cars]
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):     # Windows dùng cp1252 khi output vào file, không in được tiếng Việt
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    d = sub.add_parser("demo"); d.set_defaults(run=demo); d.add_argument("--kmh", type=float, default=36, help="tốc độ xe máy")
    d.add_argument("--kmh-oto", type=float, default=45, help="tốc độ ô tô")
    t = sub.add_parser("tai"); t.set_defaults(run=load)
    t.add_argument("--xe", type=int, default=50); t.add_argument("--giay", type=int, default=40)
    a = ap.parse_args()
    a.run(a)
