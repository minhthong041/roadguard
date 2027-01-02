"""Kiểm thử đổi nhãn và chia tập ảnh bằng dữ liệu giả lập."""

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "image"))

import prepare_public  # noqa: E402
from prepare_public import (  # noqa: E402
    Sample, limit_empty, load_manholes, load_potholes, load_rdd, read_corners, read_voc, scene_groups,
    split_groups, train_only, write, yolo_text,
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
    times = [
        datetime(2025, 2, 19, 10, 0, 0),
        datetime(2025, 2, 19, 10, 0, 30),  # gần giờ, ảnh khác: cùng cảnh
        datetime(2025, 2, 19, 11, 0, 0),  # xa giờ, ảnh giống: cùng cảnh
        datetime(2025, 2, 19, 12, 0, 0),  # xa giờ, ảnh khác: cảnh mới
    ]
    third = np.arange(256) % 2 == 0
    assert scene_groups(times, [same, other, other, third]).tolist() == [0, 0, 0, 1]
    with pytest.raises(ValueError, match="giờ chụp"):
        scene_groups(times[::-1], [same, other, other, same])


def test_scenes_with_similar_pictures_are_merged():
    a, b, c = np.zeros(256, bool), np.ones(256, bool), np.arange(256) % 2 == 0
    again = a.copy()
    again[:30] = True  # cắt lại đúng đoạn video đầu, lệch 30 bit
    times = [datetime(2025, 2, 19, hour) for hour in (10, 11, 12, 13)]
    groups = scene_groups(times, [a, b, c, again])
    assert groups[0] == groups[3]
    assert len(set(groups.tolist())) == 3


def test_untimed_images_and_their_session_are_train_only():
    assert train_only("vlcsnap-00042.jpg")
    assert train_only("vlcsnap_2025-03-16-15h13m58s251.jpg")
    assert not train_only("vlcsnap-2025-02-19-16h57m23s034.jpg")
    assert not train_only("20250219_165709.jpg")


def make_image(path, size, shade=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (shade, shade, shade)).save(path)


def test_manholes_mixed_name_styles_stay_together(tmp_path):
    folder = tmp_path / "potholes_cracks_manholes/data/data"
    names = ["vlcsnap-00001", "vlcsnap_2025-03-16-15h13m58s251"]
    # hai kiểu tên, chụp cách nhau 10 giây
    pairs = [(f"20250219_{h:02}0000", f"vlcsnap-2025-02-19-{h:02}h00m10s000") for h in range(24)]
    rng = np.random.default_rng(0)
    for name in names + [name for pair in pairs for name in pair]:
        (folder / "images").mkdir(parents=True, exist_ok=True)
        (folder / "labels").mkdir(parents=True, exist_ok=True)
        pixels = rng.integers(0, 256, (16, 17, 3), dtype=np.uint8)
        Image.fromarray(pixels).resize((170, 160), Image.Resampling.NEAREST).save(folder / f"images/{name}.jpg")
        (folder / f"labels/{name}.txt").write_text("0 .1 .1 .5 .1 .5 .5 .1 .5\n")
    split = {s.image.stem: s.split for s in load_manholes(tmp_path)}
    assert [split[name] for name in names] == ["train", "train"]
    assert all(split[a] == split[b] for a, b in pairs)
    assert set(split.values()) == {"train", "val", "test"}


def test_potholes_square_series_goes_to_train(tmp_path):
    folder = tmp_path / "potholes"
    names = [f"img-{i}.xml" for i in range(40)]
    for i, name in enumerate(names):
        size = (720, 720) if i % 2 else (400, 300)
        make_image(folder / "annotated-images" / name.replace(".xml", ".jpg"), size)
        voc(folder / "annotated-images", [("pothole", 10, 10, 90, 90)], size).rename(folder / "annotated-images" / name)
    (folder / "splits.json").write_text(json.dumps({"train": names[:30], "test": names[30:]}))
    samples = load_potholes(tmp_path)
    assert len(samples) == 40
    assert {s.split for s in samples if int(s.image.stem[4:]) % 2} == {"train"}
    assert {s.image.stem for s in samples if s.split == "test"} == {f"img-{i}" for i in range(30, 40, 2)}
    assert sum(s.split == "val" for s in samples) == 3


def test_rdd_drops_whole_image_with_a_small_box(tmp_path):
    folder = tmp_path / "rdd2022_china_motorbike/data/China_MotorBike/train"
    xmls = folder / "annotations/xmls"
    xmls.mkdir(parents=True)
    big, small = ("D40", 0, 0, 100, 24), ("D40", 200, 200, 300, 223)
    for name, boxes in {"big": [big], "mixed": [big, small], "none": []}.items():
        make_image(folder / f"images/{name}.jpg", (512, 512))
        voc(xmls, boxes, (512, 512)).rename(xmls / f"{name}.xml")
    assert [s.image.stem for s in load_rdd(tmp_path, 24)] == ["big", "none"]
    assert [s.image.stem for s in load_rdd(tmp_path, 0)] == ["big", "mixed", "none"]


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


def test_rename_retries_when_folder_is_briefly_locked(tmp_path, monkeypatch):
    calls = []

    def replace(self, target):
        calls.append(target)
        if len(calls) < 3:
            raise PermissionError
    monkeypatch.setattr(Path, "replace", replace)
    monkeypatch.setattr(prepare_public.time, "sleep", lambda _: None)
    prepare_public.rename(tmp_path / "a", tmp_path / "b")
    assert len(calls) == 3
    with pytest.raises(PermissionError):
        calls.clear()
        prepare_public.rename(tmp_path / "a", tmp_path / "b", tries=2)
