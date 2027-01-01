"""Cắt dữ liệu rung thành cửa sổ 1,5 giây có nhãn, trượt 0,5 giây.

    python make_windows.py pvs       # data/raw/pvs/PVS 1..9
    python make_windows.py device    # data/raw/device/<tuyến>/<lượt>.csv

Kết quả: data/processed/<nguồn>_windows.npz gồm
    X      (số cửa sổ, 150, 7): ax, ay, az, gx, gy, gz đã lọc và tốc độ km/h
    y      số thứ tự lớp trong clean.CLASSES
    run, route, start_ms    lượt chạy, tuyến đường, thời điểm đầu cửa sổ
"""

import argparse
import io
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd

from clean import (
    BINH_THUONG, CHANNELS, CLASSES, DUONG_XAU, GO_GIAM_TOC, O_GA, PVS_SENSORS,
    clean, read_device, read_pvs,
)

WINDOW = 150
STRIDE = 50
DATA = Path(__file__).resolve().parents[1] / "data"


def window_label(labels: np.ndarray, events: np.ndarray, lengths: np.ndarray) -> int | None:
    """Chọn nhãn cho một cửa sổ, trả về None nếu nhãn không rõ ràng thì bỏ cửa sổ.

    Ổ gà và gờ được nhận khi cửa sổ chứa ít nhất nửa sự kiện (hoặc nửa cửa sổ, nếu sự
    kiện dài hơn). Chỉ chạm mép sự kiện thì bỏ, vì gán lớp khác sẽ dạy sai mô hình.
    """
    for kind in (O_GA, GO_GIAM_TOC):
        inside = events[labels == kind]
        if len(inside):
            ids, counts = np.unique(inside, return_counts=True)
            enough = 2 * counts >= np.minimum(lengths[ids], len(labels))
            return kind if enough.any() else None
    if 2 * np.count_nonzero(labels == DUONG_XAU) >= len(labels):
        return DUONG_XAU
    return BINH_THUONG if (labels == BINH_THUONG).all() else None


def cut(segment: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cắt một đoạn liền mạch, trả về X, y và thời điểm đầu của từng cửa sổ."""
    values = segment[CHANNELS].to_numpy(dtype=np.float32)
    times = segment["timestamp_ms"].to_numpy()
    labels = segment["label"].to_numpy()
    events = np.cumsum(np.diff(labels, prepend=labels[0]) != 0)
    lengths = np.bincount(events)

    starts, y = [], []
    for start in range(0, len(segment) - WINDOW + 1, STRIDE):
        part = slice(start, start + WINDOW)
        label = window_label(labels[part], events[part], lengths)
        if label is not None:
            starts.append(start)
            y.append(label)
    picked = np.array(starts, dtype=int)
    index = picked[:, None] + np.arange(WINDOW)
    return values[index], np.array(y, dtype=np.int64), times[picked]


def read_runs(source: str, sensor: str) -> Iterator[tuple[str, str, pd.DataFrame]]:
    """Lần lượt trả về tên lượt chạy, tên tuyến và dữ liệu thô."""
    if source == "pvs":
        for folder in sorted((DATA / "raw" / "pvs").glob("PVS *")):
            number = int(folder.name.split()[1])
            # Ba xe lần lượt chạy cùng ba tuyến: 1-4-7, 2-5-8, 3-6-9.
            yield folder.name, f"tuyen_{(number - 1) % 3 + 1}", read_pvs(folder, sensor)
    else:
        for path in sorted((DATA / "raw" / "device").glob("*/*.csv")):
            route = path.parent.name
            yield f"{route}/{path.stem}", route, read_device(path)


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Cắt dữ liệu rung thành cửa sổ có nhãn")
    parser.add_argument("source", choices=["pvs", "device"])
    parser.add_argument("--sensor", choices=PVS_SENSORS, default="dashboard", help="vị trí cảm biến PVS")
    args = parser.parse_args()

    parts: dict[str, list[np.ndarray]] = {name: [] for name in ("X", "y", "start_ms", "run", "route")}
    print("lượt", *CLASSES, sep="\t")
    for run, route, raw in read_runs(args.source, args.sensor):
        counts = np.zeros(len(CLASSES), dtype=int)
        for segment in clean(raw, pressed=args.source == "device"):
            X, y, start_ms = cut(segment)
            counts += np.bincount(y, minlength=len(CLASSES))
            for name, value in zip(parts, (X, y, start_ms, np.full(len(y), run), np.full(len(y), route))):
                parts[name].append(value)
        print(run, *counts, sep="\t", flush=True)
    if not sum(map(len, parts["y"])):
        parser.exit(1, f"Không có cửa sổ nào, kiểm tra lại {DATA / 'raw' / args.source}\n")

    target = DATA / "processed" / f"{args.source}_windows.npz"
    arrays = {name: np.concatenate(values) for name, values in parts.items()}
    np.savez(target, **arrays)
    print("tổng", *np.bincount(arrays["y"], minlength=len(CLASSES)), sep="\t")
    print("đã ghi", target)


if __name__ == "__main__":
    main()
