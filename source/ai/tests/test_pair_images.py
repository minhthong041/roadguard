"""Kiểm thử ghép ảnh với lần bấm nút ổ gà, dùng CSV và ảnh giả."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "image"))

from pair_images import main, pair, press_times, shock_time

T0 = 100_000


def ride(labels: dict[int, int], n=1000):
    """CSV 100 Hz; labels: vị trí mẫu -> nhãn."""
    df = pd.DataFrame({"timestamp_ms": [T0 + 10 * i for i in range(n)], "ax": 0.0, "ay": 0.0, "az": 9.81,
                       "gx": 0.0, "gy": 0.0, "gz": 0.0, "speed_kmh": 25.0, "lat": 10.8, "lon": 106.7, "label": 0})
    for i, label in labels.items():
        df.loc[i, "label"] = label
    return df


def photos(folder: Path, *times, prefix="esp32_"):
    folder.mkdir(parents=True, exist_ok=True)
    for t in times:
        (folder / f"{prefix}{t}.jpg").write_bytes(b"jpg")
    return folder


def test_giu_nut_va_nut_doi_tinh_mot_lan():
    labels = {i: 1 for i in range(100, 150)}
    labels |= {170: 1, 500: 1}      # dội sau 0,2 s, rồi một lần bấm khác
    assert press_times(ride(labels)) == [T0 + 1000, T0 + 5000]


def test_chi_lay_nut_o_ga():
    assert press_times(ride({100: 2, 300: 3})) == []


def shock(df, i, az=25.0):
    df.loc[i, "az"] = az
    return df


def test_lay_anh_truoc_cu_xoc_khong_phai_truoc_nut_bam(tmp_path):
    hit, press = T0 + 2000, T0 + 3000
    folder = photos(tmp_path / "anh", hit - 700, hit - 600, hit - 400, hit - 200, hit - 100, press - 400)
    rows = pair(shock(ride({300: 1}), 200), folder)
    assert [(r["image"], r["offset_ms"]) for r in rows] == [
        (f"esp32_{hit - 600}.jpg", 600), (f"esp32_{hit - 400}.jpg", 400), (f"esp32_{hit - 200}.jpg", 200)]
    assert rows[0]["press_ms"] == press and rows[0]["shock_ms"] == hit and rows[0]["lat"] == 10.8


def test_chon_cu_xoc_manh_nhat_trong_2_giay_truoc_khi_bam():
    df = shock(shock(shock(ride({500: 1}), 250, 40.0), 350, 15.0), 420, 0.0)
    assert shock_time(df, T0 + 5000) == T0 + 4200      # 2,5 s trước thì quá xa, lõm sâu hơn nẩy nhẹ


def test_bam_hai_lan_cho_mot_cu_xoc_chi_lay_anh_mot_lan(tmp_path):
    folder = photos(tmp_path / "anh", T0 + 1600)
    assert len(pair(shock(ride({250: 1, 300: 1}), 200), folder)) == 1


def test_ten_anh_chi_co_so_va_bo_qua_tep_la(tmp_path):
    folder = photos(tmp_path / "anh", T0 + 1600, prefix="")
    (folder / "ghi_chu.txt").write_text("x")
    (folder / "IMG_cu.jpg").write_bytes(b"jpg")
    assert [r["image"] for r in pair(shock(ride({300: 1}), 200), folder)] == [f"{T0 + 1600}.jpg"]


def test_main_chep_anh_ghi_bang_va_bao_lan_bam_thieu_anh(tmp_path, capsys):
    run = tmp_path / "tuyen_a" / "luot1.csv"
    run.parent.mkdir()
    shock(shock(ride({300: 1, 700: 1}), 200), 600).to_csv(run, index=False)
    folder = photos(tmp_path / "anh", T0 + 1600)
    out = tmp_path / "ra"
    main([str(run), str(folder), "--out", str(out)])
    assert (out / "images" / f"tuyen_a_luot1_esp32_{T0 + 1600}.jpg").exists()
    table = pd.read_csv(out / "tuyen_a_luot1.csv")
    assert table["image"].tolist() == [f"tuyen_a_luot1_esp32_{T0 + 1600}.jpg"]
    text = capsys.readouterr().out
    assert "1/2" in text and str(T0 + 7000) in text


def test_thu_muc_khong_co_anh_thi_bao_loi(tmp_path):
    run = tmp_path / "luot1.csv"
    ride({300: 1}).to_csv(run, index=False)
    (tmp_path / "anh").mkdir()
    with pytest.raises(SystemExit):
        main([str(run), str(tmp_path / "anh"), "--out", str(tmp_path / "ra")])


def test_gps_1hz_lay_vi_tri_gan_nhat_truoc_cu_xoc(tmp_path):
    folder = photos(tmp_path / "anh", T0 + 1600)
    df = shock(ride({300: 1}), 205)
    df.loc[df.index % 100 != 0, ["speed_kmh", "lat", "lon"]] = float("nan")
    [row] = pair(df, folder)
    assert (row["speed_kmh"], row["lat"], row["lon"]) == (25.0, 10.8, 106.7)
    df.loc[df.index < 300, ["speed_kmh", "lat", "lon"]] = float("nan")      # mất GPS trước cú xóc
    assert pd.isna(pair(df, folder)[0]["lat"])


def test_hai_o_ga_gan_nhau_khong_bi_gop(tmp_path):
    df = shock(shock(ride({280: 1, 390: 1}), 200, 40.0), 340)
    folder = photos(tmp_path / "anh", T0 + 1600, T0 + 3000)
    assert [(r["press_ms"], r["shock_ms"]) for r in pair(df, folder)] == [
        (T0 + 2800, T0 + 2000), (T0 + 3900, T0 + 3400)]


def test_bo_lan_bam_co_cho_ho_du_lieu_truoc_do_va_bao_ra(tmp_path, capsys):
    run = tmp_path / "luot1.csv"
    df = shock(shock(ride({300: 1, 700: 1}), 200), 600)
    df.drop(range(190, 211)).to_csv(run, index=False)      # cú xóc đầu rơi vào chỗ hở
    folder = photos(tmp_path / "anh", T0 + 1600, T0 + 5600)
    main([str(run), str(folder), "--out", str(tmp_path / "ra")])
    assert pd.read_csv(tmp_path / "ra" / f"{tmp_path.name}_luot1.csv")["press_ms"].tolist() == [T0 + 7000]
    assert f"{T0 + 3000} ms: dữ liệu bị hở" in capsys.readouterr().out


def test_bao_lan_bam_lap(tmp_path, capsys):
    run = tmp_path / "luot1.csv"
    shock(ride({250: 1, 300: 1}), 200).to_csv(run, index=False)
    main([str(run), str(photos(tmp_path / "anh", T0 + 1600)), "--out", str(tmp_path / "ra")])
    assert f"{T0 + 3000} ms: coi là bấm lặp" in capsys.readouterr().out


def test_chay_lai_xoa_anh_cu_cua_luot_do(tmp_path):
    run = tmp_path / "luot1.csv"
    shock(ride({300: 1}), 200).to_csv(run, index=False)
    folder = photos(tmp_path / "anh", T0 + 1600)
    out = tmp_path / "ra"
    main([str(run), str(folder), "--out", str(out)])
    (folder / f"esp32_{T0 + 1600}.jpg").rename(folder / f"esp32_{T0 + 1700}.jpg")
    main([str(run), str(folder), "--out", str(out)])
    assert [p.name for p in (out / "images").iterdir()] == [f"{tmp_path.name}_luot1_esp32_{T0 + 1700}.jpg"]
