// UART với ESP32-CAM: gửi CAP, in kết quả. Không chờ, thiếu camera thì sự kiện vẫn gửi bình thường
#pragma once
#include "../../common/cap_window.h"

void camBegin();
void camCapture(const char* eventId, CapWindow window);
void camLoop();  // gọi liên tục trong loop()
