#include "gps.h"

#include <stdlib.h>
#include <string.h>

namespace {

constexpr int MAX_FIELDS = 20;
constexpr float KNOT_TO_KMH = 1.852f;

int twoDigits(const char* s) {
    return (s[0] - '0') * 10 + (s[1] - '0');
}

// ddmm.mmmm kèm N/S/E/W -> độ
double toDegrees(const char* value, const char* side) {
    const double raw = atof(value);
    const int degrees = static_cast<int>(raw / 100);
    const double result = degrees + (raw - degrees * 100) / 60;
    return *side == 'S' || *side == 'W' ? -result : result;
}

// Số ngày từ 1/1/1970 theo lịch Gregory
int64_t daysFromCivil(int y, int m, int d) {
    y -= m <= 2;
    const int era = y / 400;
    const int yoe = y - era * 400;
    const int doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    return static_cast<int64_t>(era) * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}

}  // namespace

bool GpsParser::feed(char c) {
    if (c == '$') len_ = 0;
    if (c == '\n') {
        line_[len_] = '\0';
        len_ = 0;
        return parseLine();
    }
    if (len_ < sizeof(line_) - 1) line_[len_++] = c;
    return false;
}

bool GpsParser::parseLine() {
    char* star = strchr(line_, '*');
    if (line_[0] != '$' || !star) return false;
    uint8_t sum = 0;
    for (const char* p = line_ + 1; p < star; ++p) sum ^= static_cast<uint8_t>(*p);
    if (sum != strtol(star + 1, nullptr, 16)) return false;
    *star = '\0';

    char* field[MAX_FIELDS];
    int count = 0;
    for (char* p = line_; p && count < MAX_FIELDS;) {
        field[count++] = p;
        p = strchr(p, ',');
        if (p) *p++ = '\0';
    }
    if (strlen(field[0]) != 6) return false;
    const char* kind = field[0] + 3;  // bỏ $GP, $GN

    if (strcmp(kind, "GGA") == 0 && count > 7) {
        satellites_ = atoi(field[7]);
        return false;
    }
    if (strcmp(kind, "RMC") != 0 || count <= 9 || field[2][0] != 'A') return false;
    if (strlen(field[1]) < 6 || strlen(field[9]) != 6 || !*field[3] || !*field[5]) return false;

    fix_.lat = toDegrees(field[3], field[4]);
    fix_.lon = toDegrees(field[5], field[6]);
    fix_.speedKmh = static_cast<float>(atof(field[7])) * KNOT_TO_KMH;

    const int64_t days = daysFromCivil(2000 + twoDigits(field[9] + 4), twoDigits(field[9] + 2), twoDigits(field[9]));
    const int64_t seconds = days * 86400 + twoDigits(field[1]) * 3600 + twoDigits(field[1] + 2) * 60;
    epochMs_ = static_cast<uint64_t>(seconds * 1000 + static_cast<int64_t>(atof(field[1] + 4) * 1000 + 0.5));
    return true;
}
