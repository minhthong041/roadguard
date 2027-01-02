#include "data_logger.h"

#include <Arduino.h>
#include <SD.h>
#include <SPI.h>
#include <time.h>

#include "pins.h"

namespace {

constexpr uint32_t FLUSH_MS = 1000;  // mất điện đột ngột thì mất nhiều nhất khoảng 1 giây cuối
constexpr int64_t VN_OFFSET_S = 7 * 3600;

File file;
char fileName[48];
char buffer[4096];  // gom nhiều dòng rồi mới ghi
size_t used = 0;
uint64_t offsetMs = 0;
uint32_t rows = 0;
uint32_t lastFlush = 0;

bool writeBuffer() {
    const bool ok = file.write(reinterpret_cast<const uint8_t*>(buffer), used) == used;
    used = 0;
    return ok;
}

void pickFileName() {
    char base[24] = "chua_co_gio";
    if (offsetMs != 0) {
        const time_t local = static_cast<time_t>((offsetMs + millis()) / 1000 + VN_OFFSET_S);
        tm parts;
        gmtime_r(&local, &parts);
        strftime(base, sizeof(base), "%Y%m%d_%H%M%S", &parts);
    }
    snprintf(fileName, sizeof(fileName), "/RG_%s.csv", base);
    for (int i = 2; SD.exists(fileName); ++i) snprintf(fileName, sizeof(fileName), "/RG_%s_%d.csv", base, i);
}

}  // namespace

bool loggerOpen(uint64_t epochOffsetMs) {
    loggerClose();
    SD.end();  // nhận lại thẻ nếu vừa bị rút hoặc lỏng
    SPI.begin(PIN_SD_SCK, PIN_SD_MISO, PIN_SD_MOSI, PIN_SD_CS);
    if (!SD.begin(PIN_SD_CS)) return false;
    offsetMs = epochOffsetMs;
    pickFileName();
    file = SD.open(fileName, FILE_WRITE);
    if (!file) return false;
    rows = 0;
    used = 0;
    lastFlush = millis();
    if (file.print(CSV_HEADER) == sizeof(CSV_HEADER) - 1) return true;
    file.close();
    return false;
}

bool loggerWrite(const Sample& sample) {
    if (!file) return false;
    bool ok = true;
    if (used + CSV_ROW_MAX > sizeof(buffer)) ok = writeBuffer();
    used += formatRow(buffer + used, sizeof(buffer) - used, sample, offsetMs);
    ++rows;
    if (ok && millis() - lastFlush >= FLUSH_MS) {
        lastFlush = millis();
        ok = writeBuffer();
        file.flush();
    }
    if (!ok) file.close();
    return ok;
}

void loggerClose() {
    if (!file) return;
    writeBuffer();
    file.close();
}

bool loggerIsOpen() { return static_cast<bool>(file); }
uint32_t loggerRows() { return rows; }
const char* loggerFileName() { return fileName; }
