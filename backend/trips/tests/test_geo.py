import pytest

from trips.geo import haversine_mi, offset_point, overlap_fraction, simplify

from .fakes import bent, line


def test_haversine_known_distance():
    # Chicago to Denver is about 920 miles in a straight line.
    assert haversine_mi((41.8781, -87.6298), (39.7392, -104.9903)) == pytest.approx(920, rel=0.01)


def test_offset_point_goes_left_and_right_of_travel():
    left = offset_point((40.0, -100.0), (40.0, -90.0), 0.2)  # heading east: left is north
    right = offset_point((40.0, -100.0), (40.0, -90.0), -0.2)
    assert left[0] > 40.0 > right[0]
    assert left[1] == pytest.approx(-95.0) and right[1] == pytest.approx(-95.0)


def test_simplify_keeps_corners_and_drops_collinear_points():
    pts = bent((40, -100), (40, -90), (42, -95), n=20)
    out = simplify(pts, 0.001)
    assert out == [(40, -100), (42, -95), (40, -90)]


def test_overlap_of_identical_and_separate_lines():
    a = line((40, -100), (40, -95))
    assert overlap_fraction(a, a) == 1.0
    far = line((41, -100), (41, -95))
    assert overlap_fraction(a, far) == 0.0


def test_overlap_is_partial_for_shared_start():
    a = line((40, -100), (40, -90))
    b = line((40, -100), (40, -95))[:-1] + bent((40, -95), (40, -90), (41.5, -92.5))
    frac = overlap_fraction(a, b)
    assert 0.05 < frac < 0.6
