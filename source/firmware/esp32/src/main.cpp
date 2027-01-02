// Chương trình thử kết nối, chưa dùng cảm biến và GPS thật:
//   - nhịp tim: 1 s khi xe giả đang chạy, 10 s khi đứng yên
//   - nút BOOT: gửi một sự kiện ổ gà tại vị trí hiện tại
//   - Serial: "go <lat> <lon>" cho xe giả chạy qua một điểm, "stop" để dừng
//   - cảnh báo nhận được: in ra Serial và nháy LED
#include <Arduino.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <sys/time.h>
#include <time.h>

#include "alert_set.h"
#include "cam_link.h"
#include "config.h"
#include "mqtt_link.h"
#include "pins.h"
#include "secrets.h"

namespace {

// Xe giả: đặt cách đích 200 m về phía nam, chạy về hướng bắc, quá đích 50 m thì dừng
constexpr double DEFAULT_LAT = 10.8471;
constexpr double DEFAULT_LON = 106.7865;
constexpr double M_PER_DEG_LAT = 111195.0;
constexpr double SIM_SPEED_KMH = 20.0;
constexpr double SIM_START_M = 200.0;
constexpr double SIM_OVERSHOOT_M = 50.0;

double lat = DEFAULT_LAT;
double lon = DEFAULT_LON;
double speedKmh = 0;
double headingDeg = 0;
bool simRunning = false;
double simTargetLat = 0;
uint32_t simStartMs = 0;

uint32_t lastBeat = 0;
bool beatNow = true;  // gửi ngay, không đợi hết chu kỳ

Preferences prefs;

// Cảnh báo đến từ tác vụ MQTT, chép vào hàng đợi để loop() xử lý
constexpr size_t ALERT_MAX = 512;
struct AlertMsg {
    char json[ALERT_MAX];
};
QueueHandle_t alertQueue;
AlertSet openAlerts;  // còn phần tử thì LED nháy

void onAlert(const char* json, size_t len) {
    static AlertMsg msg;  // chỉ tác vụ MQTT dùng
    if (len >= sizeof(msg.json)) {
        Serial.println("Cảnh báo quá dài, bỏ qua");
        return;
    }
    memcpy(msg.json, json, len + 1);
    if (xQueueSend(alertQueue, &msg, 0) != pdTRUE) Serial.println("Hàng đợi cảnh báo đầy, bỏ qua");
}

void handleAlerts() {
    static AlertMsg msg;
    while (xQueueReceive(alertQueue, &msg, 0) == pdTRUE) {
        JsonDocument doc;
        if (deserializeJson(doc, msg.json)) {
            Serial.printf("Cảnh báo sai định dạng: %s\n", msg.json);
            continue;
        }
        const char* action = doc["action"] | "";
        const int64_t id = doc["alert_id"] | static_cast<int64_t>(0);
        if (id <= 0) {
            Serial.printf("Cảnh báo thiếu alert_id: %s\n", msg.json);
        } else if (strcmp(action, "warn") == 0) {
            openAlerts.add(id);
            Serial.printf("CẢNH BÁO: %s\n", doc["message"] | "");
        } else if (strcmp(action, "clear") == 0) {
            openAlerts.remove(id);
            Serial.println(openAlerts.any() ? "Đã qua một điểm, phía trước còn cảnh báo" : "Đã tắt cảnh báo");
        }
    }
    digitalWrite(PIN_LED, openAlerts.any() && (millis() / 200) % 2 == 0 ? HIGH : LOW);
}

// Giờ epoch tính bằng ms, trả về 0 nếu NTP chưa trả lời
uint64_t epochMs() {
    timeval tv;
    gettimeofday(&tv, nullptr);
    if (tv.tv_sec < 1700000000) return 0;
    return static_cast<uint64_t>(tv.tv_sec) * 1000 + tv.tv_usec / 1000;
}

void sendEvent() {
    const uint64_t impact = epochMs();
    if (impact == 0) {
        Serial.println("Sự kiện: chưa có giờ (NTP), không gửi. Kiểm tra WiFi có Internet");
        return;
    }
    if (!mqttConnected()) {
        Serial.println("Sự kiện: chưa nối MQTT, không gửi");
        return;
    }

    // Lưu số đếm trước khi gửi để khởi động lại không lặp event_id
    const uint32_t count = prefs.getUInt("evt", 0) + 1;
    if (prefs.putUInt("evt", count) == 0) {
        Serial.println("Sự kiện: không ghi được NVS, không gửi");
        return;
    }
    char eventId[16];
    snprintf(eventId, sizeof(eventId), "EV%04u", static_cast<unsigned>(count));

    JsonDocument doc;
    doc["event_id"] = eventId;
    doc["device_id"] = DEVICE_ID;
    doc["type"] = "pothole";
    doc["confidence"] = 0.8;
    doc["lat"] = lat;
    doc["lon"] = lon;
    doc["speed_kmh"] = speedKmh;
    doc["heading_deg"] = headingDeg;
    doc["impact_time"] = impact;
    char payload[256];
    serializeJson(doc, payload);

    // Báo camera trước khi gửi MQTT: khoảng ảnh tính ngược từ lúc CAM nhận lệnh.
    // Thử bằng nút: coi lúc nhấn là va chạm, đã trôi qua đúng thời gian chống dội
    camCapture(eventId, capWindow(BUTTON_DEBOUNCE_MS, CAM_DISTANCE_M, speedKmh));

    if (mqttPublish("event", payload, 1)) {
        Serial.printf("Đã gửi sự kiện %s tại %.6f %.6f\n", eventId, lat, lon);
    } else {
        Serial.printf("Sự kiện %s: gửi lỗi\n", eventId);
    }
}

void handleButton() {
    static bool lastRaw = HIGH;
    static bool stable = HIGH;
    static uint32_t changedAt = 0;

    const bool raw = digitalRead(PIN_BUTTON);
    if (raw != lastRaw) {
        lastRaw = raw;
        changedAt = millis();
    }
    // Chỉ nhận mức đã giữ yên, nên một lần nhấn (kể cả giữ lâu) chỉ ra một sự kiện
    if (raw != stable && millis() - changedAt >= BUTTON_DEBOUNCE_MS) {
        stable = raw;
        if (stable == LOW) sendEvent();
    }
}

void stopSim() {
    simRunning = false;
    speedKmh = 0;
    beatNow = true;
    Serial.printf("Xe giả: dừng tại %.6f %.6f\n", lat, lon);
}

void startSim(double targetLat, double targetLon) {
    openAlerts.clear();  // bỏ cảnh báo còn kẹt nếu bản tin "clear" bị mất
    simRunning = true;
    simTargetLat = targetLat;
    simStartMs = millis();
    lat = targetLat - SIM_START_M / M_PER_DEG_LAT;
    lon = targetLon;
    speedKmh = SIM_SPEED_KMH;
    headingDeg = 0;
    beatNow = true;
    Serial.printf("Xe giả: chạy tới %.6f %.6f, còn %.0f m\n", targetLat, targetLon, SIM_START_M);
    if (!mqttConnected()) Serial.println("Chú ý: chưa nối MQTT, máy chủ chưa nhận được vị trí");
}

void updateSim() {
    if (!simRunning) return;
    double travelled = SIM_SPEED_KMH / 3.6 * (millis() - simStartMs) / 1000.0;
    const bool done = travelled >= SIM_START_M + SIM_OVERSHOOT_M;
    if (done) travelled = SIM_START_M + SIM_OVERSHOOT_M;
    lat = simTargetLat + (travelled - SIM_START_M) / M_PER_DEG_LAT;
    if (done) stopSim();
}

void sendHeartbeat() {
    const uint32_t interval = simRunning ? BEAT_MOVING_MS : BEAT_IDLE_MS;
    if (!mqttConnected() || (!beatNow && millis() - lastBeat < interval)) return;
    lastBeat = millis();
    beatNow = false;

    JsonDocument doc;
    doc["lat"] = lat;
    doc["lon"] = lon;
    doc["speed_kmh"] = speedKmh;
    doc["heading_deg"] = headingDeg;
    const uint64_t now = epochMs();
    if (now != 0) doc["sent_at"] = now;  // máy chủ cho phép thiếu
    char payload[192];
    serializeJson(doc, payload);
    mqttPublish("heartbeat", payload, 0);
}

// Đọc đúng hai số sau "go "
bool parseTarget(const char* text, double& outLat, double& outLon) {
    char* end;
    outLat = strtod(text, &end);
    if (end == text) return false;
    const char* second = end;
    outLon = strtod(second, &end);
    if (end == second) return false;
    while (*end == ' ') ++end;
    return *end == '\0' && outLat >= -89 && outLat <= 89 && outLon >= -180 && outLon <= 180;
}

void handleLine(const char* line) {
    double targetLat, targetLon;
    if (strcmp(line, "stop") == 0) {
        stopSim();
    } else if (strncmp(line, "go ", 3) == 0 && parseTarget(line + 3, targetLat, targetLon)) {
        startSim(targetLat, targetLon);
    } else {
        Serial.println("Lệnh: go <lat> <lon>  (ví dụ: go 10.8471 106.7865)  |  stop");
    }
}

void handleSerial() {
    static char line[64];
    static size_t len = 0;
    while (Serial.available()) {
        const char c = static_cast<char>(Serial.read());
        // send_on_enter có thể gửi kèm cả ký tự xóa trong dòng
        if (c == '\b' || c == 0x7f) {
            if (len > 0) --len;
            continue;
        }
        if (c != '\n' && c != '\r') {
            if (len < sizeof(line) - 1) line[len++] = c;
            continue;
        }
        if (len == 0) continue;
        line[len] = '\0';
        len = 0;
        handleLine(line);
    }
}

}  // namespace

void setup() {
    Serial.begin(115200);
    pinMode(PIN_BUTTON, INPUT_PULLUP);
    pinMode(PIN_LED, OUTPUT);
    prefs.begin("roadguard", false);
    camBegin();
    alertQueue = xQueueCreate(4, sizeof(AlertMsg));
    mqttBegin(onAlert);
    configTime(0, 0, "pool.ntp.org", "time.google.com");  // UTC, tự đồng bộ khi có mạng
}

void loop() {
    mqttLoop();
    handleAlerts();
    camLoop();
    handleSerial();
    handleButton();
    updateSim();
    sendHeartbeat();
    delay(10);
}
