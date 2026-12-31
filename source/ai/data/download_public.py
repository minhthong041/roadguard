"""Tải dữ liệu công khai (rung PVS và ảnh ổ gà) từ Kaggle vào data/raw/.

Chỉ dùng thư viện chuẩn, không cần tài khoản Kaggle. Chạy lại thì bỏ qua file đã có.

    python download_public.py --list     # chỉ xem sẽ tải gì
    python download_public.py            # tải cả hai bộ
    python download_public.py --only pvs
"""

import argparse
import io
import shutil
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

API = "https://www.kaggle.com/api/v1/datasets/download/"
RAW = Path(__file__).resolve().parent / "raw"

PVS = "jefmenegazzo/pvs-passive-vehicular-sensors-datasets"
POTHOLES = "chitholian/annotated-potholes-dataset"

# Cả bộ PVS hơn 40 GB vì có video. Chỉ cần cảm biến bên trái và nhãn của 9 lượt chạy.
PVS_FILES = [
    f"PVS {run}/{name}"
    for run in range(1, 10)
    for name in ("dataset_gps_mpu_left.csv", "dataset_labels.csv")
]


def fetch(url: str, target: Path) -> None:
    """Tải vào file .part rồi mới đổi tên, để file dở dang không bị coi là đã xong."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    with urllib.request.urlopen(url, timeout=60) as response, part.open("wb") as out:
        shutil.copyfileobj(response, out, 1 << 20)
        expected = response.headers.get("Content-Length")
    if expected and part.stat().st_size != int(expected):
        raise OSError(f"tải thiếu dữ liệu: {target.name}")
    part.replace(target)


def download_pvs() -> None:
    for name in PVS_FILES:
        target = RAW / "pvs" / name
        if target.exists():
            print("đã có ", name)
            continue
        print("đang tải", name, flush=True)
        fetch(f"{API}{PVS}/{urllib.parse.quote(name, safe='')}", target)
        # Kaggle nén file CSV lớn thành zip nhưng vẫn giữ tên cũ.
        if zipfile.is_zipfile(target):
            packed = target.with_name(target.name + ".zip")
            target.replace(packed)
            part = target.with_name(target.name + ".part")
            with zipfile.ZipFile(packed) as archive:
                with archive.open(target.name) as src, part.open("wb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
            part.replace(target)
            packed.unlink()


def download_potholes() -> None:
    folder = RAW / "potholes"
    packed = RAW / "potholes.zip"
    # File zip chỉ bị xóa sau khi giải nén xong, nên còn zip nghĩa là lần trước dở dang.
    if folder.exists() and not packed.exists():
        print("đã có  bộ ảnh ổ gà")
        return
    if not packed.exists():
        print("đang tải bộ ảnh ổ gà", flush=True)
        fetch(API + POTHOLES, packed)
    with zipfile.ZipFile(packed) as archive:
        archive.extractall(folder)
    packed.unlink()


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Tải dữ liệu công khai vào data/raw/")
    parser.add_argument("--only", choices=["pvs", "potholes"], help="chỉ tải một bộ")
    parser.add_argument("--list", action="store_true", help="chỉ liệt kê, không tải")
    args = parser.parse_args()

    if args.list:
        if args.only != "potholes":
            print(f"{PVS} ({len(PVS_FILES)} file)", *PVS_FILES, sep="\n  ")
        if args.only != "pvs":
            print(f"{POTHOLES} (cả bộ)")
        return
    if args.only != "potholes":
        download_pvs()
    if args.only != "pvs":
        download_potholes()


if __name__ == "__main__":
    main()
