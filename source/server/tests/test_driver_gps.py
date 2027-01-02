"""GPS ngừng cập nhật thì trang không được gửi lại vị trí cũ rồi báo "Đường phía trước ổn"."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parent.parent / "static" / "driver.js"

# Trình duyệt giả: đồng hồ tự chỉnh, mỗi tick() là một giây của setInterval
PAGE = """
const els = {};
const $ = (id) => els[id] ??= {};
let now = 1000000, tick, onPos, sent = 0;
Date.now = () => now;
globalThis.window = { isSecureContext: true };
globalThis.document = { getElementById: $, body: {}, addEventListener() {} };
globalThis.localStorage = { getItem: () => "DT-test", setItem() {} };
Object.defineProperty(globalThis, "navigator", { value: { geolocation: {
  watchPosition: (ok) => { onPos = ok; return 1; }, clearWatch() {} } } });
globalThis.setInterval = (f) => { tick = f; return 1; };
globalThis.clearInterval = () => {};
globalThis.fetch = async () => { sent++; return { ok: true, json: async () => ({ warning: null }) }; };
require(%s);
const fix = () => onPos({ timestamp: now, coords: { latitude: 10.85, longitude: 106.78, speed: 10, heading: 90 } });
const run = async (seconds) => { for (let i = 0; i < seconds; i++) { now += 1000; await tick(); } };
(async () => {
  $("start").onclick();
  fix();
  await run(60);
  const lost = { sent, message: $("message").textContent, status: $("status").textContent };
  fix();
  await run(1);
  console.log(JSON.stringify({ lost, back: { sent, message: $("message").textContent } }));
})();
"""


@pytest.mark.skipif(not shutil.which("node"), reason="máy không có Node")
def test_stale_position_is_not_sent_and_page_shows_gps_lost():
    out = subprocess.run(["node", "-e", PAGE % json.dumps(str(JS))], capture_output=True,
                         encoding="utf-8", check=True).stdout
    r = json.loads(out)
    assert r["lost"]["sent"] <= 5
    assert r["lost"]["message"] == "Mất GPS" and "km/h" not in r["lost"]["status"]
    assert r["back"] == {"sent": r["lost"]["sent"] + 1, "message": "Đường phía trước ổn"}
