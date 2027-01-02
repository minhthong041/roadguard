"""Ghép ảnh của ESP32-CAM với lần bấm nút ổ gà trong CSV (mục 9.2 và 9.6 tài liệu tổng quan).

Người đi xe bấm nút sau khi đã xóc, nên ảnh được lấy trước cú xóc chứ không phải trước lúc bấm,
nếu không ảnh có thể chụp khi xe đã qua ổ gà.

Chạy tại source/ai, mỗi lần một lượt chạy:

    python image/pair_images.py data/raw/device/<tuyến>/<lượt>.csv <thư mục ảnh của lượt đó>

Tên ảnh là thời gian chụp theo đồng hồ ESP32 (esp32_<ms>.jpg hoặc <ms>.jpg), cùng gốc với cột timestamp_ms.
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI / "vibration"))

from clean import GPS, GPS_TIMEOUT_MS, IMU, MAX_GAP_MS, O_GA, REACTION_MS, SAME_PRESS_MS, read_device  # noqa: E402

# Lấy ảnh chụp trước cú xóc từng này mili giây
BEFORE_MAX_MS, BEFORE_MIN_MS = 600, 200
# Gia tốc lệch khỏi trọng lực từ mức này (m/s²) mới coi là một cú xóc riêng; chỉnh khi có dữ liệu tự thu
CLEAR_JOLT = 5.0
PHOTO_NAME = re.compile(r"(?:esp32_)?(\d+)\.jpe?g", re.IGNORECASE)


def press_times(ride: pd.DataFrame) -> list[int]:
    """Thời điểm bắt đầu mỗi lần bấm nút ổ gà. Giữ nút hoặc nút bị dội chỉ tính một lần."""
    presses, last = [], None
    for t in ride.loc[ride["label"] == O_GA, "timestamp_ms"]:
        if last is None or t - last > SAME_PRESS_MS:
            presses.append(int(t))
        last = t
    return presses


def jolts(ride: pd.DataFrame, after: int, press: int) -> pd.Series:
    """Độ lệch gia tốc khỏi trọng lực của các mẫu trong khoảng [after, press], đánh chỉ số theo thời gian."""
    strength = np.linalg.norm(ride[IMU[:3]], axis=1)
    window = ride["timestamp_ms"].between(after, press).to_numpy()
    return pd.Series(np.abs(strength - np.nanmedian(strength))[window], index=ride["timestamp_ms"][window])


def shock_time(ride: pd.DataFrame, press: int) -> int:
    """Thời điểm gia tốc lệch khỏi trọng lực nhiều nhất trong khoảng trước lúc bấm."""
    return int(jolts(ride, press - REACTION_MS, press).idxmax())


def shocks(ride: pd.DataFrame) -> tuple[dict[int, int], dict[int, str]]:
    """(cú xóc -> lần bấm của nó, lần bấm bị bỏ -> lý do)."""
    ride = ride.dropna(subset=IMU)
    step = ride["timestamp_ms"].diff()
    after_gap = ride["timestamp_ms"][(step > MAX_GAP_MS) | (step < 0)]
    found: dict[int, int] = {}
    skipped: dict[int, str] = {}
    previous = None
    for press in press_times(ride):
        first = press - REACTION_MS
        peak = shock_time(ride, press)
        if peak in found:
            # Trùng cú xóc của lần trước: ổ gà thứ hai ở gần thì phải có cú xóc rõ sau lần bấm đó
            first = previous + 1
            own = jolts(ride, first, press)
            peak = int(own.idxmax()) if own.max() >= CLEAR_JOLT else None
        previous = press
        # Cú xóc thật có thể nằm trong chỗ hở, chọn thời điểm khác sẽ chép nhầm ảnh
        if after_gap.between(first, press, inclusive="right").any():
            skipped[press] = "dữ liệu bị hở trước lúc bấm"
        elif peak is None:
            skipped[press] = "coi là bấm lặp cho cú xóc trước"
        else:
            found[peak] = press
    return found, skipped


def photo_times(folder: Path) -> list[tuple[int, Path]]:
    found = ((PHOTO_NAME.fullmatch(path.name), path) for path in folder.iterdir())
    return sorted((int(match[1]), path) for match, path in found if match)


def pair(ride: pd.DataFrame, folder: Path) -> list[dict]:
    """Mỗi dòng là một ảnh nằm trong khoảng cần lấy trước một cú xóc ổ gà."""
    photos = photo_times(folder)
    rows = []
    for shock, press in shocks(ride)[0].items():
        # GPS chỉ có 1 Hz: lấy giá trị gần nhất trước cú xóc, như resample trong clean.py
        fixed = ride.loc[ride["timestamp_ms"].between(shock - GPS_TIMEOUT_MS, shock), GPS].dropna()
        at = fixed.iloc[-1] if len(fixed) else pd.Series(np.nan, index=GPS)
        rows += [{"press_ms": press, "shock_ms": shock, "image": path.name, "offset_ms": shock - t,
                  "speed_kmh": at["speed_kmh"], "lat": at["lat"], "lon": at["lon"]}
                 for t, path in photos if BEFORE_MIN_MS <= shock - t <= BEFORE_MAX_MS]
    return rows


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Ghép ảnh với lần bấm nút ổ gà của một lượt chạy")
    ap.add_argument("csv", type=Path)
    ap.add_argument("images", type=Path)
    ap.add_argument("--out", type=Path, default=AI / "data" / "processed" / "pairs")
    args = ap.parse_args(argv)

    ride = read_device(args.csv)
    if not photo_times(args.images):
        sys.exit(f"{args.images}: không có ảnh nào tên dạng esp32_<ms>.jpg")

    # Thêm tên tuyến và lượt vào tên ảnh để các lượt không đè lên nhau
    run = f"{args.csv.resolve().parent.name}_{args.csv.stem}"
    rows = pair(ride, args.images)
    (args.out / "images").mkdir(parents=True, exist_ok=True)
    # Chạy lại một lượt thì xóa ảnh lần trước đã chép, theo đúng bảng ghép cũ
    table = args.out / f"{run}.csv"
    if table.exists():
        for name in pd.read_csv(table)["image"]:
            (args.out / "images" / name).unlink(missing_ok=True)
    for row in rows:
        name = f"{run}_{row['image']}"
        shutil.copy2(args.images / row["image"], args.out / "images" / name)
        row["image"] = name
    columns = ["press_ms", "shock_ms", "image", "offset_ms", "speed_kmh", "lat", "lon"]
    pd.DataFrame(rows, columns=columns).to_csv(table, index=False)

    found, skipped = shocks(ride)
    presses = list(found.values())
    matched = {row["press_ms"] for row in rows}
    print(f"{len(matched)}/{len(presses)} ổ gà đã bấm nút có ảnh, chép {len(rows)} ảnh vào {args.out / 'images'}")
    for press in presses:
        if press not in matched:
            print(f"  Không có ảnh cho lần bấm lúc {press} ms")
    for press, reason in skipped.items():
        print(f"  Bỏ lần bấm lúc {press} ms: {reason}")


if __name__ == "__main__":
    main()
