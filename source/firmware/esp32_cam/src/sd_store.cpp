#include "sd_store.h"

#include <Arduino.h>
#include <SD_MMC.h>

#include "config.h"

namespace {

constexpr const char* ROOT = "/queue";
bool ready = false;

// Xóa thư mục một sự kiện (kể cả thư mục .tmp dở dang)
void removeDir(const String& dir) {
    for (size_t i = 0; i < CAP_MAX_PICK; ++i) SD_MMC.remove(dir + "/" + i + ".jpg");
    SD_MMC.rmdir(dir);
}

// Số sự kiện đã lưu; ghi tên thứ index và tên có số EV nhỏ nhất
size_t scan(size_t index, String* nth, String* lowest) {
    File root = SD_MMC.open(ROOT);
    if (!root) return 0;
    size_t n = 0;
    long lowestNum = LONG_MAX;
    for (File f = root.openNextFile(); f; f = root.openNextFile()) {
        const String name = f.name();
        if (!f.isDirectory() || !name.startsWith("EV") || name.endsWith(".tmp")) continue;
        if (nth && n == index) *nth = name;
        const long num = name.substring(2).toInt();
        if (lowest && num < lowestNum) {
            lowestNum = num;
            *lowest = name;
        }
        ++n;
    }
    return n;
}

}  // namespace

bool sdBegin() {
    ready = SD_MMC.begin("/sdcard", true) && SD_MMC.cardType() != CARD_NONE;  // true: chế độ 1-bit
    if (ready) SD_MMC.mkdir(ROOT);
    return ready;
}

bool sdAvailable() { return ready; }

bool sdSave(const Job& job) {
    if (!ready) return false;
    String lowest;
    if (scan(0, nullptr, &lowest) >= SD_MAX_EVENTS) removeDir(String(ROOT) + "/" + lowest);

    // Ghi vào thư mục .tmp rồi đổi tên, để mất điện giữa chừng không gửi ảnh cụt
    const String dir = String(ROOT) + "/" + job.eventId;
    const String tmp = dir + ".tmp";
    removeDir(tmp);
    if (!SD_MMC.mkdir(tmp)) return false;
    for (size_t i = 0; i < job.count; ++i) {
        File f = SD_MMC.open(tmp + "/" + i + ".jpg", FILE_WRITE);
        const bool ok = f && f.write(job.data[i], job.len[i]) == job.len[i];
        if (f) f.close();
        if (!ok) {
            removeDir(tmp);
            return false;
        }
    }
    removeDir(dir);
    return SD_MMC.rename(tmp, dir);
}

bool sdLoad(size_t index, Job& job) {
    job.count = 0;
    if (!ready) return false;
    const size_t total = scan(0, nullptr, nullptr);
    if (total == 0) return false;
    String name;
    scan(index % total, &name, nullptr);
    if (name.length() == 0 || name.length() >= sizeof(job.eventId)) return false;
    strcpy(job.eventId, name.c_str());
    for (size_t i = 0; i < CAP_MAX_PICK; ++i) {
        File f = SD_MMC.open(String(ROOT) + "/" + name + "/" + i + ".jpg");
        if (!f) break;
        const size_t len = f.size();
        uint8_t* buf = len > 0 && len <= FRAME_MAX_BYTES ? static_cast<uint8_t*>(ps_malloc(len)) : nullptr;
        if (buf && f.read(buf, len) == len) {
            job.data[job.count] = buf;
            job.len[job.count] = len;
            ++job.count;
        } else {
            free(buf);
        }
        f.close();
    }
    if (job.count == 0) sdRemove(job.eventId);  // thư mục hỏng
    return job.count > 0;
}

void sdRemove(const char* eventId) {
    if (ready) removeDir(String(ROOT) + "/" + eventId);
}
