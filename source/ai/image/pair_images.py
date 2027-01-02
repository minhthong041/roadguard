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

from clean import O_GA, REACTION_MS, SAME_PRESS_MS, read_device  # noqa: E402

# Lấy ảnh chụp trước cú xóc từng này mili giây
BEFORE_MAX_MS, BEFORE_MIN_MS = 600, 200
PHOTO_NAME = re.compile(r"(?:esp32_)?(\d+)\.jpe?g", re.IGNORECASE)


def press_times(ride: pd.DataFrame) -> list[int]:
    """Thời điểm bắt đầu mỗi lần bấm nút ổ gà. Giữ nút hoặc nút bị dội chỉ tính một lần."""
    presses, last = [], None
    for t in ride.loc[ride["label"] == O_GA, "timestamp_ms"]:
        if last is None or t - last > SAME_PRESS_MS:
            presses.append(int(t))
        last = t
    return presses


def shock_time(ride: pd.DataFrame, press: int) -> int:
    """Thời điểm gia tốc lệch khỏi trọng lực nhiều nhất trong khoảng trước lúc bấm."""
    strength = np.linalg.norm(ride[["ax", "ay", "az"]], axis=1)
    window = ride["timestamp_ms"].between(press - REACTION_MS, press).to_numpy()
    jolt = pd.Series(np.abs(strength - np.nanmedian(strength))[window], index=ride["timestamp_ms"][window])
    return int(jolt.idxmax())


def shocks(ride: pd.DataFrame) -> dict[int, int]:
    """Cú xóc -> lần bấm đầu tiên của nó. Bấm hai lần cho một cú xóc chỉ tính một ổ gà."""
    found: dict[int, int] = {}
    for press in press_times(ride):
        found.setdefault(shock_time(ride, press), press)
    return found


def photo_times(folder: Path) -> list[tuple[int, Path]]:
    found = ((PHOTO_NAME.fullmatch(path.name), path) for path in folder.iterdir())
    return sorted((int(match[1]), path) for match, path in found if match)


def pair(ride: pd.DataFrame, folder: Path) -> list[dict]:
    """Mỗi dòng là một ảnh nằm trong khoảng cần lấy trước một cú xóc ổ gà."""
    photos = photo_times(folder)
    rows = []
    for shock, press in shocks(ride).items():
        at = ride.loc[ride["timestamp_ms"] == shock].iloc[0]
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
    for row in rows:
        name = f"{run}_{row['image']}"
        shutil.copy2(args.images / row["image"], args.out / "images" / name)
        row["image"] = name
    columns = ["press_ms", "shock_ms", "image", "offset_ms", "speed_kmh", "lat", "lon"]
    pd.DataFrame(rows, columns=columns).to_csv(args.out / f"{run}.csv", index=False)

    presses = list(shocks(ride).values())
    matched = {row["press_ms"] for row in rows}
    print(f"{len(matched)}/{len(presses)} ổ gà đã bấm nút có ảnh, chép {len(rows)} ảnh vào {args.out / 'images'}")
    for press in presses:
        if press not in matched:
            print(f"  Không có ảnh cho lần bấm lúc {press} ms")


if __name__ == "__main__":
    main()
