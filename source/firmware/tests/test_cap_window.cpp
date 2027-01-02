// Kiểm tra lúc biên dịch:
//   <toolchain ESP32>g++ -std=gnu++17 -fsyntax-only tests/test_cap_window.cpp
#include "../common/cap_window.h"

constexpr bool window(uint32_t delay, float speed, uint32_t from, uint32_t to) {
    const CapWindow w = capWindow(delay, 3.0f, speed);
    return w.fromMs == from && w.toMs == to;
}

static_assert(window(550, 30.0f, 1110, 710), "vi du trong tai lieu");
static_assert(window(550, 0.0f, 750, 550), "dung yen: ngay truoc cu xoc");
static_assert(window(550, 100.0f, 858, 550), "khong lay anh sau va cham");
static_assert(window(550, 5.0f, 2800, 2510), "khong qua bo dem");

// 15 ảnh cách nhau 200 ms: tuổi 2800, 2600, ..., 0
constexpr bool pick(CapWindow w, size_t n, size_t a, size_t b, size_t c) {
    uint32_t ages[15] = {};
    for (size_t i = 0; i < 15; ++i) ages[i] = static_cast<uint32_t>(14 - i) * 200;
    size_t got[CAP_MAX_PICK] = {};
    return pickFrames(ages, 15, w, got) == n && (n < 1 || got[0] == a) && (n < 2 || got[1] == b) &&
           (n < 3 || got[2] == c);
}

static_assert(pick({1110, 710}, 2, 9, 10, 0), "hai anh");
static_assert(pick({2000, 400}, 3, 4, 8, 12), "nhieu anh: dau, giua, cuoi");
static_assert(pick({750, 650}, 1, 10, 0, 0), "khoang trong: anh ngay truoc");
static_assert(pick({5000, 3100}, 0, 0, 0, 0), "cu hon bo dem");
