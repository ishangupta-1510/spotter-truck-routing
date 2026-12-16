from datetime import UTC, datetime, timedelta

import pytest

from trips.sampling import checkpoint_miles, sample_route, segment_lengths

DEPART = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)


def test_checkpoint_miles_include_both_ends():
    assert checkpoint_miles(60, 25) == [0, 25, 50, 60]
    assert checkpoint_miles(50, 25) == [0, 25, 50]
    assert checkpoint_miles(8, 10) == [0, 8]


def test_segment_lengths_split_at_midpoints_and_sum_to_route_length():
    miles = [0, 25, 50, 60]
    lengths = segment_lengths(miles)
    assert lengths == [12.5, 25, 17.5, 5]
    assert sum(lengths) == 60


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_segment_lengths_sum_for_every_interval(interval):
    miles = checkpoint_miles(1003.7, interval)
    assert sum(segment_lengths(miles)) == pytest.approx(1003.7)


def straight_route(n_segments, seg_miles, seg_seconds):
    # A line heading east along the equator; geometry only matters for positions here.
    points = [(0.0, i * 0.01) for i in range(n_segments + 1)]
    return points, [seg_miles] * n_segments, list(seg_seconds)


def test_eta_follows_segment_speeds_not_average_speed():
    # 2 segments of 30 mi: first at 30 mph (1 h), second at 60 mph (0.5 h).
    points, miles, _ = straight_route(2, 30, [])
    cps = sample_route(points, miles, [3600, 1800], 10, DEPART, apply_hos=False)
    by_mile = {cp.mile: cp for cp in cps}
    assert by_mile[10].driving_s == pytest.approx(1200)  # 10 mi at 30 mph
    assert by_mile[30].driving_s == pytest.approx(3600)
    assert by_mile[40].driving_s == pytest.approx(3600 + 600)  # 10 mi at 60 mph
    assert by_mile[60].eta == DEPART + timedelta(seconds=5400)


def test_positions_interpolate_inside_segments():
    points, miles, _ = straight_route(2, 30, [])
    cps = sample_route(points, miles, [1800, 1800], 10, DEPART, apply_hos=False)
    assert cps[0].point == (0.0, 0.0)
    assert cps[1].point[1] == pytest.approx(0.01 / 3)
    assert cps[-1].point == points[-1]


def test_hos_breaks_shift_later_etas():
    # 20 segments of 50 mi at 50 mph: 20 h of driving.
    points, miles, _ = straight_route(20, 50, [])
    cps = sample_route(points, miles, [3600] * 20, 50, DEPART, apply_hos=True)
    by_mile = {cp.mile: cp for cp in cps}
    assert by_mile[400].eta == DEPART + timedelta(hours=8)
    assert by_mile[450].eta == DEPART + timedelta(hours=9.5)
    assert by_mile[600].eta == DEPART + timedelta(hours=8 + 0.5 + 4 + 10)  # 12 h driving


def test_rejects_mismatched_inputs():
    with pytest.raises(ValueError):
        sample_route([(0, 0), (0, 1)], [1, 2], [1, 2], 10, DEPART)
