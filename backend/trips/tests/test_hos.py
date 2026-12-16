import pytest

from trips import hos

H = 3600


@pytest.mark.parametrize(
    "driving_h, elapsed_h",
    [
        (0, 0),
        (5, 5),
        (8, 8),  # break not taken until more driving is needed
        (8.5, 9),  # 30 min break after 8 h
        (11, 11.5),  # reset not counted on arrival at the 11 h mark
        (11.5, 22),  # 11.5 drive + 0.5 break + 10 reset
        (19, 29.5),  # 21.5 h first cycle + 8 h
        (20, 31),  # ... + 9 h driving + second 30 min break
        (22, 33),
        (23, 44),  # second reset
    ],
)
def test_elapsed(driving_h, elapsed_h):
    assert hos.elapsed_seconds(driving_h * H) == pytest.approx(elapsed_h * H)


def test_without_hos_clock_equals_driving():
    assert hos.elapsed_seconds(30 * H, apply_hos=False) == 30 * H


def test_elapsed_is_monotonic():
    values = [hos.elapsed_seconds(m * 60) for m in range(0, 40 * 60, 7)]
    assert values == sorted(values)


@pytest.mark.parametrize(
    "driving_h, counts", [(0, (0, 0)), (8, (0, 0)), (9, (1, 0)), (11, (1, 0)), (12, (1, 1)),
                          (20, (2, 1)), (22, (2, 1)), (23, (2, 2))],
)
def test_rest_counts(driving_h, counts):
    assert hos.rest_counts(driving_h * H) == counts
