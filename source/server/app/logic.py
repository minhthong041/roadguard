"""Các công thức của RoadGuard. Không truy cập CSDL hay mạng nên kiểm thử được riêng."""
from math import asin, atan2, cos, degrees, radians, sin, sqrt

import numpy as np
from sklearn.cluster import DBSCAN

from . import config

R_EARTH = 6_371_000.0


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Khoảng cách Haversine."""
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 2 * R_EARTH * asin(min(1.0, sqrt(a)))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Hướng từ điểm 1 đến điểm 2; 0 là bắc, 90 là đông."""
    p1, p2, dl = radians(lat1), radians(lat2), radians(lon2 - lon1)
    return degrees(atan2(sin(dl) * cos(p2), cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dl))) % 360


def angle_diff(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def alert_radius_m(speed_kmh: float) -> float:
    """10 giây phản ứng + 2 giây bù trễ, tối thiểu 100 m."""
    return max(100.0, 12 * speed_kmh / 3.6)


def fuse(vibration: float, image: float | None, vehicles: int) -> tuple[float, str]:
    """image là None khi không có ảnh hoặc ảnh không thấy ổ gà."""
    if image is not None:
        return vibration + (1 - vibration) * config.IMAGE_WEIGHT * image, "confirmed"
    if vehicles >= 2:
        return vibration, "confirmed"
    return vibration, "pending"


def combine_vehicles(per_vehicle: list[float], passes: int, car_passes: int = 0) -> float:
    """Tăng theo số xe đã báo, giảm theo số lượt đi qua mà không báo.

    car_passes: số lượt trong passes là ô tô đi qua ổ gà.
    """
    first, *rest = sorted(per_vehicle, reverse=True)
    c = first
    for other in rest:
        c += (1 - c) * config.VEHICLE_WEIGHT * other
    return c * config.PASS_DECAY ** (passes - car_passes) * config.CAR_PASS_DECAY ** car_passes


def cluster_with(points: list[tuple[float, float]], index: int) -> list[int]:
    """Chỉ số các điểm thuộc cùng cụm DBSCAN với points[index]."""
    labels = DBSCAN(eps=config.CLUSTER_M / R_EARTH, min_samples=1, metric="haversine",
                    algorithm="ball_tree").fit_predict(np.radians(np.array(points)))
    return np.flatnonzero(labels == labels[index]).tolist()
