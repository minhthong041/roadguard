"""Máy chủ RoadGuard: HTTP, WebSocket và cầu nối MQTT."""
import asyncio
import hashlib
import logging
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import (BackgroundTasks, Depends, FastAPI, Form, Header, HTTPException, Path as PathParam, Query, Request, UploadFile,
                     Response, WebSocket, WebSocketDisconnect)
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel
from starlette.requests import HTTPConnection

from . import config, telegram, vision
from .engine import ACTIVE, Heartbeat
from .mqtt import Bridge

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)    # httpx ghi cả URL, trong đó có khóa API

MAX_IMAGE = 300_000     # ảnh VGA của ESP32-CAM thường 20–40 KB
pool = ConnectionPool(config.DATABASE_URL, min_size=2, max_size=8, open=False,
                      kwargs={"row_factory": dict_row, "autocommit": True})


class Live:
    """Các dashboard đang mở. publish() gọi được từ mọi luồng."""

    def __init__(self):
        self.queues: set[asyncio.Queue] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def publish(self, message: dict) -> None:
        if self.loop and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._fan_out, message)

    def _fan_out(self, message: dict) -> None:
        for q in self.queues:
            if not q.full():    # dashboard quá chậm thì bỏ bớt, nó tự tải lại định kỳ
                q.put_nowait(message)


live = Live()
bot = telegram.Bot(config.TELEGRAM_TOKEN, config.TELEGRAM_CHAT_ID, config.TELEGRAM_API)


def publish(message: dict) -> None:
    """Mọi thông báo của engine: đẩy ra dashboard, riêng cảnh báo thì nhắn thêm Telegram."""
    live.publish(message)
    if message["kind"] == "alert":
        bot.alert(message)


bridge = Bridge(pool, publish)


def clean_up() -> None:
    with pool.connection() as conn:
        conn.execute("DELETE FROM heartbeats WHERE received_at < now() - make_interval(days => %s)",
                     (config.HEARTBEAT_KEEP_DAYS,))


@asynccontextmanager
async def lifespan(app: FastAPI):
    live.loop = asyncio.get_running_loop()
    config.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(pool.open, True, 30)
    with pool.connection() as conn:
        conn.execute((config.ROOT / "schema.sql").read_text(encoding="utf-8"))
    bridge.start()

    async def hourly():
        while True:
            try:
                await asyncio.to_thread(clean_up)
            except Exception:
                logging.exception("Không dọn được nhịp tim cũ")
            await asyncio.sleep(3600)

    task = asyncio.create_task(hourly())
    yield
    task.cancel()
    await asyncio.to_thread(bridge.stop)
    await asyncio.to_thread(pool.close)


app = FastAPI(title="RoadGuard", lifespan=lifespan)
basic = HTTPBasic(auto_error=False)
log = logging.getLogger("roadguard.web")

# Safari (WebKit bug 80362) không gửi Basic Auth khi mở WebSocket, nên đăng nhập xong thì cấp thêm cookie phiên.
# Giá trị ngẫu nhiên, không suy ra được mật khẩu; khởi động lại server thì đổi.
SESSION_COOKIE = "roadguard_session"
SESSION_TOKEN = secrets.token_urlsafe(32)


def allowed(conn: HTTPConnection, password: str | None) -> bool:
    if config.ADMIN_PASSWORD:
        return password is not None and secrets.compare_digest(password.encode(), config.ADMIN_PASSWORD.encode())
    return conn.client is not None and conn.client.host in ("127.0.0.1", "::1", "testclient")


def give_session(request: Request, response: Response) -> None:
    if config.ADMIN_PASSWORD:       # không đặt mật khẩu thì chỉ xét địa chỉ máy, không cần cookie
        response.set_cookie(SESSION_COOKIE, SESSION_TOKEN, path="/ws/live", httponly=True, samesite="strict",
                            secure=request.url.scheme == "https")


def admin(request: Request, response: Response,
          login: Annotated[HTTPBasicCredentials | None, Depends(basic)]) -> None:
    if not allowed(request, login.password if login else None):
        raise HTTPException(401, "Cần đăng nhập", {"WWW-Authenticate": 'Basic realm="RoadGuard"'})
    give_session(request, response)     # dashboard tải lại định kỳ nên cookie cũ tự được thay


Admin = Depends(admin)


# ---------- Thiết bị ----------
def analyse(event_pk: int, images: list[tuple[int, Path]]) -> None:
    """Chạy ở tác vụ nền: lấy ảnh có kết quả tốt nhất trong 2–3 ảnh."""
    deadline = time.monotonic() + config.AI_TIMEOUT_S
    results = []
    for image_id, path in images:
        result, score = vision.detect(path.read_bytes(), path.name) if time.monotonic() < deadline else ("error", None)
        results.append((result, score))
        with pool.connection() as conn:
            conn.execute("UPDATE event_images SET ai_result = %s, ai_confidence = %s WHERE id = %s",
                         (result, score, image_id))
    scores = [s for r, s in results if r == "pothole"]
    with pool.connection() as conn:
        bridge.engine.image_result(conn, event_pk, max(scores, default=None),
                                   seen=any(r != "error" for r, _ in results))


@app.post("/api/events/{event_id}/images", status_code=202)
def upload_images(event_id: str, device_id: Annotated[str, Form()], images: list[UploadFile],
                  x_device_token: Annotated[str, Header()], background: BackgroundTasks) -> dict:
    digest = hashlib.sha256(x_device_token.encode()).hexdigest()
    with pool.connection() as conn:
        device = conn.execute("SELECT token_hash FROM devices WHERE device_id = %s", (device_id,)).fetchone()
        if not device or not device["token_hash"] or not secrets.compare_digest(device["token_hash"], digest):
            raise HTTPException(401, "Sai mã thiết bị hoặc token")
        if not 1 <= len(images) <= 3:
            raise HTTPException(422, "Mỗi sự kiện gửi từ 1 đến 3 ảnh")
        blobs = [(f.filename or "", f.file.read(MAX_IMAGE + 1)) for f in images]
        if any(len(b) > MAX_IMAGE or not b.startswith(b"\xff\xd8\xff") for _, b in blobs):
            raise HTTPException(422, "Ảnh phải là JPEG, tối đa 300 KB")
        event = conn.execute("SELECT id FROM events WHERE device_id = %s AND event_id = %s",
                             (device_id, event_id)).fetchone()
        if not event:           # ảnh tới trước sự kiện: ESP32-CAM gửi lại sau
            raise HTTPException(409, "Chưa nhận được sự kiện này, hãy gửi lại sau")
        saved = []
        with conn.transaction():
            conn.execute("SELECT 1 FROM events WHERE id = %s FOR UPDATE", (event["id"],))
            if conn.execute("SELECT 1 FROM event_images WHERE event_pk = %s", (event["id"],)).fetchone():
                return {"saved": 0, "note": "Sự kiện đã có ảnh"}
            for name, blob in blobs:
                tag = "_co_o_ga" if config.AI_MODE == "fake" and "co_o_ga" in name else ""
                path = config.IMAGE_DIR / f"{event['id']}_{secrets.token_hex(6)}{tag}.jpg"
                path.write_bytes(blob)
                row = conn.execute("INSERT INTO event_images (event_pk, path) VALUES (%s, %s) RETURNING id",
                                   (event["id"], path.name)).fetchone()
                saved.append((row["id"], path))
    background.add_task(analyse, event["id"], saved)
    return {"saved": len(saved)}


# ---------- Trang cảnh báo trên điện thoại ----------
# Mã bắt buộc bắt đầu bằng DT- để trang web không giả được thiết bị thật
PhoneId = Annotated[str, PathParam(pattern=r"^DT-[A-Za-z0-9]{1,16}$")]


@app.post("/api/drive/{device_id}/heartbeat", dependencies=[Admin])
def phone_heartbeat(device_id: PhoneId, hb: Heartbeat) -> dict:
    with pool.connection() as conn:
        bridge.engine.heartbeat(conn, device_id, hb, time.perf_counter(), passive=True)
        return {"warning": bridge.engine.warning(conn, device_id, hb.lat, hb.lon)}


@app.get("/driver", dependencies=[Admin])
def driver() -> FileResponse:
    return FileResponse(config.ROOT / "static" / "driver.html")


# ---------- Dashboard ----------
@app.get("/api/hazards", dependencies=[Admin])
def list_hazards(south: Annotated[float, Query()] = -90, north: Annotated[float, Query()] = 90,
                 west: Annotated[float, Query()] = -180, east: Annotated[float, Query()] = 180) -> list[dict]:
    with pool.connection() as conn:
        return conn.execute(
            """SELECT * FROM hazards WHERE status = ANY(%s) AND lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s
               ORDER BY updated_at DESC LIMIT 1000""", (ACTIVE, south, north, west, east)).fetchall()


@app.get("/api/hazards/{hazard_id}", dependencies=[Admin])
def get_hazard(hazard_id: int) -> dict:
    with pool.connection() as conn:
        hazard = conn.execute("SELECT * FROM hazards WHERE id = %s", (hazard_id,)).fetchone()
        if not hazard:
            raise HTTPException(404, "Không có điểm này")
        hazard["events"] = conn.execute(
            """SELECT id, device_id, vehicle_type, event_id, confidence, image_confidence, status, events.speed_kmh,
                      impact_time
               FROM events JOIN devices USING (device_id) WHERE hazard_id = %s ORDER BY impact_time DESC LIMIT 20""", (hazard_id,)).fetchall()
        hazard["images"] = conn.execute(
            """SELECT i.id, i.ai_result, i.ai_confidence, e.device_id FROM event_images i
               JOIN events e ON e.id = i.event_pk WHERE e.hazard_id = %s ORDER BY i.id DESC LIMIT 6""",
            (hazard_id,)).fetchall()
        return hazard


class Review(BaseModel):
    status: Literal["confirmed", "rejected", "fixed"]


@app.patch("/api/hazards/{hazard_id}", dependencies=[Admin])
def review_hazard(hazard_id: int, review: Review) -> dict:
    with pool.connection() as conn:
        row = conn.execute("""UPDATE hazards SET status = %s, reviewed = true, updated_at = now()
                              WHERE id = %s RETURNING *""", (review.status, hazard_id)).fetchone()
    if not row:
        raise HTTPException(404, "Không có điểm này")
    live.publish({"kind": "hazards_changed"})
    return row


@app.get("/api/devices", dependencies=[Admin])
def list_devices() -> list[dict]:
    with pool.connection() as conn:
        return conn.execute(
            """SELECT device_id, vehicle_type, online AND last_seen > now() - make_interval(secs => %s) AS online,
                      last_seen, lat, lon, speed_kmh, heading_deg FROM devices ORDER BY device_id""",
            (config.OFFLINE_AFTER_S,)).fetchall()


@app.get("/api/stats", dependencies=[Admin])
def stats() -> dict:
    with pool.connection() as conn:
        row = conn.execute(
            """SELECT (SELECT count(*) FROM events WHERE received_at > now() - interval '24 hours') AS events_24h,
                      (SELECT count(*) FROM alerts WHERE sent_at > now() - interval '24 hours') AS alerts_24h,
                      (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY process_ms) FROM alerts
                       WHERE sent_at > now() - interval '24 hours') AS alert_ms""").fetchone()
    return row | {"ai_mode": config.AI_MODE, "mqtt": bridge.client.is_connected()}


@app.get("/api/images/{image_id}", dependencies=[Admin])
def get_image(image_id: int) -> FileResponse:
    with pool.connection() as conn:
        row = conn.execute("SELECT path FROM event_images WHERE id = %s", (image_id,)).fetchone()
    if not row or not (path := config.IMAGE_DIR / row["path"]).is_file():
        raise HTTPException(404, "Không có ảnh")
    return FileResponse(path, media_type="image/jpeg")


@app.websocket("/ws/live")
async def ws_live(ws: WebSocket) -> None:
    password = None
    try:
        login = await basic(ws)     # trình duyệt gửi lại thông tin đăng nhập của trang
        password = login.password if login else None
    except HTTPException:
        pass
    cookie = ws.cookies.get(SESSION_COOKIE)
    session = cookie is not None and secrets.compare_digest(cookie.encode(), SESSION_TOKEN.encode())
    origin = ws.headers.get("origin")
    same_origin = not origin or origin.split("//")[-1] == ws.headers.get("host")
    how = f"header Authorization: {'có' if password else 'không'}, cookie phiên: {'đúng' if session else 'không'}"
    if not (session or allowed(ws, password)) or not same_origin:
        log.warning("Từ chối /ws/live (%s, Origin %s)", how, "khớp" if same_origin else "lạ")
        await ws.close(1008)
        return
    log.warning("Mở /ws/live (%s)", how)
    await ws.accept()
    q: asyncio.Queue = asyncio.Queue(maxsize=500)
    live.queues.add(q)

    async def push():
        while True:
            await ws.send_json(await q.get())

    task = asyncio.create_task(push())
    try:
        while True:
            await ws.receive_text()     # chỉ để biết khi trình duyệt đóng
    except WebSocketDisconnect:
        pass
    finally:
        live.queues.discard(q)
        task.cancel()


@app.get("/health")
def health() -> dict:
    try:
        with pool.connection(timeout=2) as conn:
            conn.execute("SELECT 1")
        db = True
    except Exception:
        db = False
    mqtt_ok = bridge.client.is_connected()
    return {"ok": db and mqtt_ok, "database": db, "mqtt": mqtt_ok, "queue": bridge.inbox.qsize()}


@app.get("/", dependencies=[Admin])
def dashboard(request: Request) -> FileResponse:
    page = FileResponse(config.ROOT / "static" / "index.html")
    give_session(request, page)     # trả thẳng FileResponse thì cookie đặt trong admin() không đi kèm
    return page


app.mount("/static", StaticFiles(directory=config.ROOT / "static"), name="static")
