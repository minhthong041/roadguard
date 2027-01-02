"""Trình duyệt thường không cho tốc độ và hướng (coords.speed = null): trang phải tự tính từ vị trí."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parent.parent / "static" / "driver.js"
LAT, LON, M_LON = 10.85, 106.78, 109_300


def motion(*fixes):
    """fixes: (mét về phía đông, mili giây, speed m/s, heading)."""
    data = [{"lat": LAT, "lon": LON + m / M_LON, "t": t, "speed": v, "heading": h} for m, t, v, h in fixes]
    code = (f"const {{motion}} = require({json.dumps(str(JS))}); let s = null;"
            f"for (const f of {json.dumps(data)}) s = motion(s, f); console.log(JSON.stringify(s))")
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="máy không có Node")


def test_speed_and_heading_are_computed_from_positions():
    s = motion((0, 0, None, None), (10, 1000, None, None))
    assert s["speed_kmh"] == pytest.approx(36, rel=0.02) and s["heading_deg"] == pytest.approx(90, abs=1)


def test_small_steps_accumulate():
    s = motion(*[(m * 3, m * 1000, None, None) for m in range(4)])
    assert s["speed_kmh"] == pytest.approx(10.8, rel=0.02) and s["heading_deg"] == pytest.approx(90, abs=1)


def test_standing_still_keeps_last_heading():
    s = motion((0, 0, None, None), (10, 1000, None, None), (11, 5000, None, None))
    assert s["speed_kmh"] == 0 and s["heading_deg"] == pytest.approx(90, abs=1)


def test_values_from_gps_are_used_when_present():
    s = motion((0, 0, 5, 180))
    assert s["speed_kmh"] == 18 and s["heading_deg"] == 180
