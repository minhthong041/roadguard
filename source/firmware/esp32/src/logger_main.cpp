// Chế độ thu dữ liệu: ghi rung 100 Hz, GPS và nhãn vào CSV trên thẻ nhớ.
//   - Tự bắt đầu ghi khi GPS có vị trí lần đầu
//   - Giữ nút 3 trong 3 giây: dừng ghi, hoặc ghi lượt mới (kể cả khi chưa có GPS)
//   - Nút 1 ổ gà, nút 2 gờ giảm tốc, nút 3 bật/tắt đường xấu
//   - LED nháy ngắn mỗi giây: đang ghi. Sáng liên tục: đang đánh dấu đường xấu
#include <Arduino.h>
#include <Wire.h>

#include <atomic>

#include "data_logger.h"
#include "display_buzzer.h"
#include "gps.h"
#include "imu.h"
#include "label_buttons.h"
#include "pins.h"
#include "sample.h"

namespace {

constexpr uint32_t SAMPLE_MS = 10;       // 100 Hz
constexpr size_t QUEUE_SAMPLES = 400;    // 4 giây, đủ chờ khi thẻ nhớ bị khựng
constexpr uint32_t DISPLAY_MS = 500;
constexpr uint32_t CARD_RETRY_MS = 3000;
constexpr uint32_t GPS_LOST_MS = 2500;
constexpr int IMU_RETRY_SAMPLES = 20;    // lỗi liên tục 0,2 giây thì cài đặt lại cảm biến

QueueHandle_t samples;
const int BUTTONS[3] = {PIN_BUTTON_1, PIN_BUTTON_2, PIN_BUTTON_3};
int idleLevel[3];  // mức của từng nút lúc không bấm, đọc khi khởi động

// Vị trí mới do loop() đọc, chờ gắn vào mẫu rung kế tiếp
portMUX_TYPE gpsLock = portMUX_INITIALIZER_UNLOCKED;
GpsFix pendingFix;
bool hasPendingFix = false;

// Tác vụ lấy mẫu ghi, loop() đọc
std::atomic<bool> recording{false};
std::atomic<bool> pressEvent{false};
std::atomic<bool> holdEvent{false};
std::atomic<bool> roughOn{false};
std::atomic<bool> imuOk{false};
std::atomic<uint8_t> currentLabel{0};
std::atomic<uint32_t> lost{0};  // mẫu bị mất trong lượt ghi này

GpsParser gps;
uint64_t epochOffsetMs = 0;  // giờ UTC trừ millis()
uint32_t lastFixAt = 0;
bool wantRecording = false;
bool cardError = false;
uint32_t lastCardTry = 0;

// Nhân 1, ưu tiên cao hơn loop(), để ghi thẻ hay vẽ màn hình không làm lệch nhịp 10 ms
void sampleTask(void*) {
    LabelButtons buttons;
    int failures = 0;
    TickType_t wake = xTaskGetTickCount();
    for (;;) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(SAMPLE_MS));
        Sample s;
        s.ms = millis();

        bool pressed[3];
        for (int i = 0; i < 3; ++i) pressed[i] = digitalRead(BUTTONS[i]) != idleLevel[i];
        s.label = buttons.update(pressed, s.ms);
        currentLabel = s.label;
        roughOn = buttons.rough();
        if (buttons.newPress()) pressEvent = true;
        if (buttons.held()) holdEvent = true;

        const bool ok = imuRead(s.accel, s.gyro);
        if (ok) {
            failures = 0;
        } else if (++failures % IMU_RETRY_SAMPLES == 0) {
            imuBegin();
        }
        imuOk = ok;
        if (!recording) continue;
        if (!ok) {
            ++lost;
            continue;
        }

        portENTER_CRITICAL(&gpsLock);
        if (hasPendingFix) {
            s.gps = pendingFix;
            s.hasGps = true;
            hasPendingFix = false;
        }
        portEXIT_CRITICAL(&gpsLock);
        if (xQueueSend(samples, &s, 0) != pdTRUE) ++lost;
    }
}

void readGps() {
    while (Serial2.available()) {
        if (!gps.feed(static_cast<char>(Serial2.read()))) continue;
        lastFixAt = millis();
        const bool first = epochOffsetMs == 0;
        // Chỉ lấy giờ một lần, để thời gian trong file không bị nhảy
        if (first) epochOffsetMs = gps.epochMs() - lastFixAt;
        portENTER_CRITICAL(&gpsLock);
        pendingFix = gps.fix();
        hasPendingFix = true;
        portEXIT_CRITICAL(&gpsLock);
        if (first && !wantRecording) wantRecording = true;
    }
}

bool gpsOk() {
    return lastFixAt != 0 && millis() - lastFixAt < GPS_LOST_MS;
}

void startFile() {
    lastCardTry = millis();
    if (!loggerOpen(epochOffsetMs)) {
        if (!cardError) buzzerBeep(1000);
        cardError = true;
        Serial.println("Thẻ nhớ: không mở được, sẽ thử lại");
        return;
    }
    cardError = false;
    lost = 0;
    xQueueReset(samples);
    recording = true;
    buzzerBeep(300);
    Serial.printf("Bắt đầu ghi %s\n", loggerFileName());
}

void saveSamples() {
    Sample s;
    while (xQueueReceive(samples, &s, 0) == pdTRUE) {
        if (!loggerIsOpen()) continue;
        if (!loggerWrite(s)) {
            recording = false;
            cardError = true;
            lastCardTry = millis();
            buzzerBeep(1000);
            Serial.println("Thẻ nhớ: ghi lỗi, sẽ mở file mới");
        }
    }
}

void handleRecording() {
    if (holdEvent.exchange(false)) wantRecording = !wantRecording;
    if (wantRecording && !loggerIsOpen() && (!cardError || millis() - lastCardTry >= CARD_RETRY_MS)) {
        startFile();
    } else if (!wantRecording && loggerIsOpen()) {
        recording = false;
        saveSamples();
        loggerClose();
        buzzerBeep(600);
        Serial.printf("Đã đóng %s, %u dòng, mất %u mẫu\n", loggerFileName(),
                      static_cast<unsigned>(loggerRows()), static_cast<unsigned>(lost.load()));
    }
}

void showStatus() {
    static uint32_t lastShown = 0;
    static uint8_t shownLabel = 0;
    const uint8_t label = currentLabel;
    // Nhãn đổi thì vẽ lại ngay, để người bấm thấy kết quả liền
    if (label == shownLabel && millis() - lastShown < DISPLAY_MS) return;
    lastShown = millis();
    shownLabel = label;

    const char* state = "DUNG";
    if (cardError) state = "LOI THE";
    else if (loggerIsOpen()) state = "DANG GHI";
    else if (!wantRecording && epochOffsetMs == 0) state = "CHO GPS";
    static const char* const LABELS[] = {"BINH THUONG", "O GA", "GO GIAM TOC", "DUONG XAU"};
    const uint32_t seconds = loggerRows() / 100;

    displayClear();
    displayText(0, 2, "%s", state);
    displayText(20, 1, "%02u:%02u  MAT MAU %u", static_cast<unsigned>(seconds / 60),
                static_cast<unsigned>(seconds % 60), static_cast<unsigned>(lost.load()));
    if (gpsOk()) displayText(31, 1, "GPS %d VT %.0f KM/H", gps.satellites(), gps.fix().speedKmh);
    else displayText(31, 1, "GPS: CHUA CO");
    displayText(42, 1, "RUNG: %s", imuOk ? "TOT" : "LOI");
    displayText(53, 1, "%s", LABELS[label]);
    displayShow();
}

}  // namespace

void setup() {
    Serial.begin(115200);
    pinMode(PIN_LED, OUTPUT);
    buzzerBegin();
    for (const int pin : BUTTONS) pinMode(pin, INPUT_PULLUP);
    delay(200);  // chờ module nút ổn định. Không giữ nút lúc khởi động
    for (int i = 0; i < 3; ++i) idleLevel[i] = digitalRead(BUTTONS[i]);

    Serial2.setRxBufferSize(2048);  // giữ được 2 giây dữ liệu GPS khi thẻ nhớ bị khựng
    Serial2.begin(9600, SERIAL_8N1, PIN_GPS_RX, PIN_GPS_TX);
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
    Wire.setClock(400000);
    displayBegin();
    if (!imuBegin()) Serial.println("MPU6050: không trả lời");

    samples = xQueueCreate(QUEUE_SAMPLES, sizeof(Sample));
    if (!samples) {
        Serial.println("Không đủ RAM cho hàng đợi");
        return;
    }
    xTaskCreatePinnedToCore(sampleTask, "sample", 4096, nullptr, 5, nullptr, 1);
}

void loop() {
    if (!samples) return;
    readGps();
    saveSamples();
    handleRecording();
    if (pressEvent.exchange(false)) buzzerBeep(60);
    buzzerLoop();
    digitalWrite(PIN_LED, roughOn || (loggerIsOpen() && millis() % 1000 < 50) ? HIGH : LOW);
    showStatus();
    delay(2);
}
