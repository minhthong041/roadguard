// ESP32-CAM bản AI-Thinker. microSD chế độ 1-bit dùng GPIO 14, 15, 2
#pragma once

constexpr int PIN_UART_RX = 13;  // nối IO25 của ESP32
constexpr int PIN_UART_TX = 1;   // U0T, nối IO26 của ESP32
constexpr int PIN_FLASH = 4;     // đèn flash, luôn tắt

// Camera OV2640 (cố định trên board)
constexpr int CAM_PWDN = 32, CAM_RESET = -1, CAM_XCLK = 0, CAM_SIOD = 26, CAM_SIOC = 27;
constexpr int CAM_Y9 = 35, CAM_Y8 = 34, CAM_Y7 = 39, CAM_Y6 = 36, CAM_Y5 = 21, CAM_Y4 = 19, CAM_Y3 = 18,
              CAM_Y2 = 5;
constexpr int CAM_VSYNC = 25, CAM_HREF = 23, CAM_PCLK = 22;
