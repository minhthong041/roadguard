#include "ring_buffer.h"

#include <Arduino.h>

#include "config.h"

namespace {

struct Frame {
    uint8_t* data;
    size_t len;
    uint32_t takenMs;
};
Frame frames[RING_FRAMES];
size_t oldest = 0;
size_t count = 0;
SemaphoreHandle_t lock;

}  // namespace

bool ringBegin() {
    lock = xSemaphoreCreateMutex();
    for (auto& f : frames) {
        f.data = static_cast<uint8_t*>(ps_malloc(FRAME_MAX_BYTES));
        if (!f.data) return false;
    }
    return lock != nullptr;
}

void ringPush(const uint8_t* jpeg, size_t len, uint32_t takenMs) {
    if (len > FRAME_MAX_BYTES) return;
    xSemaphoreTake(lock, portMAX_DELAY);
    Frame& f = frames[(oldest + count) % RING_FRAMES];
    memcpy(f.data, jpeg, len);
    f.len = len;
    f.takenMs = takenMs;
    if (count < RING_FRAMES)
        ++count;
    else
        oldest = (oldest + 1) % RING_FRAMES;
    xSemaphoreGive(lock);
}

bool ringCopyWindow(CapWindow window, Job& job) {
    job.count = 0;
    xSemaphoreTake(lock, portMAX_DELAY);
    const uint32_t now = millis();
    uint32_t ages[RING_FRAMES];
    for (size_t i = 0; i < count; ++i) ages[i] = now - frames[(oldest + i) % RING_FRAMES].takenMs;
    size_t picked[CAP_MAX_PICK];
    const size_t n = pickFrames(ages, count, window, picked);
    for (size_t i = 0; i < n; ++i) {
        const Frame& f = frames[(oldest + picked[i]) % RING_FRAMES];
        uint8_t* copy = static_cast<uint8_t*>(ps_malloc(f.len));
        if (!copy) break;
        memcpy(copy, f.data, f.len);
        job.data[job.count] = copy;
        job.len[job.count] = f.len;
        ++job.count;
    }
    xSemaphoreGive(lock);
    return job.count > 0;
}
