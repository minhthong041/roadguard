"""Đăng ký thiết bị, chọn loại xe và cấp token gửi ảnh:

  python -m app.add_device RG01              xe máy (thiết bị đã có thì giữ nguyên loại xe)
  python -m app.add_device RG02 car          ô tô
"""
import hashlib
import re
import secrets
import sys

import psycopg

from . import config


def add_device(conn: psycopg.Connection, device_id: str, token: str | None = None, vehicle: str | None = None) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", device_id):
        raise ValueError("Mã thiết bị chỉ gồm chữ, số, dấu - và _")
    if vehicle not in (None, "motorbike", "car"):
        raise ValueError("Loại xe là motorbike hoặc car")
    token = token or secrets.token_urlsafe(24)
    conn.execute("""INSERT INTO devices (device_id, token_hash, vehicle_type)
                    VALUES (%(id)s, %(hash)s, COALESCE(%(vehicle)s, 'motorbike'))
                    ON CONFLICT (device_id) DO UPDATE SET token_hash = EXCLUDED.token_hash,
                      vehicle_type = COALESCE(%(vehicle)s, devices.vehicle_type)""",
                 {"id": device_id, "hash": hashlib.sha256(token.encode()).hexdigest(), "vehicle": vehicle})
    return token


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):     # Windows dùng cp1252 khi output vào file, không in được tiếng Việt
        stream.reconfigure(encoding="utf-8")
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    with psycopg.connect(config.DATABASE_URL) as c:
        print("Token (chỉ hiện một lần):", add_device(c, sys.argv[1], vehicle=sys.argv[2] if len(sys.argv) == 3 else None))
