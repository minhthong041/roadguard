"""Gọi AI ảnh. Kết quả: ("pothole", điểm) | ("clear", None) | ("error", None)."""
import base64
import logging

import httpx

from . import config

log = logging.getLogger("roadguard.vision")


def detect(image: bytes, filename: str) -> tuple[str, float | None]:
    if config.AI_MODE == "fake":
        # Không nhận diện gì cả: xe ảo ghi sẵn đáp án trong tên file để trình diễn luồng xử lý
        return ("pothole", 0.8) if "co_o_ga" in filename else ("clear", None)
    if config.AI_MODE != "roboflow":
        return "error", None
    try:
        r = httpx.post(config.AI_URL, params={"api_key": config.AI_KEY}, content=base64.b64encode(image),
                       headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=config.AI_TIMEOUT_S)
        r.raise_for_status()
        scores = [float(p["confidence"]) for p in r.json()["predictions"]]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        log.warning("AI ảnh không trả kết quả: %s", type(e).__name__)   # không ghi URL vì có khóa API
        return "error", None
    return ("pothole", max(scores)) if scores else ("clear", None)
