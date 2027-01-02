// UART với ESP32
#pragma once
#include "../../common/uart_protocol.h"

void linkBegin();
bool linkRead(CapCommand& out);                          // không chặn
void linkReply(const char* word, const char* eventId);   // "OK,EV0123"; eventId nullptr thì chỉ word
