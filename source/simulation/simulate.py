"""Mô phỏng Monte Carlo ba thuật toán của RoadGuard (không dùng dữ liệu đo thật).

1. capture   - tỉ lệ sự kiện có ít nhất một ảnh thấy ổ gà (bộ đệm vòng, lệnh CAP)
2. cluster   - gom báo cáo bằng DBSCAN khi GPS có sai số
3. geofence  - thời gian báo trước theo chu kỳ nhịp tim

Chạy:  pip install numpy scikit-learn
       python simulate.py            (ghi results.json cạnh file này)
"""
import json
from pathlib import Path

import numpy as np
from sklearn.cluster import DBSCAN

SEED = 2026
R_EARTH = 6_371_000.0


# ---------- 1. Bộ đệm vòng ----------
def capture(rng, kmh, n=20_000, fps=5, frames=15, near=2.0, far=4.0, d=3.0):
    """Ổ gà nằm trong khung hình khi còn cách xe near..far mét."""
    v = kmh / 3.6
    detect = rng.uniform(0.3, 0.8, n)             # trễ từ va chạm đến lúc AI báo (s)
    peak_err = rng.normal(0, 0.03, n)             # sai số xác định đỉnh va chạm (s)
    v_gps = np.maximum(v + rng.normal(0, 0.3, n), 0.5)  # sai số tốc độ GPS (m/s)
    phase = rng.uniform(0, 1 / fps, n)
    age = phase[:, None] + np.arange(frames) / fps      # tuổi từng ảnh lúc nhận lệnh
    dist = (age - detect[:, None]) * v                  # khoảng cách tới ổ gà khi chụp
    visible = (dist >= near) & (dist <= far)
    est = detect + peak_err
    center = est + d / v_gps
    chosen = (age <= center[:, None] + 0.2) & (age >= np.maximum(center - 0.2, est)[:, None])
    return {
        "kmh": kmh,
        "cap": float((visible & chosen).any(1).mean()),
        "buffer": float(visible.any(1).mean()),   # giới hạn trên: gửi cả bộ đệm
        "images": float(chosen.sum(1).mean()),
    }


# ---------- 2. Gom cụm ----------
def cluster(rng, cep, spacing, reports=5, holes=40, runs=200, eps=10.0):
    """Ổ gà cách đều `spacing` mét trên một tuyến; cep là sai số GPS 50% (m)."""
    sigma = cep / 1.1774
    lat0, lon0 = 10.8471, 106.7865
    exact, err = 0, []
    for _ in range(runs):
        true = np.c_[np.arange(holes) * spacing, np.zeros(holes)]
        pts = np.repeat(true, reports, 0) + rng.normal(0, sigma, (holes * reports, 2))
        owner = np.repeat(np.arange(holes), reports)
        lat = lat0 + np.degrees(pts[:, 1] / R_EARTH)
        lon = lon0 + np.degrees(pts[:, 0] / (R_EARTH * np.cos(np.radians(lat0))))
        lab = DBSCAN(eps=eps / R_EARTH, min_samples=1, metric="haversine",
                     algorithm="ball_tree").fit_predict(np.radians(np.c_[lat, lon]))
        for h in range(holes):
            mine = lab[owner == h]
            if (mine == mine[0]).all() and (lab == mine[0]).sum() == reports:
                exact += 1
                err.append(np.linalg.norm(pts[owner == h].mean(0) - true[h]))
    return {"cep": cep, "spacing": spacing, "exact": exact / (runs * holes),
            "center_err": float(np.mean(err)) if err else None}


# ---------- 3. Geofence ----------
def haversine(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = (np.sin((p2 - p1) / 2) ** 2
         + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2)
    return 2 * R_EARTH * np.arctan2(np.sqrt(a), np.sqrt(1 - a))


def should_alert(x, y, heading, v):
    """Ổ gà ở gốc tọa độ; x, y (m) là vị trí xe, heading (độ, 90 = hướng Đông)."""
    lat0, lon0 = 10.8471, 106.7865
    lat = lat0 + np.degrees(y / R_EARTH)
    lon = lon0 + np.degrees(x / (R_EARTH * np.cos(np.radians(lat0))))
    near = haversine(lat, lon, lat0, lon0) < np.maximum(100, 12 * v)
    bearing = np.degrees(np.arctan2(-x, -y))
    diff = np.abs((bearing - heading + 180) % 360 - 180)
    return near & (diff <= 45)


def geofence(rng, kmh, beat, n=5_000, cep=2.5):
    v = kmh / 3.6
    sigma = cep / 1.1774
    start = max(100, 12 * v) + 10 * v + 30
    k = int(start / v / beat) + 1                 # chỉ xét tới lúc xe chạm ổ gà
    t = rng.uniform(0, beat, n)[:, None] + np.arange(k) * beat
    x = -start + v * t
    noise = lambda: rng.normal(0, sigma, x.shape)
    hit = should_alert(x + noise(), noise(), 90 + rng.normal(0, 5, x.shape), v) & (x < 0)
    first = hit.argmax(1)
    net = rng.uniform(0.2, 1.0, n)                # trễ mạng và xử lý, hai chiều (s)
    lead = -x[np.arange(n), first] / v - net
    lead[~hit.any(1)] = -1
    # xe đã đi qua và đang rời xa: không được cảnh báo khi cách ổ gà trên 10 m
    away = rng.uniform(10, 100, n)
    false = should_alert(away + rng.normal(0, sigma, n), rng.normal(0, sigma, n),
                         90 + rng.normal(0, 5, n), v)
    return {"kmh": kmh, "beat": beat, "median": float(np.median(lead)),
            "p5": float(np.percentile(lead, 5)), "ge10": float((lead >= 10).mean()),
            "missed": float((lead <= 0).mean()), "false_away": float(false.mean())}


def main():
    rng = np.random.default_rng(SEED)
    out = {
        "seed": SEED,
        "capture": [capture(rng, s) for s in (5, 10, 15, 20, 25, 30, 35, 40, 50, 60)],
        "cluster": [cluster(rng, c, s) for c in (2.5, 5.0) for s in (15, 20, 30, 50)],
        "geofence": [geofence(rng, s, b) for s in (20, 36, 50) for b in (1, 5, 10)],
    }
    out["capture_10fps"] = [capture(rng, s, fps=10, frames=30) for s in (5, 10, 15, 20, 25, 30, 35, 40, 50, 60)]
    # Ô tô: camera sau kính lái, giả định thấy ổ gà khi còn cách bánh trước 5-9 m
    kmh = (10, 15, 20, 30, 40, 50, 60, 70, 80)
    out["capture_car"] = [capture(rng, s, near=5, far=9, d=7) for s in kmh]
    out["capture_car_10fps"] = [capture(rng, s, fps=10, frames=30, near=5, far=9, d=7) for s in kmh]
    out["geofence_car"] = [geofence(rng, s, 1) for s in (60, 80)]
    Path(__file__).with_name("results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    for name in ("capture", "capture_10fps", "cluster", "geofence", "capture_car", "capture_car_10fps", "geofence_car"):
        print(name)
        for row in out[name]:
            print("  ", {k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
