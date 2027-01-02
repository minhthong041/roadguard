// Mã HTTP trả về thì làm gì với ảnh
#pragma once

enum class UploadResult { Done, Retry, Drop };

// status <= 0: không tới được máy chủ. 401: token cấu hình sai, giữ ảnh để gửi lại sau khi sửa
constexpr UploadResult classifyStatus(int status) {
    if (status >= 200 && status < 300) return UploadResult::Done;
    if (status <= 0 || status >= 500 || status == 401 || status == 408 || status == 409 || status == 425 ||
        status == 429)
        return UploadResult::Retry;
    return UploadResult::Drop;
}
