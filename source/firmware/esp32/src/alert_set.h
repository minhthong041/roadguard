// Các cảnh báo đang mở. Máy chủ cảnh báo theo từng điểm nguy hiểm, nên một xe có thể
// có nhiều cảnh báo cùng lúc; "clear" chỉ tắt đúng alert_id của nó.
#pragma once
#include <stddef.h>
#include <stdint.h>

struct AlertSet {
    static constexpr size_t CAPACITY = 8;

    int64_t ids[CAPACITY] = {};
    size_t count = 0;

    constexpr void add(int64_t id) {
        remove(id);
        if (count == CAPACITY) remove(ids[0]);  // đầy thì bỏ id cũ nhất
        ids[count++] = id;
    }

    constexpr void remove(int64_t id) {
        size_t kept = 0;
        for (size_t i = 0; i < count; ++i) {
            if (ids[i] != id) ids[kept++] = ids[i];
        }
        count = kept;
    }

    constexpr void clear() { count = 0; }
    constexpr bool any() const { return count > 0; }
};
