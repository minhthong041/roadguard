#include "imu.h"

#include <Wire.h>

namespace {

constexpr uint8_t ADDRESS = 0x68;
constexpr float ACCEL_SCALE = 9.80665f / 4096;  // thang ±8 g, vì cú xóc thường vượt 2 g
constexpr float GYRO_SCALE = 1 / 65.5f;         // thang ±500 độ/giây

bool writeRegister(uint8_t reg, uint8_t value) {
    Wire.beginTransmission(ADDRESS);
    Wire.write(reg);
    Wire.write(value);
    return Wire.endTransmission() == 0;
}

int16_t read16() {
    const int high = Wire.read();
    return static_cast<int16_t>(high << 8 | Wire.read());
}

}  // namespace

bool imuBegin() {
    return writeRegister(0x6B, 0x01)      // thức dậy, dùng xung nhịp của con quay
           && writeRegister(0x1A, 0x03)   // lọc thông thấp khoảng 44 Hz, tránh trùng phổ khi lấy mẫu 100 Hz
           && writeRegister(0x1B, 0x08)   // ±500 độ/giây
           && writeRegister(0x1C, 0x10);  // ±8 g
}

bool imuRead(float accel[3], float gyro[3]) {
    Wire.beginTransmission(ADDRESS);
    Wire.write(0x3B);
    if (Wire.endTransmission(false) != 0 || Wire.requestFrom(ADDRESS, static_cast<uint8_t>(14)) != 14) return false;
    bool allZero = true;
    for (int i = 0; i < 3; ++i) {
        const int16_t raw = read16();
        allZero = allZero && raw == 0;
        accel[i] = raw * ACCEL_SCALE;
    }
    read16();  // nhiệt độ
    for (int i = 0; i < 3; ++i) gyro[i] = read16() * GYRO_SCALE;
    return !allZero;  // mất điện thoáng qua thì cảm biến ngủ lại và chỉ trả về 0
}
