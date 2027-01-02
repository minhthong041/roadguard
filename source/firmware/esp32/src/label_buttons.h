// Ba nút gán nhãn khi thu dữ liệu. Gọi update() đều mỗi 10 ms.
//   Nút 1: ổ gà, nút 2: gờ giảm tốc. Nhãn có trong lúc giữ nút.
//   Nút 3: đường xấu. Bấm một lần để bật, bấm lần nữa để tắt.
//   Giữ nút 3 đủ lâu: báo bắt đầu hoặc dừng ghi.
#pragma once
#include <stdint.h>

class LabelButtons {
public:
    static constexpr uint32_t HOLD_MS = 3000;
    static constexpr uint8_t DEBOUNCE_SAMPLES = 2;

    // pressed: trạng thái thô của 3 nút, true là đang bấm. Trả về nhãn của mẫu hiện tại.
    uint8_t update(const bool pressed[3], uint32_t now) {
        newPress_ = false;
        held_ = false;
        for (int i = 0; i < 3; ++i) {
            if (pressed[i] == stable_[i]) {
                changed_[i] = 0;
            } else if (++changed_[i] >= DEBOUNCE_SAMPLES) {
                changed_[i] = 0;
                stable_[i] = pressed[i];
                if (pressed[i]) onPress(i, now);
            }
        }
        if (stable_[2] && !holdSent_ && now - roughPressedAt_ >= HOLD_MS) {
            holdSent_ = true;
            held_ = true;
            rough_ = false;
        }
        if (stable_[0]) return 1;
        if (stable_[1]) return 2;
        return rough_ ? 3 : 0;
    }

    bool newPress() const { return newPress_; }  // vừa có nút được bấm ở lần update này
    bool held() const { return held_; }          // vừa giữ nút 3 đủ lâu ở lần update này
    bool rough() const { return rough_; }        // đang đánh dấu đường xấu

private:
    void onPress(int i, uint32_t now) {
        newPress_ = true;
        if (i != 2) return;
        rough_ = !rough_;
        roughPressedAt_ = now;
        holdSent_ = false;
    }

    bool stable_[3] = {};
    uint8_t changed_[3] = {};
    bool rough_ = false;
    bool holdSent_ = true;
    bool newPress_ = false;
    bool held_ = false;
    uint32_t roughPressedAt_ = 0;
};
