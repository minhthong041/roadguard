"""Gộp 3 bộ ảnh công khai thành một bộ YOLO một lớp `o_ga`, chia train/val/test không lộ dữ liệu.

    python prepare_public.py                   # ghi vào data/processed/images_yolo/
    python prepare_public.py --empty-ratio 2   # giữ nhiều ảnh không có ổ gà hơn trong tập train

Ảnh ra CHƯA che biển số và khuôn mặt, không tải lên Roboflow khi chưa che.
"""

import argparse
import io
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image

DATA = Path(__file__).resolve().parents[1] / "data"
SETS = ["train", "val", "test"]
VAL, TEST = 0.15, 0.15
MIN_SIDE_PX = 2  # khung mỏng hơn là lỗi gán nhãn
SAME_SCENE_GAP = timedelta(seconds=120)
SAME_SCENE_BITS = 50  # trên 256 bit của image_hash

Box = tuple[float, float, float, float]  # x1, y1, x2, y2 theo tỉ lệ 0..1


@dataclass
class Sample:
    source: str
    image: Path
    boxes: list[Box]
    manhole: bool = False
    split: str = "train"

    @property
    def name(self) -> str:
        return f"{self.source}_{self.image.stem}"


def clean_box(box: Box, width: int, height: int) -> Box | None:
    """Cắt khung về trong ảnh, trả None nếu khung quá mỏng."""
    x1, y1, x2, y2 = (min(max(value, 0.0), 1.0) for value in box)
    if (x2 - x1) * width < MIN_SIDE_PX or (y2 - y1) * height < MIN_SIDE_PX:
        return None
    return x1, y1, x2, y2


def read_voc(path: Path, label: str, size: tuple[int, int]) -> list[Box]:
    """Đọc khung có tên `label` trong file Pascal VOC."""
    root = ET.parse(path).getroot()
    width, height = (int(root.findtext(f"size/{key}", "0")) for key in ("width", "height"))
    if (width, height) != size:
        raise ValueError(f"{path.name}: nhãn ghi cỡ {width}x{height}, ảnh thật {size[0]}x{size[1]}")
    boxes = []
    for item in root.iter("object"):
        if item.findtext("name") != label:
            continue
        x1, y1, x2, y2 = (
            float(item.findtext(f"bndbox/{key}", "nan")) for key in ("xmin", "ymin", "xmax", "ymax")
        )
        box = clean_box((x1 / width, y1 / height, x2 / width, y2 / height), width, height)
        if box:
            boxes.append(box)
    return boxes


def read_corners(text: str, label: int, size: tuple[int, int]) -> list[Box]:
    """Đổi nhãn 4 góc `lớp x1 y1 ... x4 y4` thành khung chữ nhật bao quanh."""
    boxes = []
    for line in text.splitlines():
        if not line.strip():
            continue
        kind, *values = line.split()
        if len(values) != 8:
            raise ValueError(f"cần 8 tọa độ, dòng có {len(values)}: {line}")
        if int(kind) == label:
            x, y = [float(v) for v in values[::2]], [float(v) for v in values[1::2]]
            box = clean_box((min(x), min(y), max(x), max(y)), *size)
            if box:
                boxes.append(box)
    return boxes


def image_size(path: Path) -> tuple[int, int]:
    with Image.open(path) as image:
        return image.size


def image_hash(path: Path) -> np.ndarray:
    """Mã 256 bit theo chênh lệch sáng tối, ảnh gần giống nhau thì khác ít bit."""
    with Image.open(path) as image:
        small = np.asarray(image.convert("L").resize((17, 16), Image.Resampling.BOX))
    return (small[:, 1:] > small[:, :-1]).ravel()


def taken_at(name: str) -> datetime | None:
    """Giờ chụp trong tên file của bộ nắp cống, None nếu tên chỉ có số thứ tự."""
    match = re.search(r"(\d{4})-(\d\d)-(\d\d)-(\d\d)h(\d\d)m(\d\d)s", name) or re.match(
        r"(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)", name
    )
    return datetime(*map(int, match.groups())) if match else None


def scene_groups(names: list[str], hashes: list[np.ndarray]) -> np.ndarray:
    """Số nhóm của từng ảnh, `names` đã xếp theo thứ tự chụp.

    Chỉ tách nhóm khi chắc là sang cảnh khác: cách nhau lâu và ảnh cũng khác hẳn.
    Ảnh không ghi giờ thì nằm chung nhóm với ảnh không ghi giờ liền trước.
    """
    groups = [0]
    for i in range(1, len(names)):
        before, now = taken_at(names[i - 1]), taken_at(names[i])
        if before and now:
            far = not timedelta(0) <= now - before <= SAME_SCENE_GAP
            new = far and int((hashes[i] != hashes[i - 1]).sum()) > SAME_SCENE_BITS
        else:
            new = (before is None) != (now is None)
        groups.append(groups[-1] + new)
    return np.array(groups)


def split_groups(groups: np.ndarray, positive: np.ndarray, seed: int = 0) -> np.ndarray:
    """Chia nguyên nhóm, chọn cách gần tỉ lệ nhất cho cả ảnh có và không có ổ gà."""
    counts = np.stack([np.bincount(groups, positive), np.bincount(groups, ~positive)], axis=1)
    share = counts / np.maximum(counts.sum(axis=0), 1)
    ratios = np.array([1 - VAL - TEST, VAL, TEST])
    plans = np.random.default_rng(seed).choice(len(SETS), size=(5000, len(counts)), p=ratios)
    result = np.stack([(plans == part).astype(float) @ share for part in range(len(SETS))], axis=1)
    best = plans[np.abs(result - ratios[:, None]).sum(axis=(1, 2)).argmin()]
    return np.array(SETS)[best[groups]]


def load_potholes(raw: Path) -> list[Sample]:
    """Ảnh rời từ nhiều nguồn: giữ tập test của tác giả, lấy thêm val từ phần train."""
    folder = raw / "potholes"
    plan = json.loads((folder / "splits.json").read_text(encoding="utf-8"))
    order = np.random.default_rng(0).permutation(sorted(plan["train"]))
    val = set(order[: round(VAL * (len(plan["train"]) + len(plan["test"])))].tolist())
    samples = []
    for name in sorted(plan["train"] + plan["test"]):
        label = folder / "annotated-images" / name
        image = label.with_suffix(".jpg")
        split = "test" if name in plan["test"] else "val" if name in val else "train"
        boxes = read_voc(label, "pothole", image_size(image))
        samples.append(Sample("potholes", image, boxes, split=split))
    return samples


def load_rdd(raw: Path) -> list[Sample]:
    """Cả bộ vào train: cùng một chỗ đường nằm ở nhiều số thứ tự xa nhau nên không tách sạch được."""
    folder = raw / "rdd2022_china_motorbike/data/China_MotorBike/train"
    return [
        Sample("rdd", image, read_voc(folder / f"annotations/xmls/{image.stem}.xml", "D40", image_size(image)))
        for image in sorted((folder / "images").glob("*.jpg"))
    ]


def load_manholes(raw: Path) -> list[Sample]:
    """Ảnh cắt từ video: các ảnh chụp liền nhau phải nằm cùng một tập."""
    folder = raw / "potholes_cracks_manholes/data/data"
    images = sorted((folder / "images").glob("*.jpg"))
    samples = []
    for image in images:
        text = (folder / f"labels/{image.stem}.txt").read_text(encoding="utf-8")
        size = image_size(image)
        samples.append(
            Sample("manholes", image, read_corners(text, 0, size), bool(read_corners(text, 2, size)))
        )
    groups = scene_groups([image.name for image in images], [image_hash(image) for image in images])
    splits = split_groups(groups, np.array([bool(sample.boxes) for sample in samples]))
    for sample, split in zip(samples, splits):
        sample.split = str(split)
    return samples


LOADERS = {
    "potholes": load_potholes,
    "rdd2022_china_motorbike": load_rdd,
    "potholes_cracks_manholes": load_manholes,
}


def limit_empty(samples: list[Sample], ratio: float, seed: int = 0) -> list[Sample]:
    """Bớt ảnh không có ổ gà trong train, ưu tiên giữ ảnh nắp cống vì dễ báo nhầm nhất."""
    train = [s for s in samples if s.split == "train"]
    empty = [s for s in train if not s.boxes]
    np.random.default_rng(seed).shuffle(empty)
    empty.sort(key=lambda s: not s.manhole)
    kept = empty[: round(ratio * (len(train) - len(empty)))]
    names = {s.name for s in kept}
    return [s for s in samples if s.split != "train" or s.boxes or s.name in names]


def yolo_text(boxes: list[Box]) -> str:
    return "".join(
        f"0 {(x1 + x2) / 2:.6f} {(y1 + y2) / 2:.6f} {x2 - x1:.6f} {y2 - y1:.6f}\n"
        for x1, y1, x2, y2 in boxes
    )


def write(samples: list[Sample], out: Path) -> None:
    """Ghi vào thư mục tạm rồi mới đổi tên, để không lẫn với kết quả lần trước."""
    part = out.with_name(out.name + ".part")
    if part.exists():
        shutil.rmtree(part)
    for split in SETS:
        (part / "images" / split).mkdir(parents=True)
        (part / "labels" / split).mkdir(parents=True)
    for sample in samples:
        shutil.copyfile(sample.image, part / "images" / sample.split / f"{sample.name}.jpg")
        label = part / "labels" / sample.split / f"{sample.name}.txt"
        label.write_text(yolo_text(sample.boxes), encoding="utf-8")
    (part / "data.yaml").write_text(
        "train: images/train\nval: images/val\ntest: images/test\nnames:\n  0: o_ga\n", encoding="utf-8"
    )
    if out.exists():
        shutil.rmtree(out)
    part.replace(out)


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Gộp ảnh công khai thành bộ YOLO một lớp o_ga")
    parser.add_argument(
        "--empty-ratio", type=float, default=1.0,
        help="số ảnh không có ổ gà cho mỗi ảnh có ổ gà trong train (mặc định 1)",
    )
    args = parser.parse_args()

    missing = [name for name in LOADERS if not (DATA / "raw" / name).exists()]
    if missing:
        parser.exit(1, f"Thiếu dữ liệu: {', '.join(missing)}. Chạy data/download_public.py trước.\n")
    samples = [sample for load in LOADERS.values() for sample in load(DATA / "raw")]
    samples = limit_empty(samples, args.empty_ratio)

    count = Counter((s.split, s.source, bool(s.boxes)) for s in samples)
    print("tập", "nguồn", "có ổ gà", "không có", "số khung", sep="\t")
    for split in SETS:
        for source in ("potholes", "rdd", "manholes"):
            boxes = sum(len(s.boxes) for s in samples if (s.split, s.source) == (split, source))
            print(split, source, count[split, source, True], count[split, source, False], boxes, sep="\t")
    out = DATA / "processed" / "images_yolo"
    write(samples, out)
    print("đã ghi", out)
    print("CHÚ Ý: ảnh chưa che biển số và khuôn mặt, chưa được tải lên Roboflow.")


if __name__ == "__main__":
    main()
