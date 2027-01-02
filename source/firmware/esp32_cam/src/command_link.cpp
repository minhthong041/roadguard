#include "command_link.h"

#include <Arduino.h>

#include "pins.h"

void linkBegin() { Serial.begin(UART_BAUD, SERIAL_8N1, PIN_UART_RX, PIN_UART_TX); }

bool linkRead(CapCommand& out) {
    static char line[64];
    static size_t len = 0;
    while (Serial.available()) {
        const char c = static_cast<char>(Serial.read());
        if (c == '\r') continue;
        if (c != '\n') {
            if (len < sizeof(line) - 1) line[len++] = c;
            continue;
        }
        line[len] = '\0';
        len = 0;
        if (parseCap(line, out)) return true;
        if (line[0] != '\0') Serial.printf("# dòng lạ: %s\n", line);
    }
    return false;
}

void linkReply(const char* word, const char* eventId) {
    if (eventId)
        Serial.printf("%s,%s\n", word, eventId);
    else
        Serial.printf("%s\n", word);
}
