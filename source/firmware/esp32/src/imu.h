// Cảm biến rung MPU6050 qua I2C
#pragma once

bool imuBegin();
// accel: m/s², gyro: độ/giây. Trả về false nếu cảm biến không trả lời.
bool imuRead(float accel[3], float gyro[3]);
