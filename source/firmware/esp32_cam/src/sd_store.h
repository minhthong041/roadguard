// Ảnh chưa gửi được, lưu ở /queue/<event_id>/<0..2>.jpg. Chỉ tác vụ gửi ảnh được gọi
#pragma once
#include "job.h"

bool sdBegin();  // false nếu không có thẻ
bool sdAvailable();
bool sdSave(const Job& job);
// Lấy sự kiện thứ index (quay vòng) vào job. false nếu thẻ không có gì
bool sdLoad(size_t index, Job& job);
void sdRemove(const char* eventId);
