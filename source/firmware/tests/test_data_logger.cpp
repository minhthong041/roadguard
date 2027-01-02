// Chạy trên máy tính, trong source/firmware:
//   g++ -std=gnu++17 tests/test_data_logger.cpp esp32/src/gps.cpp -o test_data_logger
//   ./test_data_logger [file.csv]     có tên file thì ghi thêm một lượt chạy giả lập
#include <math.h>
#include <stdio.h>
#include <string.h>

#include <string>

#include "../esp32/src/gps.h"
#include "../esp32/src/label_buttons.h"
#include "../esp32/src/sample.h"

static int failures = 0;
#define CHECK(condition) \
    do { if (!(condition)) { printf("SAI dòng %d: %s\n", __LINE__, #condition); ++failures; } } while (0)

static std::string nmea(const std::string& body) {
    unsigned char sum = 0;
    for (char c : body) sum ^= static_cast<unsigned char>(c);
    char tail[8];
    snprintf(tail, sizeof(tail), "*%02X\r\n", sum);
    return "$" + body + tail;
}

static bool feed(GpsParser& gps, const std::string& text) {
    bool fresh = false;
    for (char c : text) fresh = gps.feed(c) || fresh;
    return fresh;
}

static void testGps() {
    GpsParser gps;
    CHECK(!feed(gps, nmea("GPRMC,,V,,,,,,,,,,N")));  // chưa bắt được vệ tinh
    CHECK(gps.epochMs() == 0);
    CHECK(!feed(gps, nmea("GPGGA,083015.00,1050.82600,N,10647.19000,E,1,07,1.2,10.0,M,,M,,")));
    CHECK(gps.satellites() == 7);
    CHECK(feed(gps, nmea("GPRMC,083015.50,A,1050.82600,N,10647.19000,E,13.229,87.00,020127,,,A")));
    CHECK(fabs(gps.fix().lat - 10.8471) < 1e-6);
    CHECK(fabs(gps.fix().lon - 106.7865) < 1e-6);
    CHECK(fabs(gps.fix().speedKmh - 24.5) < 0.01);
    CHECK(gps.epochMs() == 1798878615500ULL);  // 2027-01-02 08:30:15,5 UTC
    CHECK(feed(gps, nmea("GNRMC,083016.00,A,1050.82600,S,10647.19000,W,0.0,,290228,,,A")));
    CHECK(gps.fix().lat < 0 && gps.fix().lon < 0);
    CHECK(gps.epochMs() == 1835425816000ULL);  // 2028-02-29, năm nhuận
    std::string broken = nmea("GPRMC,083017.00,A,1050.82600,N,10647.19000,E,1.0,,020127,,,A");
    broken[20] = '9';
    CHECK(!feed(gps, broken));                       // sai checksum
    CHECK(!feed(gps, std::string(500, 'x') + "\n"));  // dòng rác quá dài
}

static void testButtons() {
    LabelButtons b;
    uint32_t t = 0;
    uint8_t label = 0;
    int presses = 0, holds = 0;
    auto run = [&](bool b1, bool b2, bool b3, int count) {
        const bool pressed[3] = {b1, b2, b3};
        for (int i = 0; i < count; ++i, t += 10) {
            label = b.update(pressed, t);
            presses += b.newPress();
            holds += b.held();
        }
    };
    run(0, 0, 0, 10);
    CHECK(label == 0 && presses == 0);
    run(1, 0, 0, 1);
    run(0, 0, 0, 5);
    CHECK(presses == 0);  // nhiễu một mẫu thì bỏ qua
    run(1, 0, 0, 10);
    CHECK(label == 1 && presses == 1);
    run(0, 1, 0, 10);
    CHECK(label == 2);
    run(0, 0, 0, 10);
    CHECK(label == 0);
    run(0, 0, 1, 10);
    run(0, 0, 0, 50);
    CHECK(label == 3 && b.rough());  // bấm rồi thả, vẫn là đường xấu
    run(1, 0, 0, 10);
    CHECK(label == 1);  // ổ gà nằm trong đoạn đường xấu
    run(0, 0, 0, 10);
    CHECK(label == 3);
    run(0, 0, 1, 10);
    run(0, 0, 0, 10);
    CHECK(label == 0 && holds == 0);
    run(0, 0, 1, 500);
    CHECK(holds == 1 && label == 0);  // giữ 5 giây chỉ báo một lần
    run(0, 0, 0, 10);
    CHECK(label == 0);
}

static void testRow() {
    char row[CSV_ROW_MAX];
    Sample s;
    s.ms = 123;
    s.accel[0] = 0.02f; s.accel[1] = -0.11f; s.accel[2] = 9.85f;
    s.gyro[0] = 0.5f; s.gyro[1] = -1.2f; s.gyro[2] = 0.3f;
    CHECK(formatRow(row, sizeof(row), s, 1734800000000ULL) == strlen(row));
    CHECK(strcmp(row, "1734800000123,0.020,-0.110,9.850,0.50,-1.20,0.30,,,,0\n") == 0);
    s.hasGps = true;
    s.gps.lat = -89.123456; s.gps.lon = -179.123456; s.gps.speedKmh = 123.4f;
    s.label = 3;
    for (int i = 0; i < 3; ++i) { s.accel[i] = -78.453f; s.gyro[i] = -500.27f; }
    CHECK(formatRow(row, sizeof(row), s, 1734800000000ULL) > 0);  // dòng dài nhất vẫn đủ chỗ
    CHECK(strstr(row, ",123.4,-89.123456,-179.123456,3\n") != nullptr);
}

// 60 giây ở 25 km/h: ổ gà ở giây 20 (bấm trễ 0,8 giây), đường xấu từ giây 35 đến 45
static void writeRide(const char* path) {
    FILE* f = fopen(path, "wb");
    if (!f) { printf("Không ghi được %s\n", path); ++failures; return; }
    fputs(CSV_HEADER, f);
    LabelButtons buttons;
    for (uint32_t ms = 0; ms < 60000; ms += 10) {
        const double t = ms / 1000.0;
        Sample s;
        s.ms = ms;
        const bool rough = t >= 35 && t < 45;
        s.accel[2] = static_cast<float>(9.81 + (rough ? 4.0 : 0.3) * sin(t * 80));
        if (fabs(t - 20) < 0.1) s.accel[2] += static_cast<float>(20 * sin((t - 20) * 31.4));
        const bool pressed[3] = {t >= 20.8 && t < 21.0, false, (t >= 35 && t < 35.2) || (t >= 45 && t < 45.2)};
        s.label = buttons.update(pressed, ms);
        if (ms % 1000 == 0) {
            s.hasGps = true;
            s.gps.lat = 10.8471 + t * 6e-5; s.gps.lon = 106.7865; s.gps.speedKmh = 25;
        }
        char row[CSV_ROW_MAX];
        fwrite(row, 1, formatRow(row, sizeof(row), s, 1798878615500ULL), f);
    }
    fclose(f);
}

int main(int argc, char** argv) {
    testGps();
    testButtons();
    testRow();
    if (argc > 1) writeRide(argv[1]);
    printf(failures ? "%d lỗi\n" : "Đạt\n", failures);
    return failures ? 1 : 0;
}
