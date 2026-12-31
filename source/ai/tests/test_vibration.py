"""Kiểm thử xử lý dữ liệu rung bằng tín hiệu giả lập, không cần tải dữ liệu."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vibration"))

from clean import GO_GIAM_TOC, O_GA, CHANNELS, COLUMNS, IMU, clean, read_device, read_pvs
from make_windows import cut
from split_by_run import split


def ride(n=1000, **changes):
    data = dict.fromkeys(COLUMNS, 0.0) | {"az": 9.81, "speed_kmh": 25.0, "lat": 10.8, "lon": 106.7}
    df = pd.DataFrame({name: np.full(n, value) for name, value in data.items()})
    df["timestamp_ms"] = np.arange(n) * 10
    df["label"] = 0
    return df.assign(**changes)


def labels_of(df):
    return [int(v) for seg in clean(df) for v in cut(seg)[1]]


def test_window_shape_stride_and_gravity_removed():
    (segment,) = clean(ride())
    X, y, start = cut(segment)
    assert X.shape == (18, 150, 7)
    assert (np.diff(start) == 500).all()
    assert np.abs(X[:, :, :6]).max() < 1e-3
    assert (X[:, :, CHANNELS.index("speed_kmh")] == 25).all()
    assert (y == 0).all()


def test_highpass_keeps_shock_and_uses_only_past():
    df = ride()
    df.loc[500:504, "az"] += 20
    (segment,) = clean(df)
    assert segment["az"].max() > 15
    assert np.abs(segment["az"][:500]).max() < 1e-3


def test_slow_and_lost_gps_split_segments():
    df = ride()
    df.loc[300:399, "speed_kmh"] = 3
    df.loc[600:999, ["lat", "lon", "speed_kmh"]] = np.nan
    # GPS mất từ mẫu 600 nhưng giá trị cuối (mẫu 599) còn dùng được 2 giây.
    assert [len(s) for s in clean(df)] == [300, 400]


def test_gps_filled_once_per_second_is_not_lost():
    df = ride()
    df.loc[df.index % 100 != 0, ["lat", "lon", "speed_kmh"]] = np.nan
    assert [len(s) for s in clean(df)] == [1000]


def test_time_gap_and_restart_split_segments():
    df = ride()
    df.loc[400:, "timestamp_ms"] += 1000
    df.loc[700:, "timestamp_ms"] -= 7000
    assert [len(s) for s in clean(df)] == [400, 300, 300]


def test_uneven_sampling_becomes_100hz():
    df = ride()
    df["timestamp_ms"] += np.random.default_rng(0).integers(-3, 4, len(df))
    df = df.drop(index=[200, 201, 500])
    (segment,) = clean(df)
    assert (segment["timestamp_ms"].diff().dropna() == 10).all()
    assert not segment.isna().any().any()


@pytest.mark.parametrize("sample", range(400, 420))
def test_single_sample_press_survives_resampling(sample):
    df = ride()
    df["timestamp_ms"] = np.arange(1000) * 9  # nhanh hơn 100 Hz nên phải bỏ bớt mẫu
    df.loc[sample, "label"] = 1
    assert labels_of(df).count(1) == 3


def test_partial_event_is_dropped_not_called_normal():
    df = ride(250)
    df.loc[130:229, "label"] = 1  # cửa sổ 0 chứa 20/100, 1 chứa 70, 2 chứa 100
    assert labels_of(df) == [1, 1]


def test_pothole_wins_over_bad_road_and_unknown_is_dropped():
    df = ride(150, label=3)
    df.loc[70:80, "label"] = 1
    assert labels_of(df) == [1]
    df = ride(150)
    df.loc[0, "label"] = -1
    assert labels_of(df) == []


def shaken(*shocks):
    df = ride()
    for at in shocks:
        df.loc[at : at + 4, "az"] += 20
    return df


@pytest.mark.parametrize("hold", [1, 60])
@pytest.mark.parametrize("delay", [30, 80, 150])
@pytest.mark.parametrize("kind", [O_GA, GO_GIAM_TOC])
def test_press_label_moves_to_shock(kind, delay, hold):
    df = shaken(400)
    df.loc[400 + delay : 400 + delay + hold - 1, "label"] = kind
    (segment,) = clean(df, pressed=True)
    X, y, _ = cut(segment)
    assert (y == kind).any()
    # Mọi cửa sổ mang nhãn đều chứa cú xóc, và cửa sổ bình thường thì không.
    peaks = np.abs(X[:, :, 2]).max(axis=1)
    assert (peaks[y == kind] > 15).all()
    assert (peaks[y == 0] < 15).all()


def test_two_close_presses_keep_their_own_shock():
    df = shaken(400, 520)
    df.loc[[450, 570], "label"] = O_GA
    (segment,) = clean(df, pressed=True)
    marked = segment["label"] == O_GA
    assert marked[400] and marked[520]
    assert not marked[450:490].any()


def test_bouncing_button_is_one_press():
    df = shaken(400)
    df.loc[[450, 452, 460], "label"] = O_GA
    (segment,) = clean(df, pressed=True)
    assert (segment["label"] == O_GA).sum() == 51


def test_bad_road_press_only_drops_reaction_time():
    df = ride()
    df.loc[500:799, "label"] = 3
    (segment,) = clean(df, pressed=True)
    assert segment["label"].value_counts().to_dict() == {0: 500, 3: 300, -1: 200}


def test_read_device(tmp_path):
    path = tmp_path / "a.csv"
    header = ", ".join(COLUMNS)
    path.write_text(
        f"{header}\n1734800000123, 0.02, -0.11, 9.85, 0.5, -1.2, 0.3, 24.5, 10.8471, 106.7865, 2\n"
        "1734800000133, 0.02, -0.11, 9.85, 0.5, -1.2, 0.3, 0, 0, 0, 0\n"
    )
    df = read_device(path)
    assert df["label"].tolist() == [2, 0]
    assert df["lat"].isna().tolist() == [False, True]
    path.write_text("timestamp_ms, ax\n1, 2\n")
    with pytest.raises(ValueError, match="thiếu cột"):
        read_device(path)


def test_read_pvs_units_and_labels(tmp_path):
    raw = {"timestamp": [1.0, 1.01, 1.02, 9.0], "timestamp_gps": 1.0, "latitude": 1.0, "longitude": 2.0, "speed": 10.0}
    raw |= {f"{k}_{a}_dashboard": 1.5 for k in ("acc", "gyro") for a in "xyz"}
    pd.DataFrame(raw).to_csv(tmp_path / "dataset_gps_mpu_left.csv")
    pd.DataFrame({
        "speed_bump_asphalt": [1, 0, 0, 0], "speed_bump_cobblestone": 0,
        "good_road_left": [1, 1, 0, 0], "bad_road_left": [0, 0, 1, 0],
    }).to_csv(tmp_path / "dataset_labels.csv")
    df = read_pvs(tmp_path)
    assert df["label"].tolist() == [2, 0, 3, -1]
    assert df["timestamp_ms"].tolist() == [1000, 1010, 1020, 9000]
    assert df["speed_kmh"].iloc[0] == 36 and np.isnan(df["speed_kmh"].iloc[3])
    assert (df[IMU] == 1.5).all().all()


@pytest.mark.parametrize("runs", [3, 9, 30])
def test_split_keeps_groups_whole_and_covers_classes(runs):
    groups = np.repeat([f"luot_{i:02}" for i in range(runs)], 40)
    y = np.tile(np.arange(4), runs * 10)
    plan = split(groups, y)
    members = [name for part in plan.values() for name in part]
    assert sorted(members) == sorted(set(groups))
    assert all(plan.values())
    assert len(plan["train"]) >= len(plan["test"])


def test_split_needs_three_groups():
    with pytest.raises(ValueError):
        split(np.array(["a", "b"]), np.array([0, 1]))
