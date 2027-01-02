"""Xử lý sự kiện và nhịp tim: gom cụm, kết hợp ảnh, kiểm tra vùng cảnh báo."""
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Literal

import psycopg
from pydantic import BaseModel, Field

from . import config, logic

NAMES = {"pothole": "Ổ gà", "speed_bump": "Gờ giảm tốc", "bad_road": "Đường xấu"}
ACTIVE = ["pending", "suspect", "confirmed"]

Lat = Annotated[float, Field(ge=-90, le=90)]
Lon = Annotated[float, Field(ge=-180, le=180)]


class Heartbeat(BaseModel):
    lat: Lat
    lon: Lon
    speed_kmh: float = Field(ge=0, le=300)
    heading_deg: float = Field(ge=0, le=360)
    sent_at: int | None = None      # ms, chỉ dùng để đo độ trễ


class Event(BaseModel):
    event_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    type: Literal["pothole", "speed_bump", "bad_road"]
    confidence: float = Field(ge=0, le=1)
    lat: Lat
    lon: Lon
    gps_ok: bool = True
    speed_kmh: float | None = None
    heading_deg: float | None = None
    impact_time: int = Field(ge=0, le=4_102_444_800_000)    # ms, đến năm 2100


def warning_text(kind: str, confirmed: bool, dist: float) -> str:
    name = NAMES[kind]
    return (name if confirmed else f"Có thể có {name.lower()}") + f" {round(dist / 10) * 10} m"


class Engine:
    """send(topic_con, device_id, nội dung) gửi MQTT; notify(nội dung) đẩy ra dashboard."""

    def __init__(self, send: Callable[[str, dict], None], notify: Callable[[dict], None]):
        self.send, self.notify = send, notify
        self._hazard_lock = threading.Lock()    # luồng MQTT và luồng AI cùng cập nhật điểm nguy hiểm

    # ---------- Trạng thái ----------
    def status(self, conn: psycopg.Connection, device_id: str, online: bool) -> None:
        conn.execute(
            """INSERT INTO devices (device_id, online, last_seen) VALUES (%s, %s, now())
               ON CONFLICT (device_id) DO UPDATE SET online = EXCLUDED.online, last_seen = now()""",
            (device_id, online))
        self.notify({"kind": "devices_changed"})

    # ---------- Sự kiện ----------
    def event(self, conn: psycopg.Connection, device_id: str, e: Event) -> bool:
        """Trả về False nếu là bản tin trùng."""
        with self._hazard_lock, conn.transaction():
            conn.execute("INSERT INTO devices (device_id) VALUES (%s) ON CONFLICT DO NOTHING", (device_id,))
            row = conn.execute(
                """INSERT INTO events (device_id, event_id, type, confidence, lat, lon, gps_ok,
                                       speed_kmh, heading_deg, impact_time)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (device_id, event_id) DO NOTHING RETURNING id""",
                (device_id, e.event_id, e.type, e.confidence, e.lat, e.lon, e.gps_ok, e.speed_kmh,
                 e.heading_deg, datetime.fromtimestamp(e.impact_time / 1000, UTC))).fetchone()
            if row is None:
                return False
            if e.gps_ok:        # vị trí không chắc chắn thì chỉ lưu, không đưa lên bản đồ
                self._regroup(conn, row["id"], new_report=True)
        self.notify({"kind": "hazards_changed"})
        return True

    def image_result(self, conn: psycopg.Connection, event_pk: int, score: float | None, seen: bool) -> None:
        """seen=False: không có kết quả AI (lỗi, quá giờ). score=None: ảnh rõ nhưng không thấy ổ gà."""
        if not seen:
            return
        with self._hazard_lock, conn.transaction():
            row = conn.execute(
                """UPDATE events SET image_confidence = %s, status = %s
                   WHERE id = %s AND type = 'pothole' RETURNING gps_ok""",
                (score, "confirmed" if score is not None else "suspect", event_pk)).fetchone()
            if row and row["gps_ok"]:
                self._regroup(conn, event_pk, new_report=False)
        self.notify({"kind": "hazards_changed"})

    def _regroup(self, conn: psycopg.Connection, event_pk: int, new_report: bool) -> None:
        me = conn.execute("SELECT type, lat, lon FROM events WHERE id = %s", (event_pk,)).fetchone()
        near = conn.execute(
            """SELECT e.id, e.device_id, e.confidence, e.image_confidence, e.status, e.lat, e.lon, e.hazard_id
               FROM events e LEFT JOIN hazards h ON h.id = e.hazard_id
               WHERE e.type = %s AND e.gps_ok AND (h.id IS NULL OR h.status = ANY(%s))
                 AND e.lat BETWEEN %s AND %s AND e.lon BETWEEN %s AND %s""",
            (me["type"], ACTIVE, me["lat"] - config.BOX_DEG, me["lat"] + config.BOX_DEG,
             me["lon"] - config.BOX_DEG, me["lon"] + config.BOX_DEG)).fetchall()
        index = next((i for i, r in enumerate(near) if r["id"] == event_pk), None)
        if index is None:       # điểm đã bị đánh dấu báo nhầm hoặc đã sửa
            return
        group = [near[i] for i in logic.cluster_with([(r["lat"], r["lon"]) for r in near], index)]
        old = conn.execute("SELECT id, reviewed, pass_count, car_pass_count FROM hazards WHERE id = ANY(%s) ORDER BY id",
                           ([r["hazard_id"] for r in group if r["hazard_id"]],)).fetchall()

        devices = {r["device_id"] for r in group}
        best: dict[str, float] = {}
        fused_status = "pending"
        for r in group:
            c, status = logic.fuse(r["confidence"], r["image_confidence"], len(devices))
            best[r["device_id"]] = max(c, best.get(r["device_id"], 0))
            if status == "confirmed":
                fused_status = "confirmed"
        if fused_status == "pending" and any(r["status"] == "suspect" for r in group):
            fused_status = "suspect"
        reviewed = any(h["reviewed"] for h in old)
        fewest = min(old, key=lambda h: h["pass_count"], default=None)
        passes, car_passes = (0, 0) if new_report or not old else (fewest["pass_count"], fewest["car_pass_count"])
        values = {
            "type": me["type"], "status": "confirmed" if reviewed else fused_status, "reviewed": reviewed,
            "lat": sum(r["lat"] for r in group) / len(group), "lon": sum(r["lon"] for r in group) / len(group),
            "confidence": logic.combine_vehicles(list(best.values()), passes, car_passes),
            "reports": len(group), "devices": len(devices), "passes": passes,
            "car_passes": car_passes,
        }
        if old:
            keep, merged = old[0]["id"], [h["id"] for h in old[1:]]
            conn.execute(
                """UPDATE hazards SET status = %(status)s, reviewed = %(reviewed)s, lat = %(lat)s, lon = %(lon)s,
                     confidence = %(confidence)s, report_count = %(reports)s, device_count = %(devices)s,
                     pass_count = %(passes)s, car_pass_count = %(car_passes)s, updated_at = now() WHERE id = %(id)s""", values | {"id": keep})
        else:
            merged = []
            keep = conn.execute(
                """INSERT INTO hazards (type, status, lat, lon, confidence, report_count, device_count)
                   VALUES (%(type)s, %(status)s, %(lat)s, %(lon)s, %(confidence)s, %(reports)s, %(devices)s)
                   RETURNING id""", values).fetchone()["id"]
        conn.execute("UPDATE events SET hazard_id = %s WHERE id = ANY(%s)", (keep, [r["id"] for r in group]))
        if merged:              # báo cáo mới nối hai điểm cũ thành một
            conn.execute("UPDATE alerts SET cleared_at = now() WHERE hazard_id = ANY(%s) AND cleared_at IS NULL",
                         (merged,))
            conn.execute("UPDATE alerts SET hazard_id = %s WHERE hazard_id = ANY(%s)", (keep, merged))
            conn.execute("UPDATE events SET hazard_id = %s WHERE hazard_id = ANY(%s)", (keep, merged))
            conn.execute("DELETE FROM hazards WHERE id = ANY(%s)", (merged,))

    # ---------- Nhịp tim và cảnh báo ----------
    def warning(self, conn: psycopg.Connection, device_id: str, lat: float, lon: float) -> dict | None:
        """Cảnh báo đang hiệu lực gần nhất của thiết bị, khoảng cách tính theo vị trí hiện tại."""
        rows = conn.execute(
            """SELECT z.id, z.type, z.lat, z.lon, z.status FROM alerts a JOIN hazards z ON z.id = a.hazard_id
               WHERE a.device_id = %s AND a.cleared_at IS NULL""", (device_id,)).fetchall()
        if not rows:
            return None
        dist, z = min(((logic.distance_m(lat, lon, z["lat"], z["lon"]), z) for z in rows), key=lambda c: c[0])
        confirmed = z["status"] == "confirmed"
        return {"hazard_id": z["id"], "type": z["type"], "confirmed": confirmed, "distance_m": round(dist, 1),
                "message": warning_text(z["type"], confirmed, dist)}

    def heartbeat(self, conn: psycopg.Connection, device_id: str, hb: Heartbeat, received: float,
                  passive: bool = False) -> None:
        """received: time.perf_counter() lúc bản tin tới máy chủ.
        passive: thiết bị chỉ nhận cảnh báo (điện thoại), không có cảm biến nên đi qua không nói lên điều gì."""
        radius = logic.alert_radius_m(hb.speed_kmh)
        box = max(config.BOX_DEG, radius / 111_000 * 1.05)
        p = hb.model_dump() | {"id": device_id, "box": box, "active": ACTIVE}
        # Gộp ghi vị trí và tìm điểm gần vào một câu lệnh để chỉ tốn một lượt đi về tới CSDL
        near = conn.execute(
            """WITH d AS (
                 INSERT INTO devices (device_id, online, last_seen, lat, lon, speed_kmh, heading_deg)
                 VALUES (%(id)s, true, now(), %(lat)s, %(lon)s, %(speed_kmh)s, %(heading_deg)s)
                 ON CONFLICT (device_id) DO UPDATE SET online = true, last_seen = now(), lat = EXCLUDED.lat,
                   lon = EXCLUDED.lon, speed_kmh = EXCLUDED.speed_kmh, heading_deg = EXCLUDED.heading_deg),
               h AS (
                 INSERT INTO heartbeats (device_id, lat, lon, speed_kmh, heading_deg)
                 VALUES (%(id)s, %(lat)s, %(lon)s, %(speed_kmh)s, %(heading_deg)s))
               SELECT z.id, z.type, z.lat, z.lon, z.status, a.id AS alert_id, a.min_distance_m, a.sent_at
               FROM hazards z
               LEFT JOIN alerts a ON a.hazard_id = z.id AND a.device_id = %(id)s AND a.cleared_at IS NULL
               WHERE a.id IS NOT NULL OR (z.status = ANY(%(active)s)
                 AND z.lat BETWEEN %(lat)s - %(box)s AND %(lat)s + %(box)s
                 AND z.lon BETWEEN %(lon)s - %(box)s AND %(lon)s + %(box)s)""", p).fetchall()
        self.notify({"kind": "position", "device_id": device_id, "lat": hb.lat, "lon": hb.lon,
                     "speed_kmh": hb.speed_kmh, "heading_deg": hb.heading_deg})

        moving = hb.speed_kmh >= 5      # đứng yên thì hướng GPS không đáng tin
        candidates = []
        for z in near:
            dist = logic.distance_m(hb.lat, hb.lon, z["lat"], z["lon"])
            off = logic.angle_diff(hb.heading_deg, logic.bearing_deg(hb.lat, hb.lon, z["lat"], z["lon"]))
            if z["alert_id"]:
                closest = min(dist, z["min_distance_m"])
                passed = moving and off > 90 and dist > 30
                if passed or dist > radius * 1.2 or z["status"] not in ACTIVE:
                    self._clear(conn, device_id, z, closest, passive)
                elif closest < z["min_distance_m"]:
                    conn.execute("UPDATE alerts SET min_distance_m = %s WHERE id = %s", (closest, z["alert_id"]))
            elif moving and dist <= radius and off <= 45:
                candidates.append((dist, z))
        for dist, z in sorted(candidates, key=lambda c: c[0]):
            if self._alert(conn, device_id, z, dist, hb, received):
                break                   # mỗi nhịp tim chỉ báo điểm gần nhất

    def _alert(self, conn, device_id: str, z: dict, dist: float, hb: Heartbeat, received: float) -> bool:
        just_reported = conn.execute(
            """SELECT 1 FROM events WHERE hazard_id = %s AND device_id = %s
               AND received_at > now() - interval '30 seconds' LIMIT 1""", (z["id"], device_id)).fetchone()
        if just_reported:
            return False
        ms = (time.perf_counter() - received) * 1000
        row = conn.execute(
            """INSERT INTO alerts (device_id, hazard_id, distance_m, min_distance_m, process_ms)
               SELECT %s, id, %s, %s, %s FROM hazards WHERE id = %s
               ON CONFLICT DO NOTHING RETURNING id""", (device_id, dist, dist, ms, z["id"])).fetchone()
        if row is None:
            return False
        confirmed = z["status"] == "confirmed"
        text = warning_text(z["type"], confirmed, dist)
        self.send(device_id, {"action": "warn", "alert_id": row["id"], "hazard_id": z["id"], "type": z["type"],
                              "confirmed": confirmed, "distance_m": round(dist, 1), "message": text,
                              "heartbeat_sent_at": hb.sent_at})
        self.notify({"kind": "alert", "device_id": device_id, "hazard_id": z["id"], "message": text,
                     "lat": z["lat"], "lon": z["lon"]})
        return True

    def _clear(self, conn, device_id: str, z: dict, closest: float, passive: bool) -> None:
        conn.execute("UPDATE alerts SET cleared_at = now(), min_distance_m = %s WHERE id = %s",
                     (closest, z["alert_id"]))
        self.send(device_id, {"action": "clear", "alert_id": z["alert_id"], "hazard_id": z["id"]})
        if passive or closest > 20 or z["status"] not in ACTIVE:
            return
        # Xe đã đi sát qua điểm này: nếu không báo lại thì giảm độ tin cậy
        soft = z["type"] == "pothole" and conn.execute(
            "SELECT vehicle_type FROM devices WHERE device_id = %s", (device_id,)).fetchone()["vehicle_type"] == "car"
        with self._hazard_lock:
            changed = conn.execute(
                """UPDATE hazards SET pass_count = pass_count + 1, car_pass_count = car_pass_count + %(soft)s, confidence = confidence * %(k)s,
                     status = CASE WHEN confidence * %(k)s < %(min)s AND NOT reviewed THEN 'expired' ELSE status END,
                     updated_at = now()
                   WHERE id = %(h)s AND NOT EXISTS (SELECT 1 FROM events WHERE hazard_id = %(h)s
                     AND device_id = %(d)s AND received_at >= %(since)s) RETURNING id""",
                {"k": config.CAR_PASS_DECAY if soft else config.PASS_DECAY, "soft": int(soft), "min": config.EXPIRE_BELOW, "h": z["id"], "d": device_id,
                 "since": z["sent_at"]}).fetchone()
        if changed:
            self.notify({"kind": "hazards_changed"})
