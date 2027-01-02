// Khoảng ảnh cần lấy và chọn ảnh trong bộ đệm vòng (mục 6.3 tài liệu tổng quan)
#pragma once
#include <stddef.h>
#include <stdint.h>

constexpr uint32_t CAP_HALF_MS = 200;
constexpr uint32_t CAP_OLDEST_MS = 2800;  // bộ đệm giữ khoảng 3 giây
constexpr float CAP_MIN_SPEED_KMH = 5.0f;  // chậm hơn thì lấy ảnh ngay trước cú xóc
constexpr size_t CAP_MAX_PICK = 3;

struct CapWindow {
    uint32_t fromMs;
    uint32_t toMs;
};

// delayMs: cú xóc cách đây bao lâu; distanceM: camera nhìn mặt đường cách xe bao xa
constexpr CapWindow capWindow(uint32_t delayMs, float distanceM, float speedKmh) {
    const uint32_t lead = speedKmh < CAP_MIN_SPEED_KMH
                              ? 0
                              : static_cast<uint32_t>(distanceM * 3600.0f / speedKmh + 0.5f);
    const uint32_t center = delayMs + lead;
    uint32_t from = center + CAP_HALF_MS;
    uint32_t to = center > delayMs + CAP_HALF_MS ? center - CAP_HALF_MS : delayMs;  // không lấy sau va chạm
    if (from > CAP_OLDEST_MS) from = CAP_OLDEST_MS;
    if (to > from) to = from;
    return {from, to};
}

// ages: tuổi từng ảnh (ms), xếp từ cũ tới mới. Ghi chỉ số ảnh được chọn vào picked, trả về số ảnh.
// Khoảng trống ảnh thì lấy ảnh ngay trước khoảng đó nếu chỉ cũ hơn không quá CAP_HALF_MS.
constexpr size_t pickFrames(const uint32_t* ages, size_t count, CapWindow w, size_t (&picked)[CAP_MAX_PICK]) {
    size_t first = count, last = count;
    for (size_t i = 0; i < count; ++i) {
        if (ages[i] > w.fromMs || ages[i] < w.toMs) continue;
        if (first == count) first = i;
        last = i;
    }
    if (first == count) {
        for (size_t i = count; i > 0; --i) {
            if (ages[i - 1] < w.toMs) continue;
            if (ages[i - 1] > w.fromMs + CAP_HALF_MS) break;
            picked[0] = i - 1;
            return 1;
        }
        return 0;
    }
    const size_t n = last - first + 1;
    if (n <= CAP_MAX_PICK) {
        for (size_t i = 0; i < n; ++i) picked[i] = first + i;
        return n;
    }
    picked[0] = first;
    picked[1] = first + (n - 1) / 2;
    picked[2] = last;
    return CAP_MAX_PICK;
}
