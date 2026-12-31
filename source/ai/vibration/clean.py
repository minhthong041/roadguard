"""Đọc CSV rung và làm sạch: về đúng 100 Hz, lọc thông cao, bỏ đoạn đi chậm hoặc mất GPS.

Đầu ra dùng chung cho mọi nguồn: gia tốc m/s², tốc độ quay độ/giây, tốc độ xe km/h.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import butter, sosfilt, sosfilt_zi

CLASSES = ["binh_thuong", "o_ga", "go_giam_toc", "duong_xau"]
BINH_THUONG, O_GA, GO_GIAM_TOC, DUONG_XAU = range(4)
KHONG_DUNG = -1  # mẫu không thuộc lớp nào, cửa sổ chứa nó không được coi là bình thường

IMU = ["ax", "ay", "az", "gx", "gy", "gz"]
CHANNELS = [*IMU, "speed_kmh"]
GPS = ["speed_kmh", "lat", "lon"]
COLUMNS = ["timestamp_ms", *IMU, *GPS, "label"]

STEP_MS = 10  # 100 Hz
MAX_GAP_MS = 50  # hở lâu hơn thì cắt thành hai đoạn, không nội suy
GPS_TIMEOUT_MS = 2000
MIN_SPEED_KMH = 5.0
HIGHPASS_HZ = 0.5

# Người đi xe bấm nút sau cú xóc. Hai giá trị dưới là khởi đầu, cần chỉnh khi có dữ liệu tự thu.
REACTION_MS = 2000  # tìm cú xóc trong khoảng này trước lúc bấm
SHOCK_HALF_MS = {O_GA: 250, GO_GIAM_TOC: 500}  # gờ dài hơn vì có cú nảy của cả hai bánh
SAME_PRESS_MS = 300  # hai lần bấm cùng nút sát nhau hơn mức này là một lần (nút bị dội)

PVS_SENSORS = ["dashboard", "above_suspension", "below_suspension"]


def read_device(path: Path) -> pd.DataFrame:
    """Đọc CSV của thiết bị, định dạng ở mục 9.2 tài liệu tổng quan."""
    df = pd.read_csv(path, skipinitialspace=True)
    missing = [name for name in COLUMNS if name not in df.columns]
    if missing:
        raise ValueError(f"{path}: thiếu cột {', '.join(missing)}")
    df = df[COLUMNS].dropna(subset=["timestamp_ms"])
    df["label"] = df["label"].fillna(BINH_THUONG).astype(int)
    if not df["label"].between(0, len(CLASSES) - 1).all():
        raise ValueError(f"{path}: cột label chỉ được có giá trị 0 đến 3")
    # Chưa bắt được vệ tinh thì nhiều thư viện GPS trả về tọa độ 0, 0.
    df.loc[(df["lat"] == 0) & (df["lon"] == 0), GPS] = np.nan
    return df


def read_pvs(folder: Path, sensor: str = "dashboard") -> pd.DataFrame:
    """Đọc một lượt chạy PVS và đổi về cùng cột, đơn vị và nhãn với thiết bị."""
    axes = {f"{kind}_{axis}_{sensor}": f"{kind[0]}{axis}" for kind in ("acc", "gyro") for axis in "xyz"}
    raw = pd.read_csv(
        folder / "dataset_gps_mpu_left.csv",
        usecols=["timestamp", "timestamp_gps", "latitude", "longitude", "speed", *axes],
    )
    bumps = ["speed_bump_asphalt", "speed_bump_cobblestone"]
    marks = pd.read_csv(
        folder / "dataset_labels.csv", usecols=[*bumps, "good_road_left", "bad_road_left"]
    )
    if len(raw) != len(marks):
        raise ValueError(f"{folder}: file cảm biến và file nhãn khác số dòng")

    df = raw.rename(columns={**axes, "latitude": "lat", "longitude": "lon"})
    df["timestamp_ms"] = (raw["timestamp"] * 1000).round().astype("int64")
    df["speed_kmh"] = raw["speed"] * 3.6
    stale = (raw["timestamp"] - raw["timestamp_gps"]) * 1000 > GPS_TIMEOUT_MS
    df.loc[stale, GPS] = np.nan
    # Đường "regular" nằm giữa tốt và xấu nên không gán lớp nào.
    df["label"] = np.select(
        [marks[bumps].any(axis=1), marks["bad_road_left"] == 1, marks["good_road_left"] == 1],
        [GO_GIAM_TOC, DUONG_XAU, BINH_THUONG],
        KHONG_DUNG,
    )
    return df[COLUMNS]


def resample(df: pd.DataFrame) -> pd.DataFrame:
    """Đưa một đoạn liền mạch về lưới đều 10 ms."""
    old = df["timestamp_ms"].to_numpy(dtype=float)
    new = np.arange(old[0], old[-1] + 1, STEP_MS)
    out = pd.DataFrame({"timestamp_ms": new.astype("int64")})
    for name in IMU:
        out[name] = np.interp(new, old, df[name])

    # GPS chỉ có 1 Hz: giữ giá trị gần nhất trước đó, quá 2 giây thì coi là mất.
    fixed = df[["timestamp_ms", *GPS]].dropna().astype({"timestamp_ms": "int64"})
    out = pd.merge_asof(out, fixed, on="timestamp_ms", tolerance=GPS_TIMEOUT_MS)

    labels = df["label"].to_numpy()
    middle = (old[1:] + old[:-1]) / 2
    out["label"] = labels[np.searchsorted(middle, new)]
    # Ghi lại nhãn nút bấm vào ô gần nhất, để lần bấm chỉ dài một mẫu không bị rơi mất.
    slots = np.clip(np.rint((old - old[0]) / STEP_MS).astype(int), 0, len(new) - 1)
    pressed = labels > BINH_THUONG
    out.loc[slots[pressed], "label"] = labels[pressed]
    return out


def highpass(values: np.ndarray) -> np.ndarray:
    """Butterworth bậc 2, chỉ dùng mẫu quá khứ nên ESP32 tính lại được y hệt."""
    sos = butter(2, HIGHPASS_HZ, "highpass", fs=1000 / STEP_MS, output="sos")
    start = sosfilt_zi(sos)[:, :, None] * values[0]
    return sosfilt(sos, values, axis=0, zi=start)[0]


def align_presses(labels: np.ndarray, imu: np.ndarray) -> np.ndarray:
    """Dời nhãn ổ gà và gờ từ lúc bấm nút về cú xóc mạnh nhất ngay trước đó.

    Dùng được cả khi nút chỉ ghi một mẫu lẫn khi ghi suốt lúc giữ nút. Phần còn lại quanh
    lần bấm thành KHONG_DUNG, vì không chắc đó là đường bình thường.
    Đường xấu kéo dài nên giữ nguyên, chỉ bỏ khoảng trễ trước lúc bấm.
    """
    reaction = REACTION_MS // STEP_MS
    edges = np.flatnonzero(np.diff(labels)) + 1
    presses: list[list[int]] = []  # [lớp, mẫu đầu, mẫu sau cuối]
    for start, end in zip([0, *edges], [*edges, len(labels)]):
        kind = int(labels[start])
        if kind <= BINH_THUONG:
            continue
        if presses and presses[-1][0] == kind and (start - presses[-1][2]) * STEP_MS <= SAME_PRESS_MS:
            presses[-1][2] = end
        else:
            presses.append([kind, start, end])

    out = labels.copy()
    strength = np.linalg.norm(imu[:, :3], axis=1)
    shocks = []
    previous_end = 0
    for kind, start, end in presses:
        # Không lùi quá lần bấm trước, để hai ổ gà gần nhau không nhận chung một cú xóc.
        first = max(start - reaction, previous_end)
        before = out[first:start]
        before[before == BINH_THUONG] = KHONG_DUNG
        if kind in SHOCK_HALF_MS:
            out[start:end] = KHONG_DUNG
            shocks.append((kind, first + int(strength[first:end].argmax())))
        previous_end = end
    # Ghi cú xóc sau cùng để lần bấm kế tiếp không xóa mất.
    for kind, peak in shocks:
        half = SHOCK_HALF_MS[kind] // STEP_MS
        out[max(peak - half, 0) : peak + half + 1] = kind
    return out


def clean(df: pd.DataFrame, pressed: bool = False) -> list[pd.DataFrame]:
    """Trả về các đoạn liền mạch 100 Hz đã lọc, chỉ gồm lúc xe chạy từ 5 km/h và có GPS.

    pressed=True khi nhãn đến từ nút bấm trên thiết bị, cần bù độ trễ của người bấm.
    """
    df = df.dropna(subset=IMU)
    df = df[df["timestamp_ms"].diff() != 0]
    step = df["timestamp_ms"].diff()
    # Thời gian lùi lại nghĩa là thiết bị vừa khởi động lại.
    stretch = ((step < 0) | (step > MAX_GAP_MS)).cumsum()

    segments = []
    for _, part in df.groupby(stretch):
        part = resample(part)
        # Lọc trước khi bỏ đoạn chậm, vì trên thiết bị bộ lọc cũng chạy liên tục.
        part[IMU] = highpass(part[IMU].to_numpy())
        if pressed:
            part["label"] = align_presses(part["label"].to_numpy(), part[IMU].to_numpy())
        keep = part[GPS].notna().all(axis=1) & (part["speed_kmh"] >= MIN_SPEED_KMH)
        block = (keep != keep.shift()).cumsum()
        segments += [seg.reset_index(drop=True) for _, seg in part[keep].groupby(block[keep])]
    return segments
