"""Windows dùng cp1252 khi output vào file hoặc chạy nền, các lệnh vẫn phải in được tiếng Việt."""
import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest

SERVER = Path(__file__).resolve().parent.parent
CAR = SERVER.parent / "virtual_car"
sys.path.insert(0, str(SERVER))
import local_stack as stack  # noqa: E402


def run(cwd, *args, **env):
    env = os.environ | {"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"} | env
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, timeout=60)


@pytest.fixture
def db_url():
    started = stack.start_postgres()
    url = stack.create_database("roadguard_test_cp1252")
    with psycopg.connect(url) as c:
        c.execute((SERVER / "schema.sql").read_text(encoding="utf-8"))
        c.execute("DELETE FROM devices")
    yield url
    if started:
        stack.stop_postgres()


def test_add_device_prints_and_saves_token(db_url):
    r = run(SERVER, "-m", "app.add_device", "RG01", DATABASE_URL=db_url)
    assert r.returncode == 0, r.stderr.decode(errors="replace")
    assert "Token (chỉ hiện một lần):" in r.stdout.decode("utf-8")
    with psycopg.connect(db_url) as c:
        assert c.execute("SELECT count(*) FROM devices WHERE device_id = 'RG01'").fetchone()[0] == 1


def test_virtual_car_help():
    r = run(CAR, "xe_ao.py", "--help")
    assert r.returncode == 0, r.stderr.decode(errors="replace")
    assert "Xe ảo RoadGuard" in r.stdout.decode("utf-8")


def test_virtual_car_demo_prints_title():
    """Không bật broker: demo in tiêu đề rồi dừng vì không kết nối được, đủ để thử phần in."""
    r = run(CAR, "xe_ao.py", "demo", MQTT_HOST="127.0.0.1", MQTT_PORT="1")
    assert "UnicodeEncodeError" not in r.stderr.decode(errors="replace")
    assert "Xe máy chỉ có cảm biến rung" in r.stdout.decode("utf-8")
