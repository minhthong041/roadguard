"""Bot Telegram (việc 20): chỉ phần gọi Telegram được thay bằng hàm giả."""
import httpx

from app.telegram import Bot, chat_ids

ALERT = {"kind": "alert", "device_id": "XE01", "hazard_id": 7, "message": "Ổ gà 100 m", "lat": 10.85, "lon": 106.78}


class Fake:
    def __init__(self, status=200):
        self.status, self.calls, self.now = status, [], 0.0

    def post(self, url, json, timeout):
        self.calls.append((url, json))
        return httpx.Response(self.status, request=httpx.Request("POST", url))

    def send(self, *alerts, token="TOKEN-BI-MAT", chat_id="42", times=()):
        bot = Bot(token, chat_id, post=self.post, clock=lambda: self.now)
        for i, a in enumerate(alerts):
            self.now = times[i] if times else 0.0
            bot.alert(a)
            bot.wait()
        return [body["text"] for _, body in self.calls]


def test_alert_sends_message_with_map_link():
    fake = Fake()
    [text] = fake.send(ALERT)
    assert "Ổ gà 100 m" in text and "XE01" in text and "https://maps.google.com/?q=10.85,106.78" in text
    url, body = fake.calls[0]
    assert url == "https://api.telegram.org/botTOKEN-BI-MAT/sendMessage" and body["chat_id"] == "42"


def test_same_vehicle_and_hazard_is_not_repeated_for_ten_minutes():
    assert len(Fake().send(ALERT, ALERT, times=(0, 599))) == 1
    assert len(Fake().send(ALERT, ALERT, times=(0, 601))) == 2


def test_other_hazard_or_other_vehicle_is_sent():
    assert len(Fake().send(ALERT, ALERT | {"hazard_id": 8}, ALERT | {"device_id": "XE02"})) == 3


def test_without_token_or_chat_id_nothing_is_sent():
    assert Fake().send(ALERT, token="") == []
    assert Fake().send(ALERT, chat_id="") == []


def test_telegram_error_is_logged_without_token_and_retried_next_time(caplog):
    assert len(Fake(status=502).send(ALERT, ALERT)) == 2
    assert "502" in caplog.text and "TOKEN-BI-MAT" not in caplog.text


def test_chat_ids_from_updates():
    updates = {"result": [{"message": {"chat": {"id": 42, "first_name": "Thủy"}}},
                          {"message": {"chat": {"id": 42, "first_name": "Thủy"}}},
                          {"message": {"chat": {"id": -5, "title": "Nhóm RoadGuard"}}},
                          {"edited_message": {}}]}
    assert chat_ids(updates) == {42: "Thủy", -5: "Nhóm RoadGuard"}
