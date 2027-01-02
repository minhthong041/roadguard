// UART giữa ESP32 và ESP32-CAM (115200), mỗi dòng một lệnh:
//   ESP32 -> CAM: CAP,EV0123,1110,710   (ảnh chụp cách đây 1110 ms đến 710 ms)
//   CAM -> ESP32: READY | OK,EV0123 | FAIL,EV0123
#pragma once
#include <stddef.h>
#include <stdint.h>

constexpr uint32_t UART_BAUD = 115200;
constexpr size_t EVENT_ID_MAX = 16;    // kể cả '\0'
constexpr uint32_t CAP_MAX_MS = 10000;

struct CapCommand {
    char eventId[EVENT_ID_MAX] = {};
    uint32_t fromMs = 0;  // cũ hơn
    uint32_t toMs = 0;    // mới hơn
};

// Đọc số không dấu, dời con trỏ qua các chữ số
constexpr bool parseMs(const char*& p, uint32_t& out) {
    if (*p < '0' || *p > '9') return false;
    uint32_t v = 0;
    while (*p >= '0' && *p <= '9') {
        v = v * 10 + static_cast<uint32_t>(*p++ - '0');
        if (v > CAP_MAX_MS) return false;
    }
    out = v;
    return true;
}

// line không gồm '\n'. Chỉ nhận mã dạng EV + chữ số (mã này còn dùng làm tên thư mục)
constexpr bool parseCap(const char* line, CapCommand& out) {
    const char* prefix = "CAP,EV";
    for (size_t i = 0; prefix[i] != '\0'; ++i)
        if (line[i] != prefix[i]) return false;
    const char* p = line + 4;
    size_t n = 0;
    out.eventId[n++] = *p++;
    out.eventId[n++] = *p++;
    while (*p >= '0' && *p <= '9') {
        if (n >= EVENT_ID_MAX - 1) return false;
        out.eventId[n++] = *p++;
    }
    out.eventId[n] = '\0';
    if (n == 2 || *p++ != ',') return false;
    if (!parseMs(p, out.fromMs) || *p++ != ',') return false;
    if (!parseMs(p, out.toMs)) return false;
    return *p == '\0' && out.fromMs >= out.toMs;
}
