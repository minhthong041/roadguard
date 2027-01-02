"""Báo qua Telegram khi một xe tới gần điểm nguy hiểm (việc 20).

Lấy chat id: nhắn một tin cho bot rồi chạy  python -m app.telegram
"""
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import config

log = logging.getLogger(__name__)
REPEAT_AFTER_S = 600        # cùng xe, cùng điểm: không nhắn lại trong 10 phút


class Bot:
    """alert() không chờ mạng: tin được gửi ở luồng riêng để không làm chậm cảnh báo cho xe."""

    def __init__(self, token: str, chat_id: str, api: str = "https://api.telegram.org",
                 post=httpx.post, clock=time.monotonic):
        self.url = f"{api}/bot{token}/sendMessage"
        self.enabled = bool(token and chat_id)
        self.chat_id, self.post, self.clock = chat_id, post, clock
        self.sent: dict[tuple[str, int], float] = {}
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="telegram")

    def alert(self, alert: dict) -> None:
        if self.enabled:
            self.worker.submit(self._send, alert)

    def wait(self) -> None:
        """Chờ gửi xong các tin đang xếp hàng."""
        self.worker.submit(lambda: None).result()

    def _send(self, alert: dict) -> None:
        key, now = (alert["device_id"], alert["hazard_id"]), self.clock()
        if key in self.sent and now - self.sent[key] < REPEAT_AFTER_S:
            return
        text = (f"⚠ {alert['message']}\nXe: {alert['device_id']}\n"
                f"https://maps.google.com/?q={alert['lat']},{alert['lon']}")
        # Không ghi URL hay nội dung lỗi của httpx vì trong đó có token
        try:
            status = self.post(self.url, json={"chat_id": self.chat_id, "text": text}, timeout=5).status_code
        except Exception as e:
            log.warning("Không gửi được Telegram: %s", type(e).__name__)
            return
        if status != 200:
            log.warning("Telegram trả về lỗi %s", status)
            return
        self.sent[key] = now


def chat_ids(updates: dict) -> dict[int, str]:
    chats = (u["message"]["chat"] for u in updates.get("result", []) if "message" in u)
    return {c["id"]: c.get("title") or c.get("first_name", "") for c in chats}


def main() -> None:
    saved = config.ROOT / "data" / "secrets.json"
    token = config.TELEGRAM_TOKEN or (json.loads(saved.read_text()) if saved.exists() else {}).get("telegram_token")
    if not token:
        raise SystemExit(f'Chưa có token. Thêm "telegram_token" vào {saved}')
    try:
        r = httpx.get(f"{config.TELEGRAM_API}/bot{token}/getUpdates", timeout=10)
    except httpx.HTTPError as e:
        raise SystemExit(f"Không kết nối được Telegram: {type(e).__name__}")
    if r.status_code != 200:
        raise SystemExit(f"Telegram trả về lỗi {r.status_code}, kiểm tra lại token")
    found = chat_ids(r.json())
    if not found:
        raise SystemExit("Chưa thấy tin nhắn nào. Nhắn một tin cho bot rồi chạy lại.")
    for chat_id, name in found.items():
        print(f"chat id {chat_id}  ({name})")


if __name__ == "__main__":
    main()
