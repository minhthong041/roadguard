// Kiểm tra lúc biên dịch, không cần g++ trên máy tính:
//   <toolchain ESP32>g++ -std=gnu++17 -fsyntax-only tests/test_alert_set.cpp
#include "../esp32/src/alert_set.h"

// Hai điểm A, B cùng đang cảnh báo: tắt A thì vẫn còn B
constexpr bool clearOneKeepsOther() {
    AlertSet s;
    s.add(1);
    s.add(2);
    s.remove(1);
    const bool stillB = s.any();
    s.remove(2);
    return stillB && !s.any();
}

// Bản tin lặp (QoS 1) không làm cảnh báo kẹt lại; id lạ không tắt gì
constexpr bool duplicateAndUnknown() {
    AlertSet s;
    s.add(1);
    s.add(1);
    s.remove(99);
    const bool kept = s.any();
    s.remove(1);
    return kept && !s.any();
}

// Đầy thì bỏ id cũ nhất, id mới vẫn được giữ
constexpr bool fullDropsOldest() {
    AlertSet s;
    for (int i = 1; i <= static_cast<int>(AlertSet::CAPACITY) + 1; ++i) s.add(i);
    for (int i = 2; i <= static_cast<int>(AlertSet::CAPACITY); ++i) s.remove(i);
    const bool newestKept = s.any();
    s.remove(AlertSet::CAPACITY + 1);
    return newestKept && !s.any();
}

constexpr bool clearAll() {
    AlertSet s;
    s.add(1);
    s.add(2);
    s.clear();
    return !s.any();
}

static_assert(clearOneKeepsOther(), "clear A khong duoc tat canh bao B");
static_assert(duplicateAndUnknown(), "ban tin lap hoac id la");
static_assert(fullDropsOldest(), "danh sach day");
static_assert(clearAll(), "xoa het");
