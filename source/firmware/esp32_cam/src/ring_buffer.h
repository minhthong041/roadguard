// Bộ đệm vòng ảnh JPEG trong PSRAM. push() và copyWindow() gọi được từ hai tác vụ
#pragma once
#include "job.h"

bool ringBegin();
void ringPush(const uint8_t* jpeg, size_t len, uint32_t takenMs);
// Chép các ảnh trong khoảng vào job (job.eventId giữ nguyên). false nếu không có ảnh nào
bool ringCopyWindow(CapWindow window, Job& job);
