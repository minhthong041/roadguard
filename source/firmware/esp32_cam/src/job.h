// Ảnh của một sự kiện đang chờ gửi. Vùng nhớ ảnh cấp phát bằng ps_malloc
#pragma once
#include <stdint.h>
#include <stdlib.h>

#include "../../common/cap_window.h"
#include "../../common/uart_protocol.h"

struct Job {
    char eventId[EVENT_ID_MAX];
    size_t count;
    uint8_t* data[CAP_MAX_PICK];
    size_t len[CAP_MAX_PICK];
};

inline void freeJob(Job& job) {
    for (size_t i = 0; i < job.count; ++i) free(job.data[i]);
    job.count = 0;
}
