// Chân cắm trên board esp32dev (ESP32 DevKit 38 chân), theo mạch đã lắp
#pragma once

constexpr int PIN_BUTTON = 0;  // nút BOOT trên board, nhấn xuống mức LOW
constexpr int PIN_LED = 4;     // module LED rời, mức HIGH là sáng
constexpr int PIN_BUZZER = 27;  // module còi, mức HIGH là kêu

// Ba nút rời
constexpr int PIN_BUTTON_1 = 32;
constexpr int PIN_BUTTON_2 = 33;
constexpr int PIN_BUTTON_3 = 13;

// I2C: MPU6050 (0x68) và OLED SSD1306 (0x3C)
constexpr int PIN_I2C_SDA = 21;
constexpr int PIN_I2C_SCL = 22;

// GPS, 9600 baud. RX/TX tính từ phía ESP32
constexpr int PIN_GPS_RX = 16;  // nối TX của GPS
constexpr int PIN_GPS_TX = 17;  // nối RX của GPS

// UART với ESP32-CAM, 115200 baud. RX/TX tính từ phía ESP32
constexpr int PIN_CAM_RX = 26;  // nối U0T (GPIO 1) của ESP32-CAM
constexpr int PIN_CAM_TX = 25;  // nối IO13 của ESP32-CAM

// Module microSD (SPI). Chưa thử trên mạch thật
constexpr int PIN_SD_CS = 5;
constexpr int PIN_SD_SCK = 18;
constexpr int PIN_SD_MISO = 19;
constexpr int PIN_SD_MOSI = 23;
