// Kiểm tra lúc biên dịch:
//   <toolchain ESP32>g++ -std=gnu++17 -fsyntax-only tests/test_uart_protocol.cpp
#include "../common/uart_protocol.h"
#include "../esp32_cam/src/upload_result.h"

constexpr bool valid() {
    CapCommand c;
    return parseCap("CAP,EV0123,1110,710", c) && c.fromMs == 1110 && c.toMs == 710 && c.eventId[0] == 'E' &&
           c.eventId[5] == '3' && c.eventId[6] == '\0';
}

constexpr bool rejects(const char* line) {
    CapCommand c;
    return !parseCap(line, c);
}

static_assert(valid(), "lenh dung");
static_assert(rejects(""), "rong");
static_assert(rejects("CAP,EV,1110,710"), "thieu so");
static_assert(rejects("CAP,EV01/..,1110,710"), "ky tu la trong ma");
static_assert(rejects("CAP,EV0123,710,1110"), "nguoc khoang");
static_assert(rejects("CAP,EV0123,99999,710"), "qua lon");
static_assert(rejects("CAP,EV0123,1110,710x"), "du ky tu");
static_assert(rejects("CAP,EV0123456789012345,1110,710"), "ma qua dai");

static_assert(classifyStatus(202) == UploadResult::Done, "202");
static_assert(classifyStatus(409) == UploadResult::Retry, "409");
static_assert(classifyStatus(502) == UploadResult::Retry, "502");
static_assert(classifyStatus(-1) == UploadResult::Retry, "mat mang");
static_assert(classifyStatus(422) == UploadResult::Drop, "422");
