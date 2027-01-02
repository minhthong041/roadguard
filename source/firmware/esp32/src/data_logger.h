// Ghi mẫu rung vào file CSV trên thẻ nhớ. Mỗi lượt chạy là một file.
#pragma once
#include <stdint.h>

#include "sample.h"

// epochOffsetMs cộng với millis() ra giờ UTC; 0 nếu chưa có giờ GPS
bool loggerOpen(uint64_t epochOffsetMs);
bool loggerWrite(const Sample& sample);  // false khi ghi lỗi, file đã được đóng
void loggerClose();
bool loggerIsOpen();
uint32_t loggerRows();
const char* loggerFileName();
