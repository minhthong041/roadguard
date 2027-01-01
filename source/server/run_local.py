"""Chạy toàn bộ RoadGuard trên laptop:  python run_local.py

Mặc định chỉ máy này truy cập được. Thêm --lan để ESP32 và điện thoại cùng mạng kết nối;
khi đó dashboard và MQTT dùng mật khẩu trong data/secrets.json.
"""
import argparse
import json
import os
import secrets
import sys

import uvicorn

import local_stack as stack


def load_secrets() -> dict:
    path = stack.ROOT / "data" / "secrets.json"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"mqtt_user": "roadguard", "mqtt_password": secrets.token_urlsafe(12),
                                    "admin_password": secrets.token_urlsafe(12),
                                    "demo_token": secrets.token_urlsafe(24)}, indent=2))
    return json.loads(path.read_text())


def register_demo_cars(token: str) -> None:
    import psycopg

    from app import config
    from app.add_device import add_device
    with psycopg.connect(config.DATABASE_URL) as conn:
        conn.execute((config.ROOT / "schema.sql").read_text(encoding="utf-8"))
        for device_id, vehicle in (("XE01", "motorbike"), ("OTO01", "car"), ("XE02", "motorbike")):
            add_device(conn, device_id, token, vehicle)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):     # output vào file thì Windows dùng bảng mã của máy, không in được tiếng Việt
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lan", action="store_true", help="cho thiết bị cùng mạng kết nối")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--mqtt-port", type=int, default=1883)
    ap.add_argument("--ai", choices=["none", "fake", "roboflow"], default=os.environ.get("AI_MODE", "fake"))
    ap.add_argument("--db", default="roadguard", help="tên CSDL, đổi khi muốn thử tải mà không lẫn dữ liệu demo")
    args = ap.parse_args()
    key, host = load_secrets(), "0.0.0.0" if args.lan else "127.0.0.1"

    started = stack.start_postgres()
    broker = None
    try:
        broker = stack.start_broker(host, args.mqtt_port, key["mqtt_user"], key["mqtt_password"])
        os.environ |= {"DATABASE_URL": stack.create_database(args.db), "MQTT_HOST": "127.0.0.1",
                       "MQTT_PORT": str(args.mqtt_port), "MQTT_USER": key["mqtt_user"],
                       "MQTT_PASSWORD": key["mqtt_password"], "AI_MODE": args.ai,
                       "ADMIN_PASSWORD": key["admin_password"] if args.lan else ""}
        for name in ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID"):
            os.environ.setdefault(name, str(key.get(name.lower(), "")))
        register_demo_cars(key["demo_token"])
        print(f"\n  Dashboard: http://127.0.0.1:{args.port}\n  Dừng: Ctrl+C\n", flush=True)
        uvicorn.run("app.main:app", host=host, port=args.port, log_level="warning")
    finally:
        if broker:
            broker.terminate()
        if started:
            stack.stop_postgres()


if __name__ == "__main__":
    main()
