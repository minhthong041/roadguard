"""Tải dữ liệu công khai (rung và ảnh ổ gà) từ Kaggle, Figshare, Zenodo vào data/raw/.

Chỉ dùng thư viện chuẩn, không cần tài khoản. Chạy lại thì bỏ qua bộ đã có.

    python download_public.py --list     # chỉ xem sẽ tải gì
    python download_public.py            # tải tất cả
    python download_public.py --only pvs
"""

import argparse
import hashlib
import io
import os
import shutil
import stat
import subprocess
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

# Phần "Isolated Data" của RoadSens-4M, bản 3 trên Figshare.
ROADSENS = "https://ndownloader.figshare.com/files/58678315"
ROADSENS_MD5 = "4d0d3a60f08e431019e8130ab43f1fdb"

# RDD2022 là một file zip 13 GB, bên trong mỗi nước một file zip không nén thêm.
# Chỉ tải đúng đoạn byte của China_MotorBike.zip (192 MB).
RDD = "https://ndownloader.figshare.com/files/38030910"
RDD_START, RDD_SIZE = 160_193_651, 192_030_116
RDD_MD5 = "d1ceef15f617c9de109293f161e8eff8"

MANHOLES = "https://zenodo.org/api/records/17834373/files/archive.zip/content"
MANHOLES_MD5 = "ef8b402e9f7ee7d2e64919f21ad6ab6a"


def fetch(url: str, target: Path, md5: str = "", start: int = 0, size: int = 0) -> None:
    """Tải vào file .part rồi mới đổi tên, để file dở dang không bị coi là đã xong.

    Có `size` thì chỉ tải `size` byte tính từ `start`.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    request = urllib.request.Request(url)
    if size:
        request.add_header("Range", f"bytes={start}-{start + size - 1}")
    with urllib.request.urlopen(request, timeout=60) as response:
        if size and response.status != 206:
            raise OSError(f"máy chủ không cho tải một phần file: {target.name}")
        with part.open("wb") as out:
            shutil.copyfileobj(response, out, 1 << 20)
        expected = response.headers.get("Content-Length")
    if expected and part.stat().st_size != int(expected):
        raise OSError(f"tải thiếu dữ liệu: {target.name}")
    if md5:
        with part.open("rb") as file:
            if hashlib.file_digest(file, "md5").hexdigest() != md5:
                raise OSError(f"sai mã MD5, file hỏng hoặc đã đổi: {target.name}")
    part.replace(target)


def remove_tree(folder: Path) -> None:
    """Xóa thư mục, kể cả mục chỉ đọc (RAR của RoadSens-4M có một thư mục như vậy)."""

    def retry(function, path, _error):
        os.chmod(path, stat.S_IRWXU)
        function(path)

    shutil.rmtree(folder, onexc=retry)


def extract_rar(packed: Path, folder: Path) -> None:
    """Giải nén RAR bằng tar có sẵn trong Windows, tar không đọc được thì thử 7-Zip."""
    # Gọi đúng tar của Windows, vì tar trong Git Bash không đọc được RAR.
    tar = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "tar.exe"
    bsdtar = str(tar) if tar.exists() else shutil.which("bsdtar")
    # Bộ cài 7-Zip trên Windows không tự thêm vào PATH.
    installed = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "7-Zip" / "7z.exe"
    seven_zip = shutil.which("7z") or (str(installed) if installed.exists() else None)

    commands = []
    if bsdtar:
        commands.append([bsdtar, "-xf", str(packed), "-C", str(folder)])
    if seven_zip:
        commands.append([seven_zip, "x", "-y", f"-o{folder}", str(packed)])
    for command in commands:
        # Xóa phần giải nén dở của lệnh trước.
        if folder.exists():
            remove_tree(folder)
        folder.mkdir(parents=True)
        try:
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
            return
        except subprocess.CalledProcessError as error:
            print(f"{command[0]} không giải nén được {packed.name} (mã lỗi {error.returncode})")
    if seven_zip:
        raise SystemExit(f"Không giải nén được {packed.name}, xem lỗi ở trên")
    raise SystemExit(f"Cần cài 7-Zip để giải nén {packed.name}, cài xong thì chạy lại")


def download_archive(name: str, url: str, **options) -> None:
    """Tải một file zip và giải nén vào raw/<name>/data/, kể cả RAR nằm bên trong."""
    folder = RAW / name
    if (folder / "data").exists():
        print("đã có ", name)
        return
    packed = folder / "download.zip"
    if not packed.exists():
        print("đang tải", name, flush=True)
        fetch(url, packed, **options)
    print("đang giải nén", name, flush=True)
    # Giải nén vào thư mục tạm, xong mới đổi tên thành data/.
    unzipped, result = folder / "unzip.part", folder / "data.part"
    for old in (unzipped, result):
        if old.exists():
            remove_tree(old)
    with zipfile.ZipFile(packed) as archive:
        archive.extractall(unzipped)
    rars = sorted(unzipped.rglob("*.rar"))
    if rars:
        for rar in rars:
            extract_rar(rar, result / rar.stem)
        remove_tree(unzipped)
    else:
        unzipped.replace(result)
    result.replace(folder / "data")
    packed.unlink()


def download_roadsens() -> None:
    download_archive("roadsens4m", ROADSENS, md5=ROADSENS_MD5)


def download_rdd() -> None:
    download_archive(
        "rdd2022_china_motorbike", RDD, md5=RDD_MD5, start=RDD_START, size=RDD_SIZE
    )


def download_manholes() -> None:
    download_archive("potholes_cracks_manholes", MANHOLES, md5=MANHOLES_MD5)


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


DATASETS = {
    "pvs": (download_pvs, f"{PVS} ({len(PVS_FILES)} file, 636 MB)"),
    "potholes": (download_potholes, f"{POTHOLES} (48 MB)"),
    "roadsens4m": (download_roadsens, "RoadSens-4M, phần Isolated Data (141 MB)"),
    "rdd2022_china_motorbike": (download_rdd, "RDD2022, phần China_MotorBike (192 MB)"),
    "potholes_cracks_manholes": (download_manholes, "Potholes, Cracks and Manholes (193 MB)"),
}


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Tải dữ liệu công khai vào data/raw/")
    parser.add_argument("--only", choices=list(DATASETS), help="chỉ tải một bộ")
    parser.add_argument("--list", action="store_true", help="chỉ liệt kê, không tải")
    args = parser.parse_args()

    for name in [args.only] if args.only else DATASETS:
        download, description = DATASETS[name]
        if args.list:
            print(f"{name}: {description}")
        else:
            download()


if __name__ == "__main__":
    main()
