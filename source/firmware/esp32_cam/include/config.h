#pragma once
#include <stddef.h>
#include <stdint.h>

constexpr uint32_t CAPTURE_PERIOD_MS = 200;     // 5 ảnh/giây
constexpr size_t RING_FRAMES = 15;              // khoảng 3 giây
constexpr size_t FRAME_MAX_BYTES = 64 * 1024;   // ảnh VGA JPEG thường 20-50 KB
constexpr int JPEG_QUALITY = 12;                // số càng nhỏ càng nét

constexpr int UPLOAD_TIMEOUT_MS = 5000;
constexpr uint32_t UPLOAD_WAIT_MS[] = {0, 1000, 3000};  // 3 lần thử trước khi lưu thẻ
constexpr uint32_t SD_RETRY_MS = 10000;
constexpr size_t SD_MAX_EVENTS = 50;
