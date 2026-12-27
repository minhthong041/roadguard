"""PostgreSQL và broker MQTT riêng cho laptop, không đụng tới dịch vụ có sẵn trên máy."""
import asyncio
import hmac
import logging
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PG_DATA = ROOT / "data" / "pg"
PG_PORT = 55432


def pg_bin(name: str) -> str:
    if os.environ.get("PG_BIN"):
        return str(Path(os.environ["PG_BIN"]) / name)
    found = sorted(Path("C:/Program Files/PostgreSQL").glob(f"*/bin/{name}.exe"),
                   key=lambda p: int(p.parts[-3]) if p.parts[-3].isdigit() else 0)
    return str(found[-1]) if found else name


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_postgres() -> bool:
    """Trả về True nếu lần gọi này đã bật PostgreSQL."""
    if port_open(PG_PORT):
        return False
    if not (PG_DATA / "PG_VERSION").exists():
        PG_DATA.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([pg_bin("initdb"), "-D", str(PG_DATA), "-U", "roadguard", "-A", "trust", "-E", "UTF8",
                        "--locale=C"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([pg_bin("pg_ctl"), "-D", str(PG_DATA), "-l", str(PG_DATA.parent / "pg.log"), "-w", "start",
                    "-o", f"-p {PG_PORT} -c listen_addresses=127.0.0.1"],
                   check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def stop_postgres() -> None:
    subprocess.run([pg_bin("pg_ctl"), "-D", str(PG_DATA), "-m", "fast", "-w", "stop"], stdout=subprocess.DEVNULL)


def create_database(name: str) -> str:
    import psycopg
    from psycopg import sql
    with psycopg.connect(f"postgresql://roadguard@127.0.0.1:{PG_PORT}/postgres", autocommit=True) as c:
        if not c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return f"postgresql://roadguard@127.0.0.1:{PG_PORT}/{name}"


def start_broker(host: str, port: int, user: str = "", password: str = "") -> subprocess.Popen:
    if port_open(port):
        raise RuntimeError(f"Cổng {port} đang có chương trình khác dùng. Tắt bản RoadGuard cũ hoặc đổi cổng.")
    env = os.environ | {"BROKER_USER": user, "BROKER_PASSWORD": password}
    p = subprocess.Popen([sys.executable, str(ROOT / "local_stack.py"), host, str(port)], env=env)
    for _ in range(100):
        if port_open(port):
            return p
        if p.poll() is not None:
            break
        time.sleep(0.1)
    p.kill()
    raise RuntimeError(f"Không bật được broker MQTT ở cổng {port}")


# ---------- Tiến trình broker ----------
async def _broker(host: str, port: int) -> None:
    from amqtt.broker import Broker
    from amqtt.plugins.base import BaseAuthPlugin

    class Login(BaseAuthPlugin):
        async def authenticate(self, *, session):
            user, password = os.environ.get("BROKER_USER", ""), os.environ.get("BROKER_PASSWORD", "")
            if not user:
                return True
            return hmac.compare_digest(f"{session.username}:{session.password}".encode(),
                                       f"{user}:{password}".encode())

    sys.modules["roadguard_broker"] = sys.modules["__main__"]
    sys.modules["__main__"].Login = Login
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"{host}:{port}"}},
                     "plugins": {"roadguard_broker.Login": {}}})
    await broker.start()
    await asyncio.Event().wait()


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    try:
        asyncio.run(_broker(sys.argv[1], int(sys.argv[2])))
    except KeyboardInterrupt:
        pass
