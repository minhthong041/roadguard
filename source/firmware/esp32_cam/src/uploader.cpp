#include "uploader.h"

#include <Arduino.h>
#include <HTTPClient.h>
#include <WiFi.h>

#include "command_link.h"
#include "config.h"
#include "sd_store.h"
#include "secrets.h"
#include "upload_result.h"

namespace {

QueueHandle_t jobs;
constexpr const char* BOUNDARY = "roadguard7f3a9c";

// multipart/form-data: device_id và 1-3 ảnh. Trả mã HTTP, <= 0 nếu không tới được máy chủ
int post(const Job& job) {
    if (WiFi.status() != WL_CONNECTED) return -1;

    String head = String("--") + BOUNDARY +
                  "\r\nContent-Disposition: form-data; name=\"device_id\"\r\n\r\n" DEVICE_ID "\r\n";
    String parts[CAP_MAX_PICK];
    const String tail = String("--") + BOUNDARY + "--\r\n";
    size_t total = head.length() + tail.length();
    for (size_t i = 0; i < job.count; ++i) {
        parts[i] = String("--") + BOUNDARY + "\r\nContent-Disposition: form-data; name=\"images\"; filename=\"" +
                   job.eventId + "_" + i + ".jpg\"\r\nContent-Type: image/jpeg\r\n\r\n";
        total += parts[i].length() + job.len[i] + 2;
    }
    uint8_t* body = static_cast<uint8_t*>(ps_malloc(total));
    if (!body) return -1;
    size_t at = 0;
    auto append = [&](const void* data, size_t len) {
        memcpy(body + at, data, len);
        at += len;
    };
    append(head.c_str(), head.length());
    for (size_t i = 0; i < job.count; ++i) {
        append(parts[i].c_str(), parts[i].length());
        append(job.data[i], job.len[i]);
        append("\r\n", 2);
    }
    append(tail.c_str(), tail.length());

    HTTPClient http;
    http.setConnectTimeout(UPLOAD_TIMEOUT_MS);
    http.setTimeout(UPLOAD_TIMEOUT_MS);
    int status = -1;
    if (http.begin(String(SERVER_URL) + "/api/events/" + job.eventId + "/images")) {
        http.addHeader("Content-Type", String("multipart/form-data; boundary=") + BOUNDARY);
        http.addHeader("X-Device-Token", DEVICE_TOKEN);
        status = http.POST(body, total);
        http.end();
    }
    free(body);
    Serial.printf("# %s: %u ảnh, mã %d\n", job.eventId, static_cast<unsigned>(job.count), status);
    return status;
}

void sendNew(Job& job) {
    UploadResult result = UploadResult::Retry;
    for (const uint32_t wait : UPLOAD_WAIT_MS) {
        vTaskDelay(pdMS_TO_TICKS(wait));
        result = classifyStatus(post(job));
        if (result != UploadResult::Retry) break;
        if (sdAvailable() && uxQueueMessagesWaiting(jobs) > 0) break;  // có sự kiện mới, cái này gửi lại từ thẻ
    }
    if (result == UploadResult::Retry && !sdSave(job)) Serial.println("# không lưu được vào thẻ, mất ảnh");
    linkReply(result == UploadResult::Done ? "OK" : "FAIL", job.eventId);
}

// Gửi lại một sự kiện trên thẻ; lần sau sang sự kiện kế để một cái kẹt không chặn cái khác
void sendStored() {
    static size_t next = 0;
    Job job;
    if (WiFi.status() != WL_CONNECTED || !sdLoad(next, job)) return;
    const UploadResult result = classifyStatus(post(job));
    if (result == UploadResult::Retry) {
        ++next;
    } else {
        sdRemove(job.eventId);
        if (result == UploadResult::Done) linkReply("OK", job.eventId);
    }
    freeJob(job);
}

void task(void*) {
    uint32_t lastStored = 0;
    Job job;
    for (;;) {
        if (xQueueReceive(jobs, &job, pdMS_TO_TICKS(500)) == pdTRUE) {
            sendNew(job);
            freeJob(job);
        } else if (millis() - lastStored >= SD_RETRY_MS) {
            lastStored = millis();
            sendStored();
        }
    }
}

}  // namespace

void uploaderBegin() {
    jobs = xQueueCreate(3, sizeof(Job));
    xTaskCreatePinnedToCore(task, "upload", 8192, nullptr, 1, nullptr, 0);
}

void uploaderSubmit(Job job) {
    if (xQueueSend(jobs, &job, 0) == pdTRUE) return;
    linkReply("FAIL", job.eventId);  // đang kẹt 3 sự kiện
    freeJob(job);
}
