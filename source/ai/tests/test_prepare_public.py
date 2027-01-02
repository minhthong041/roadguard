"""Kiểm thử đổi nhãn và chia tập ảnh bằng dữ liệu giả lập."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "image"))

from prepare_public import (  # noqa: E402
    Sample, limit_empty, read_corners, read_voc, scene_groups, split_groups, write, yolo_text,
)


def voc(tmp_path, boxes, size=(400, 300)):
    items = "".join(
        f"<object><name>{name}</name><bndbox><xmin>{a}</xmin><ymin>{b}</ymin>"
        f"<xmax>{c}</xmax><ymax>{d}</ymax></bndbox></object>"
        for name, a, b, c, d in boxes
    )
    path = tmp_path / "a.xml"
    path.write_text(
        f"<annotation><size><width>{size[0]}</width><height>{size[1]}</height></size>{items}</annotation>"
    )
    return path


def test_voc_keeps_only_wanted_label_and_drops_zero_width_box(tmp_path):
    path = voc(tmp_path, [("D40", 100, 75, 200, 150), ("D00", 0, 0, 50, 50), ("D40", 273, 164, 273, 165)])
    assert read_voc(path, "D40", (400, 300)) == [(0.25, 0.25, 0.5, 0.5)]


def test_voc_rejects_wrong_image_size(tmp_path):
    with pytest.raises(ValueError, match="cỡ"):
        read_voc(voc(tmp_path, []), "D40", (300, 400))


def test_corners_become_clipped_box():
    text = "0 -0.1 0.2 0.3 0.1 0.4 0.5 0.0 0.6\n2 0 0 1 0 1 1 0 1\n"
    assert read_corners(text, 0, (640, 360)) == [(0.0, 0.1, 0.4, 0.6)]


def test_yolo_text_is_center_and_size():
    assert yolo_text([(0.25, 0.25, 0.5, 0.5)]) == "0 0.375000 0.375000 0.250000 0.250000\n"
    assert yolo_text([]) == ""


def test_scene_splits_only_when_time_and_picture_both_change():
    same, other = np.zeros(256, bool), np.ones(256, bool)
    names = [
        "20250219_100000.jpg",
        "20250219_100030.jpg",  # gần giờ, ảnh khác: cùng cảnh
        "20250219_110000.jpg",  # xa giờ, ảnh giống: cùng cảnh
        "20250219_120000.jpg",  # xa giờ, ảnh khác: cảnh mới
        "vlcsnap-00001.jpg",  # chuyển sang ảnh không ghi giờ
        "vlcsnap-00002.jpg",
        "vlcsnap-2025-02-18-17h03m54s730.jpg",
    ]
    hashes = [same, other, other, same, same, other, other]
    assert scene_groups(names, hashes).tolist() == [0, 0, 0, 1, 2, 2, 3]


def test_split_keeps_groups_whole_and_near_ratio():
    groups = np.repeat(np.arange(60), 10)
    positive = np.arange(600) % 3 == 0
    splits = split_groups(groups, positive)
    assert all(len(set(splits[groups == g])) == 1 for g in range(60))
    assert np.mean(splits == "test") == pytest.approx(0.15, abs=0.04)
    assert np.mean(splits[positive] == "val") == pytest.approx(0.15, abs=0.04)


def test_limit_empty_only_touches_train_and_keeps_manholes_first():
    box = [(0.1, 0.1, 0.2, 0.2)]
    samples = [Sample("a", Path(f"p{i}.jpg"), box) for i in range(2)]
    samples += [Sample("a", Path(f"n{i}.jpg"), []) for i in range(5)]
    samples += [Sample("a", Path(f"m{i}.jpg"), [], manhole=True) for i in range(2)]
    samples += [Sample("a", Path(f"t{i}.jpg"), [], split="test") for i in range(3)]
    kept = [s.image.stem for s in limit_empty(samples, 1.0)]
    assert kept == ["p0", "p1", "m0", "m1", "t0", "t1", "t2"]


def test_write_replaces_previous_result(tmp_path):
    image = tmp_path / "x.jpg"
    image.write_bytes(b"jpg")
    out = tmp_path / "out"
    write([Sample("a", image, []), Sample("b", image, [])], out)
    write([Sample("a", image, [(0.25, 0.25, 0.5, 0.5)], split="val")], out)
    assert [p.name for p in out.rglob("*.jpg")] == ["a_x.jpg"]
    assert (out / "labels/val/a_x.txt").read_text().startswith("0 0.375")
