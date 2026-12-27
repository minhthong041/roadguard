"""Cầu nối MQTT. Bản tin chỉ được xác nhận (PUBACK) sau khi đã ghi vào CSDL."""
import json
import logging
import queue
import re
import threading
import time

import paho.mqtt.client as mqtt
import psycopg
from psycopg_pool import ConnectionPool
from pydantic import ValidationError

from . import config
from .engine import Engine, Event, Heartbeat

log = logging.getLogger("roadguard.mqtt")


class Bridge:
    def __init__(self, pool: ConnectionPool, notify):
        self.pool = pool
        self.engine = Engine(self.send_alert, notify)
        self.inbox: queue.Queue = queue.Queue()
        # Phiên cố định: broker giữ sự kiện QoS 1 trong lúc máy chủ tắt
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="roadguard-server",
                                  clean_session=False, manual_ack=True)
        if config.MQTT_USER:
            self.client.username_pw_set(config.MQTT_USER, config.MQTT_PASSWORD)
        if config.MQTT_TLS:
            self.client.tls_set()
        self.client.reconnect_delay_set(1, 30)
        self.client.on_connect = self._on_connect
        self.client.on_message = lambda c, u, m: self.inbox.put((m, time.perf_counter()))
        self.worker = threading.Thread(target=self._work, name="mqtt-worker", daemon=True)

    def start(self) -> None:
        self.worker.start()
        self.client.connect_async(config.MQTT_HOST, config.MQTT_PORT, keepalive=30)
        self.client.loop_start()

    def stop(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()
        self.inbox.put(None)
        self.worker.join(timeout=5)

    def _on_connect(self, client, userdata, flags, reason, properties) -> None:
        if reason.is_failure:
            log.error("Broker từ chối kết nối: %s", reason)
            return
        client.subscribe([("roadguard/+/status", 1), ("roadguard/+/heartbeat", 0), ("roadguard/+/event", 1)])
        log.info("Đã kết nối broker MQTT")

    def send_alert(self, device_id: str, body: dict) -> None:
        self.client.publish(f"roadguard/{device_id}/alert", json.dumps(body, ensure_ascii=False), qos=1)

    def _work(self) -> None:
        while (item := self.inbox.get()) is not None:
            message, received = item
            while True:
                try:
                    self._handle(message, received)
                    break
                except (psycopg.OperationalError, psycopg.InterfaceError):
                    if message.qos == 0:    # nhịp tim cũ không còn giá trị
                        break
                    log.warning("CSDL chưa sẵn sàng, thử lại sau 1 giây")
                    time.sleep(1)
                except Exception:
                    log.exception("Bỏ qua bản tin lỗi ở %s", message.topic)
                    break
            if message.qos:
                self.client.ack(message.mid, message.qos)

    def _handle(self, message, received: float) -> None:
        _, device_id, kind = message.topic.split("/")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", device_id):
            log.warning("Bỏ qua mã thiết bị không hợp lệ")
            return
        try:
            with self.pool.connection() as conn:
                if kind == "heartbeat":
                    self.engine.heartbeat(conn, device_id, Heartbeat.model_validate_json(message.payload), received)
                elif kind == "event":
                    self.engine.event(conn, device_id, Event.model_validate_json(message.payload))
                elif kind == "status":
                    self.engine.status(conn, device_id, message.payload == b"online")
        except ValidationError as e:
            log.warning("Bản tin sai định dạng từ %s/%s: %s lỗi", device_id, kind, e.error_count())
