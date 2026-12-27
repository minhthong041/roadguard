import pytest

from app import logic


def test_distance_and_bearing():
    assert logic.distance_m(10, 106, 10.001, 106) == pytest.approx(111.2, abs=0.1)
    assert logic.bearing_deg(10, 106, 10, 106.001) == pytest.approx(90, abs=0.01)
    assert logic.angle_diff(350, 10) == 20


def test_radius_matches_report():
    assert logic.alert_radius_m(36) == pytest.approx(120)
    assert logic.alert_radius_m(10) == 100


def test_fusion_matches_report():
    c, status = logic.fuse(0.78, 0.80, 1)
    assert round(c, 2) == 0.87 and status == "confirmed"
    assert logic.fuse(0.78, None, 1) == (0.78, "pending")
    assert logic.fuse(0.78, None, 2) == (0.78, "confirmed")


def test_more_vehicles_raise_and_passes_lower():
    one, two = logic.combine_vehicles([0.8], 0), logic.combine_vehicles([0.8, 0.7], 0)
    assert one == 0.8 < two < 1
    assert logic.combine_vehicles([0.8], 3) < 0.8


def test_car_passing_a_pothole_counts_less():
    assert logic.combine_vehicles([0.8], 1, 1) == pytest.approx(0.8 * 0.95)
    assert logic.combine_vehicles([0.8], 3, 1) == pytest.approx(0.8 * 0.9 ** 2 * 0.95)


def test_cluster_10m():
    m = 1 / 111_195
    points = [(10.0, 106.0), (10 + 6 * m, 106.0), (10 + 40 * m, 106.0)]
    assert logic.cluster_with(points, 0) == [0, 1]
