// Màn hình OLED SSD1306 128x64 và còi
#pragma once
#include <stdint.h>

void displayBegin();  // gọi sau Wire.begin()
void displayClear();
// Vẽ chữ vào bộ đệm. y: 0-63, scale: 1 là chữ nhỏ (21 ký tự/dòng), 2 là chữ to (10 ký tự/dòng).
// Chỉ có số, chữ hoa không dấu và ký hiệu ASCII thường gặp.
void displayText(int y, int scale, const char* format, ...) __attribute__((format(printf, 3, 4)));
void displayShow();

void buzzerBegin();
void buzzerBeep(uint32_t ms);  // không chặn, tắt trong buzzerLoop()
void buzzerLoop();
