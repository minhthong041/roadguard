#include "cam_link.h"

#include <Arduino.h>

#include "../../common/uart_protocol.h"
#include "pins.h"

namespace {
HardwareSerial port(1);  // UART2 dành cho GPS
}

void camBegin() {
    port.begin(UART_BAUD, SERIAL_8N1, PIN_CAM_RX, PIN_CAM_TX);
    pinMode(PIN_CAM_RX, INPUT_PULLUP);  // chưa cắm CAM thì không đọc ra rác
}

void camCapture(const char* eventId, CapWindow window) {
    port.printf("CAP,%s,%u,%u\n", eventId, static_cast<unsigned>(window.fromMs), static_cast<unsigned>(window.toMs));
}

void camLoop() {
    static char line[64];
    static size_t len = 0;
    while (port.available()) {
        const char c = static_cast<char>(port.read());
        if (c == '\r') continue;
        if (c != '\n') {
            if (len < sizeof(line) - 1) line[len++] = c;
            continue;
        }
        line[len] = '\0';
        len = 0;
        // ROM và log của CAM cũng ra dây này: chỉ nhận ba loại dòng
        if (strncmp(line, "OK,", 3) == 0 || strncmp(line, "FAIL,", 5) == 0 || strcmp(line, "READY") == 0)
            Serial.printf("CAM: %s\n", line);
    }
}
