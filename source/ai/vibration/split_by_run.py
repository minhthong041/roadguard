"""Chia cửa sổ thành train/val/test theo lượt chạy hoặc theo tuyến, không xáo từng cửa sổ.

    python split_by_run.py pvs                 # giữ nguyên từng lượt chạy
    python split_by_run.py pvs --by route      # thử trên tuyến chưa gặp, cần ít nhất 3 tuyến

Kết quả: data/processed/<nguồn>_split_<run|route>.json ghi tên nhóm của từng tập.
"""

import argparse
import io
import itertools
import json
import sys
from pathlib import Path

import numpy as np

from clean import CLASSES

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"
SETS = ["train", "val", "test"]
RATIOS = np.array([0.70, 0.15, 0.15])
MAX_TRIES = 20_000


def split(groups: np.ndarray, y: np.ndarray, seed: int = 0) -> dict[str, list[str]]:
    """Chọn cách chia nguyên nhóm sao cho từng lớp gần tỉ lệ 70/15/15 nhất."""
    names, index = np.unique(groups, return_inverse=True)
    if len(names) < len(SETS):
        raise ValueError(f"cần ít nhất {len(SETS)} nhóm để chia, hiện có {len(names)}")
    counts = np.zeros((len(names), len(CLASSES)))
    np.add.at(counts, (index, y), 1)
    counts = counts[:, counts.sum(axis=0) > 0]
    share = counts / counts.sum(axis=0)

    if len(SETS) ** len(names) <= MAX_TRIES:
        plans = np.array(list(itertools.product(range(len(SETS)), repeat=len(names))))
    else:
        rng = np.random.default_rng(seed)
        plans = rng.choice(len(SETS), size=(MAX_TRIES, len(names)), p=RATIOS)
    # result[cách chia, tập, lớp] = phần của lớp đó nằm trong tập.
    result = np.stack([(plans == part).astype(float) @ share for part in range(len(SETS))], axis=1)
    error = np.abs(result - RATIOS[:, None]).sum(axis=(1, 2))
    # Tập thiếu hẳn một lớp thì không đo được lớp đó, tập rỗng lại càng không dùng được.
    empty = np.stack([(plans == part).sum(axis=1) == 0 for part in range(len(SETS))], axis=1)
    error += 10 * (result == 0).sum(axis=(1, 2)) + 1000 * empty.sum(axis=1)
    best = plans[error.argmin()]
    return {name: names[best == part].tolist() for part, name in enumerate(SETS)}


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Chia train/val/test theo lượt chạy hoặc tuyến")
    parser.add_argument("source", choices=["pvs", "device"])
    parser.add_argument("--by", choices=["run", "route"], default="run")
    args = parser.parse_args()

    with np.load(PROCESSED / f"{args.source}_windows.npz") as data:
        groups, y = data[args.by], data["y"]
    try:
        plan = split(groups, y)
    except ValueError as error:
        parser.exit(1, f"Không chia được: {error}\n")

    print("tập", *CLASSES, "nhóm", sep="\t")
    for name, members in plan.items():
        counts = np.bincount(y[np.isin(groups, members)], minlength=len(CLASSES))
        print(name, *counts, ", ".join(members), sep="\t")
        for kind, total in enumerate(np.bincount(y, minlength=len(CLASSES))):
            if total and not counts[kind]:
                print(f"  CẢNH BÁO: tập {name} không có lớp {CLASSES[kind]}")
    target = PROCESSED / f"{args.source}_split_{args.by}.json"
    target.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print("đã ghi", target)


if __name__ == "__main__":
    main()
