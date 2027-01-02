"""Gộp 3 bộ ảnh công khai thành một bộ YOLO một lớp `o_ga`, chia train/val/test không lộ dữ liệu.

    python prepare_public.py                   # ghi vào data/processed/images_yolo/
    python prepare_public.py --empty-ratio 2   # giữ nhiều ảnh không có ổ gà hơn trong tập train
    python prepare_public.py --rdd-min-side 0  # giữ cả ảnh RDD có khung ổ gà rất nhỏ

Ảnh ra CHƯA che biển số và khuôn mặt, không tải lên Roboflow khi chưa che.
"""

import argparse
import io
import json
import re
import shutil
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image

DATA = Path(__file__).resolve().parents[1] / "data"
SETS = ["train", "val", "test"]
VAL, TEST = 0.15, 0.15
MIN_SIDE_PX = 2  # khung mỏng hơn là lỗi gán nhãn
RDD_MIN_SIDE_PX = 24  # khung RDD nhỏ hơn phần lớn là vết bong nông, mẻ nhỏ
SERIES_SIZE = (720, 720)  # loạt ảnh đường đất giống nhau trong Annotated Potholes
UNTIMED_DAY = date(2025, 3, 16)  # ảnh nắp cống không ghi giờ chụp cùng những đoạn phố với buổi này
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


def train_only(name: str) -> bool:
    """Ảnh nắp cống không ghi giờ, và buổi chụp cùng đoạn phố với chúng."""
    taken = taken_at(name)
    return taken is None or taken.date() == UNTIMED_DAY


def scene_groups(times: list[datetime], hashes: list[np.ndarray]) -> np.ndarray:
    """Số nhóm của từng ảnh, `times` phải tăng dần.

    Chỉ tách nhóm khi chắc là sang cảnh khác: cách nhau lâu và ảnh cũng khác hẳn.
    Sau đó gộp các nhóm có ảnh gần giống nhau, vì có đoạn video được cắt ảnh hai lần cách nhau vài phút.
    """
    if times != sorted(times):
        raise ValueError("ảnh phải xếp theo giờ chụp")
    groups = [0]
    for i in range(1, len(times)):
        far = times[i] - times[i - 1] > SAME_SCENE_GAP
        groups.append(groups[-1] + (far and int((hashes[i] != hashes[i - 1]).sum()) > SAME_SCENE_BITS))
    result, codes = np.array(groups), np.array(hashes)
    for i, code in enumerate(codes):
        similar = (codes != code).sum(axis=1) <= SAME_SCENE_BITS
        for group in np.unique(result[similar]):
            result[result == group] = result[i]
    return np.unique(result, return_inverse=True)[1]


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
    """Loạt ảnh 720x720 vào train. Còn lại giữ tập test của tác giả, lấy thêm val từ phần train."""
    folder = raw / "potholes"
    plan = json.loads((folder / "splits.json").read_text(encoding="utf-8"))
    labels = {name: folder / "annotated-images" / name for name in sorted(plan["train"] + plan["test"])}
    sizes = {name: image_size(label.with_suffix(".jpg")) for name, label in labels.items()}
    single = [name for name in labels if sizes[name] != SERIES_SIZE]
    test = set(plan["test"]).intersection(single)
    order = np.random.default_rng(0).permutation([name for name in single if name not in test])
    val = set(order[: round(VAL * len(single))].tolist())
    samples = []
    for name, label in labels.items():
        split = "test" if name in test else "val" if name in val else "train"
        boxes = read_voc(label, "pothole", sizes[name])
        samples.append(Sample("potholes", label.with_suffix(".jpg"), boxes, split=split))
    return samples


def has_small_box(boxes: list[Box], size: tuple[int, int], min_side: float) -> bool:
    return any(min((x2 - x1) * size[0], (y2 - y1) * size[1]) < min_side for x1, y1, x2, y2 in boxes)


def load_rdd(raw: Path, min_side: float = RDD_MIN_SIDE_PX) -> list[Sample]:
    """Cả bộ vào train: cùng một chỗ đường nằm ở nhiều số thứ tự xa nhau nên không tách sạch được.

    Ảnh có khung nhỏ thì bỏ cả ảnh. Chỉ bỏ khung thì chỗ hư còn lại sẽ thành nền.
    """
    folder = raw / "rdd2022_china_motorbike/data/China_MotorBike/train"
    samples = []
    for image in sorted((folder / "images").glob("*.jpg")):
        size = image_size(image)
        boxes = read_voc(folder / f"annotations/xmls/{image.stem}.xml", "D40", size)
        if not has_small_box(boxes, size, min_side):
            samples.append(Sample("rdd", image, boxes))
    return samples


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
    timed = [(taken, s) for s in samples if (taken := taken_at(s.image.name)) and not train_only(s.image.name)]
    timed.sort(key=lambda pair: pair[0])  # tên file có nhiều kiểu, xếp theo tên không ra thứ tự chụp
    groups = scene_groups([taken for taken, _ in timed], [image_hash(s.image) for _, s in timed])
    splits = split_groups(groups, np.array([bool(s.boxes) for _, s in timed]))
    for (_, sample), split in zip(timed, splits):
        sample.split = str(split)
    return samples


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


def rename(source: Path, target: Path, tries: int = 10) -> None:
    """Đổi tên thư mục. Trên Windows, chương trình khác có thể đang giữ nó trong chốc lát."""
    for left in reversed(range(tries)):
        try:
            source.replace(target)
            return
        except PermissionError:
            if not left:
                raise
            time.sleep(0.5)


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
    rename(part, out)


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Gộp ảnh công khai thành bộ YOLO một lớp o_ga")
    parser.add_argument(
        "--empty-ratio", type=float, default=1.0,
        help="số ảnh không có ổ gà cho mỗi ảnh có ổ gà trong train (mặc định 1)",
    )
    parser.add_argument(
        "--rdd-min-side", type=float, default=RDD_MIN_SIDE_PX,
        help=f"bỏ ảnh RDD có khung ổ gà cạnh ngắn dưới số px này (mặc định {RDD_MIN_SIDE_PX}, 0 là giữ hết)",
    )
    args = parser.parse_args()

    folders = ("potholes", "rdd2022_china_motorbike", "potholes_cracks_manholes")
    missing = [name for name in folders if not (DATA / "raw" / name).exists()]
    if missing:
        parser.exit(1, f"Thiếu dữ liệu: {', '.join(missing)}. Chạy data/download_public.py trước.\n")
    raw = DATA / "raw"
    samples = load_potholes(raw) + load_rdd(raw, args.rdd_min_side) + load_manholes(raw)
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
