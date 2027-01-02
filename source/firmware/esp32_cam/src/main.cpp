// ESP32-CAM: chụp liên tục vào bộ đệm vòng; nhận CAP từ ESP32 thì gửi ảnh trong khoảng đó lên máy chủ
#include <Arduino.h>
#include <WiFi.h>
#include <esp_camera.h>

#include "command_link.h"
#include "config.h"
#include "pins.h"
#include "ring_buffer.h"
#include "sd_store.h"
#include "secrets.h"
#include "uploader.h"

namespace {

bool cameraBegin() {
    camera_config_t c = {};
    c.pin_pwdn = CAM_PWDN;
    c.pin_reset = CAM_RESET;
    c.pin_xclk = CAM_XCLK;
    c.pin_sccb_sda = CAM_SIOD;
    c.pin_sccb_scl = CAM_SIOC;
    c.pin_d7 = CAM_Y9;
    c.pin_d6 = CAM_Y8;
    c.pin_d5 = CAM_Y7;
    c.pin_d4 = CAM_Y6;
    c.pin_d3 = CAM_Y5;
    c.pin_d2 = CAM_Y4;
    c.pin_d1 = CAM_Y3;
    c.pin_d0 = CAM_Y2;
    c.pin_vsync = CAM_VSYNC;
    c.pin_href = CAM_HREF;
    c.pin_pclk = CAM_PCLK;
    c.xclk_freq_hz = 20000000;
    c.ledc_timer = LEDC_TIMER_0;
    c.ledc_channel = LEDC_CHANNEL_0;
    c.pixel_format = PIXFORMAT_JPEG;
    c.frame_size = FRAMESIZE_VGA;
    c.jpeg_quality = JPEG_QUALITY;
    c.fb_count = 2;
    c.fb_location = CAMERA_FB_IN_PSRAM;
    c.grab_mode = CAMERA_GRAB_LATEST;
    return esp_camera_init(&c) == ESP_OK;
}

void captureTask(void*) {
    TickType_t last = xTaskGetTickCount();
    for (;;) {
        vTaskDelayUntil(&last, pdMS_TO_TICKS(CAPTURE_PERIOD_MS));
        camera_fb_t* fb = esp_camera_fb_get();
        if (!fb) continue;
        // Giờ chụp theo cùng đồng hồ với millis()
        const uint32_t taken = static_cast<uint32_t>(fb->timestamp.tv_sec * 1000ULL + fb->timestamp.tv_usec / 1000);
        ringPush(fb->buf, fb->len, taken);
        esp_camera_fb_return(fb);
    }
}

void fail(const char* what) {
    Serial.printf("# %s, khởi động lại sau 5 giây\n", what);
    delay(5000);
    ESP.restart();
}

}  // namespace

void setup() {
    // Thẻ nhớ trước UART: lúc khởi tạo, thư viện thẻ có thể đụng GPIO 13
    const bool card = sdBegin();
    linkBegin();
    pinMode(PIN_FLASH, OUTPUT);
    digitalWrite(PIN_FLASH, LOW);
    if (!card) Serial.println("# không có thẻ nhớ: ảnh gửi lỗi sẽ mất");

    if (!psramFound() || !ringBegin()) fail("thiếu PSRAM");
    if (!cameraBegin()) fail("camera lỗi");

    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    xTaskCreatePinnedToCore(captureTask, "capture", 4096, nullptr, 2, nullptr, 1);
    uploaderBegin();
    linkReply("READY", nullptr);
}

void loop() {
    CapCommand cmd;
    if (linkRead(cmd)) {
        // Chép ảnh ngay khi nhận lệnh: khoảng thời gian tính ngược từ lúc này
        Job job;
        strcpy(job.eventId, cmd.eventId);
        if (ringCopyWindow({cmd.fromMs, cmd.toMs}, job))
            uploaderSubmit(job);
        else
            linkReply("FAIL", cmd.eventId);
    }

    static uint32_t lastReport = 0;
    static bool wasOnline = false;
    const bool online = WiFi.status() == WL_CONNECTED;
    if (online != wasOnline && millis() - lastReport > 2000) {
        wasOnline = online;
        lastReport = millis();
        if (online)
            Serial.printf("# WiFi: đã nối, IP %s\n", WiFi.localIP().toString().c_str());
        else
            Serial.println("# WiFi: mất kết nối");
    }
    delay(5);
}
