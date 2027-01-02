// Một mẫu dữ liệu rung và cách ghi nó thành dòng CSV.
// Định dạng theo mục 9.2 tài liệu tổng quan, code đọc là source/ai/vibration/clean.py.
// Không dùng Arduino để chạy thử được trên máy tính.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

struct GpsFix {
    double lat = 0;
    double lon = 0;
    float speedKmh = 0;
};

struct Sample {
    uint32_t ms = 0;     // millis() lúc đọc cảm biến
    float accel[3] = {}; // m/s²
    float gyro[3] = {};  // độ/giây
    GpsFix gps;
    bool hasGps = false; // chỉ true ở mẫu đầu tiên sau khi có vị trí mới
    uint8_t label = 0;   // 0 bình thường, 1 ổ gà, 2 gờ giảm tốc, 3 đường xấu
};

constexpr char CSV_HEADER[] = "timestamp_ms,ax,ay,az,gx,gy,gz,speed_kmh,lat,lon,label\n";
constexpr size_t CSV_ROW_MAX = 160;

// Trả về số ký tự đã ghi. GPS chỉ có 1 lần mỗi giây nên các dòng giữa để trống;
// clean.py tự giữ giá trị gần nhất trong 2 giây.
inline size_t formatRow(char* out, size_t size, const Sample& s, uint64_t epochOffsetMs) {
    char gps[48] = ",,";
    if (s.hasGps) snprintf(gps, sizeof(gps), "%.1f,%.6f,%.6f", s.gps.speedKmh, s.gps.lat, s.gps.lon);
    const int n = snprintf(out, size, "%llu,%.3f,%.3f,%.3f,%.2f,%.2f,%.2f,%s,%u\n",
                           static_cast<unsigned long long>(epochOffsetMs + s.ms),
                           s.accel[0], s.accel[1], s.accel[2], s.gyro[0], s.gyro[1], s.gyro[2],
                           gps, static_cast<unsigned>(s.label));
    return n > 0 && static_cast<size_t>(n) < size ? static_cast<size_t>(n) : 0;
}
