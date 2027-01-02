// Tác vụ gửi ảnh: thử vài lần, không được thì lưu thẻ và gửi lại sau
#pragma once
#include "job.h"

void uploaderBegin();          // gọi sau sdBegin()
void uploaderSubmit(Job job);  // nhận quyền giải phóng ảnh trong job
