// Đọc câu NMEA của GPS NEO-6M. Không dùng Arduino để chạy thử được trên máy tính.
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "sample.h"

class GpsParser {
public:
    // Đưa vào từng ký tự. Trả về true khi vừa có vị trí mới, hợp lệ.
    bool feed(char c);

    const GpsFix& fix() const { return fix_; }
    uint64_t epochMs() const { return epochMs_; }  // giờ UTC của vị trí mới nhất, 0 nếu chưa có
    int satellites() const { return satellites_; }

private:
    bool parseLine();

    char line_[100] = {};
    size_t len_ = 0;
    GpsFix fix_;
    uint64_t epochMs_ = 0;
    int satellites_ = 0;
};
