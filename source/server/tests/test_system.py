"""Các ca kiểm thử KT01–KT09 của báo cáo, chạy với PostgreSQL, broker MQTT và máy chủ thật trên laptop.

KT03 chỉ kiểm tra phía máy chủ; KT10 (bộ đếm trong flash của ESP32) cần firmware nên không có ở đây.
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import psycopg
import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / "virtual_car")]
import local_stack as stack  # noqa: E402
from app.add_device import add_device  # noqa: E402
from xe_ao import M_LAT, M_LON, Car, fake_photo  # noqa: E402

HTTP, MQTT = 18000, 18830
URL = f"http://127.0.0.1:{HTTP}"
CONN = {"host": "127.0.0.1", "port": MQTT, "user": "test", "password": "test", "tls": False, "http": URL,
        "token": "token-kiem-thu"}


def wait(check, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if value := check():
            return value
        time.sleep(0.05)
    raise AssertionError("Quá thời gian chờ")


class Server:
    def __init__(self, db_url, images):
        self.env = os.environ | {"DATABASE_URL": db_url, "MQTT_PORT": str(MQTT), "MQTT_USER": "test",
                                 "MQTT_PASSWORD": "test", "IMAGE_DIR": str(images), "ADMIN_PASSWORD": ""}

    def start(self, **extra):
        self.p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(HTTP),
                                   "--log-level", "warning"], cwd=ROOT, env=self.env | {"AI_MODE": "fake"} | extra)

        def healthy():
            try:
                return httpx.get(f"{URL}/health").json()["ok"]
            except httpx.TransportError:
                return False
        wait(healthy, 40)

    def stop(self):
        self.p.kill()
        self.p.wait()


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    started = stack.start_postgres()
    broker = stack.start_broker("127.0.0.1", MQTT, "test", "test")
    s = Server(stack.create_database("roadguard_test"), tmp_path_factory.mktemp("images"))
    s.start()
    yield s
    s.stop()
    broker.terminate()
    if started:
        stack.stop_postgres()


@pytest.fixture
def db(server):
    with psycopg.connect(server.env["DATABASE_URL"], autocommit=True) as c:
        c.execute("TRUNCATE devices, heartbeats, hazards, events, event_images, alerts RESTART IDENTITY CASCADE")
        yield c


@pytest.fixture
def car(db):
    cars = []

    def make(name=None, vehicle=None):
        name = name or f"T{uuid.uuid4().hex[:8]}"
        add_device(db, name, CONN["token"], vehicle)
        cars.append(Car(name, CONN).start())
        return cars[-1]
    yield make
    for c in cars:
        if c.c.is_connected():
            c.stop()


LAT, LON = 10.85, 106.78


def east(m):
    return LAT, LON + m / M_LON


def count(db, table):
    return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def report(c, m=0.0, confidence=0.78, **kw):
    return c.event("pothole", *east(m), 30, 90, confidence, **kw)


def hazard(db):
    rows = db.execute("SELECT status, confidence, report_count, device_count, pass_count FROM hazards").fetchall()
    return rows[0] if len(rows) == 1 else None


def test_kt01_same_event_three_times(db, car):
    a = car()
    for _ in range(3):
        report(a, event_id="EV0001")
    report(a, m=100, event_id="EV0002")      # mốc để biết ba bản tin đầu đã xử lý xong
    wait(lambda: db.execute("SELECT 1 FROM events WHERE event_id = 'EV0002'").fetchone())
    assert db.execute("SELECT count(*) FROM events WHERE event_id = 'EV0001'").fetchone()[0] == 1


def test_kt02_events_sent_while_server_is_down(server, db, car):
    a = car()
    server.stop()
    times = [int(time.time() * 1000) - k * 1000 for k in (300, 200, 100)]
    try:
        for i, t in enumerate(times):
            report(a, m=i * 50, event_id=f"OFF{i}", impact_time=t)
        time.sleep(1)
    finally:
        server.start()
    wait(lambda: count(db, "events") == 3)
    got = [r[0].timestamp() * 1000 for r in db.execute("SELECT impact_time FROM events ORDER BY event_id")]
    assert got == pytest.approx(times, abs=1)


def test_kt03_event_without_photo(db, car):
    report(car())
    status, confidence, *_ = wait(lambda: hazard(db))
    assert status == "pending" and confidence == pytest.approx(0.78)
    assert count(db, "event_images") == 0


def test_photo_confirms_hazard(db, car):
    a = car()
    a.send_photo(report(a))
    wait(lambda: (h := hazard(db)) and h[0] == "confirmed")
    assert hazard(db)[1] == pytest.approx(0.868, abs=0.001)


def test_kt04_ai_not_responding(server, db, car):
    with socket.socket() as silent:         # nhận kết nối nhưng không bao giờ trả lời
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        server.stop()
        server.start(AI_MODE="roboflow", AI_URL=f"http://127.0.0.1:{silent.getsockname()[1]}/", AI_KEY="x")
        try:
            a, b = car(), car()
            t0 = time.monotonic()
            a.send_photo(report(a))
            b.heartbeat(*east(-80), 30, 90)
            wait(lambda: b.alerts, 2)       # cảnh báo vẫn tới trong lúc AI đang treo
            assert db.execute("SELECT ai_result FROM event_images").fetchone()[0] == "waiting"
            wait(lambda: db.execute("SELECT 1 FROM event_images WHERE ai_result = 'error'").fetchone(), 8)
            assert 4.5 < time.monotonic() - t0 < 7
            assert hazard(db)[0] == "pending"
        finally:
            server.stop()
            server.start()


def test_kt05_two_vehicles_confirm(db, car):
    report(car(), 0, 0.78)
    wait(lambda: hazard(db))
    report(car(), 6, 0.75)
    status, confidence, reports, devices, _ = wait(lambda: (h := hazard(db)) and h[2] == 2 and h)
    assert status == "confirmed" and devices == 2 and confidence > 0.78
    assert count(db, "hazards") == 1


def test_same_vehicle_twice_does_not_confirm(db, car):
    a = car()
    report(a)
    report(a, 3)
    assert wait(lambda: (h := hazard(db)) and h[2] == 2 and h)[0] == "pending"


def test_kt06_kt07_one_alert_then_clear(db, car):
    report(car())
    wait(lambda: hazard(db))
    b = car()
    for m in range(-200, 101, 10):
        b.heartbeat(*east(m), 36, 90)
    wait(lambda: count(db, "heartbeats") == 31)
    assert len(b.alerts) == 1 and b.alerts[0]["message"] == "Có thể có ổ gà 120 m"
    # Đi sát qua mà không báo lại: độ tin cậy giảm một nấc
    assert wait(lambda: (h := hazard(db)) and h[4] == 1 and h)[1] == pytest.approx(0.78 * 0.9)

    away = car()                            # KT07: xe đi ngược chiều, rời xa dần
    for m in range(-20, -200, -10):
        away.heartbeat(*east(m), 36, 270)
    wait(lambda: count(db, "heartbeats") == 31 + 18)
    time.sleep(0.3)
    assert away.alerts == []


def drive_past(db, c):
    before = count(db, "heartbeats")
    for m in range(-150, 101, 10):
        c.heartbeat(*east(m), 45, 90)
    wait(lambda: count(db, "heartbeats") == before + 26)


def test_car_is_warned_and_lowers_pothole_less(db, car):
    report(car())
    wait(lambda: hazard(db))
    oto = car(vehicle="car")
    drive_past(db, oto)
    assert len(oto.alerts) == 1
    assert wait(lambda: (h := hazard(db)) and h[4] == 1 and h)[1] == pytest.approx(0.78 * 0.95)
    drive_past(db, car())                   # xe máy đi qua: mức giảm đầy đủ
    assert wait(lambda: (h := hazard(db)) and h[4] == 2 and h)[1] == pytest.approx(0.78 * 0.95 * 0.9)
    assert db.execute("SELECT car_pass_count FROM hazards").fetchone()[0] == 1


def test_speed_bump_lowers_the_same_for_cars(db, car):
    a = car()
    a.event("speed_bump", *east(0), 30, 90, 0.8)
    wait(lambda: hazard(db))
    drive_past(db, car(vehicle="car"))
    assert wait(lambda: (h := hazard(db)) and h[4] == 1 and h)[1] == pytest.approx(0.8 * 0.9)


def test_motorbike_and_car_confirm_together(db, car):
    report(car(), 0, 0.78)
    wait(lambda: hazard(db))
    oto = car(vehicle="car")
    report(oto, 6, 0.75)
    assert wait(lambda: (h := hazard(db)) and h[2] == 2 and h)[0] == "confirmed"
    seen = {e["device_id"]: e["vehicle_type"] for e in httpx.get(f"{URL}/api/hazards/1").json()["events"]}
    assert seen[oto.id] == "car" and sorted(seen.values()) == ["car", "motorbike"]
    assert {d["device_id"]: d["vehicle_type"] for d in httpx.get(f"{URL}/api/devices").json()} == seen
    add_device(db, oto.id)                  # cấp lại token không đổi loại xe
    assert db.execute("SELECT vehicle_type FROM devices WHERE device_id = %s", (oto.id,)).fetchone()[0] == "car"


def test_kt08_power_cut_shows_offline(db, car):
    a = car()
    a.heartbeat(*east(0), 30, 90)
    online = lambda: {d["device_id"]: d["online"] for d in httpx.get(f"{URL}/api/devices").json()}.get(a.id)
    wait(lambda: online() is True)
    a.c.socket().shutdown(socket.SHUT_RDWR)     # đứt kết nối, không gửi DISCONNECT
    a.c.loop_stop()
    wait(lambda: online() is False)


def test_kt09_wrong_token(db, car):
    a = car()
    e = report(a)
    wait(lambda: hazard(db))
    r = httpx.post(f"{URL}/api/events/{e}/images", data={"device_id": a.id}, headers={"X-Device-Token": "sai"},
                   files=[("images", ("a.jpg", fake_photo("X"), "image/jpeg"))])
    assert r.status_code == 401 and count(db, "event_images") == 0


def test_not_a_jpeg_is_refused(db, car):
    a = car()
    e = report(a)
    wait(lambda: hazard(db))
    r = httpx.post(f"{URL}/api/events/{e}/images", data={"device_id": a.id},
                   headers={"X-Device-Token": CONN["token"]}, files=[("images", ("a.jpg", b"<script>", "image/jpeg"))])
    assert r.status_code == 422


def test_bad_messages_do_not_stop_the_server(db, car):
    a = car()
    a.c.publish(f"roadguard/{a.id}/event", "không phải JSON", qos=1)
    a.c.publish(f"roadguard/{a.id}/event", json.dumps({"event_id": "x", "type": "pothole", "confidence": 9}), qos=1)
    report(a)
    wait(lambda: hazard(db))
    assert count(db, "events") == 1


def test_review_stops_alerts_and_new_report_starts_over(db, car):
    a = car()
    report(a)
    wait(lambda: hazard(db))
    assert httpx.patch(f"{URL}/api/hazards/1", json={"status": "fixed"}).status_code == 200
    b = car()
    b.heartbeat(*east(-80), 36, 90)
    wait(lambda: count(db, "heartbeats") == 1)
    time.sleep(0.3)
    assert b.alerts == [] and httpx.get(f"{URL}/api/hazards").json() == []
    report(a, 2)
    wait(lambda: count(db, "hazards") == 2)


def test_report_between_two_hazards_merges_them(db, car):
    a = car()
    report(a, 0)
    report(a, 16)
    wait(lambda: count(db, "hazards") == 2)
    report(car(), 8)
    wait(lambda: (h := hazard(db)) and h[2] == 3)


def phone(m, device="DT-thu1"):
    lat, lon = east(m)
    return httpx.post(f"{URL}/api/drive/{device}/heartbeat",
                      json={"lat": lat, "lon": lon, "speed_kmh": 36, "heading_deg": 90})


def test_phone_page_is_warned_and_does_not_lower_confidence(db, car):
    report(car())
    wait(lambda: hazard(db))
    seen = [phone(m).json()["warning"] for m in range(-200, 101, 10)]
    shown = [w for w in seen if w]
    assert shown[0]["message"] == "Có thể có ổ gà 120 m" and shown[0]["type"] == "pothole"
    d = [w["distance_m"] for w in shown]
    assert d[:13] == pytest.approx(list(range(120, -1, -10)), abs=1) and max(d[13:]) <= 31     # tắt khi đã đi qua
    assert seen[0] is None and seen[-1] is None
    assert count(db, "alerts") == 1
    # Điện thoại không có cảm biến: đi sát qua không được coi là "đường không còn ổ gà"
    status, confidence, *_, passes = hazard(db)
    assert passes == 0 and confidence == pytest.approx(0.78)


def test_phone_page_cannot_pose_as_a_real_device(db):
    assert phone(0, "RG01").status_code == 422
    assert count(db, "devices") == 0


def test_phone_page_is_served(server):
    page = httpx.get(f"{URL}/driver")
    assert page.status_code == 200 and "/static/driver.js" in page.text
def test_telegram_message_when_approaching_hazard(server, db, car):
    got = []

    class FakeTelegram(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    api = ThreadingHTTPServer(("127.0.0.1", 0), FakeTelegram)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    server.stop()
    try:
        server.start(TELEGRAM_TOKEN="t", TELEGRAM_CHAT_ID="42",
                     TELEGRAM_API=f"http://127.0.0.1:{api.server_port}")
        report(car())
        wait(lambda: hazard(db))
        b = car()
        for _ in range(2):          # đi qua hai lần: dashboard và xe được báo lại, Telegram thì không
            drive_past(db, b)
        wait(lambda: got)
        time.sleep(0.5)
        assert len(b.alerts) == 2
        [(path, body)] = got
        assert path == "/bott/sendMessage" and "ổ gà" in body["text"] and "maps.google.com" in body["text"]
    finally:
        server.stop()
        server.start()
        api.shutdown()


def test_ws_live_accepts_session_cookie(server, db):
    """Safari trên iPhone không gửi Basic Auth khi mở WebSocket nên /ws/live phải nhận cookie phiên."""
    password, auth = "mat-khau-thu", ("admin", "mat-khau-thu")
    ws_url = f"ws://127.0.0.1:{HTTP}/ws/live"

    def opens(cookie=None, origin=URL):
        headers = {"Cookie": cookie} if cookie else {}
        try:
            with connect(ws_url, origin=origin, additional_headers=headers):
                return True
        except InvalidStatus:
            return False

    server.stop()
    try:
        server.start(ADMIN_PASSWORD=password)
        assert "set-cookie" not in httpx.get(URL, auth=("admin", "sai")).headers

        page = httpx.get(URL, auth=auth).headers["set-cookie"]
        attributes = page.lower()
        assert "httponly" in attributes and "samesite=strict" in attributes
        assert password not in page
        cookie = page.split(";")[0]

        assert opens(cookie)
        assert not opens()
        assert not opens(cookie.split("=")[0] + "=sai")
        assert not opens(cookie, origin="http://trang-la.example")

        # Server khởi động lại thì cookie cũ hết hiệu lực; lần tải định kỳ của dashboard cấp cookie mới
        server.stop()
        server.start(ADMIN_PASSWORD=password)
        assert not opens(cookie)
        assert opens(httpx.get(f"{URL}/api/devices", auth=auth).headers["set-cookie"].split(";")[0])
    finally:
        server.stop()
        server.start()
