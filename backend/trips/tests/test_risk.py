import pytest

from trips.risk import RiskLevel as L
from trips.risk import assess

LIGHT = 10_000  # below every load threshold


def level(wind=0.0, rain=0.0, snow=0.0, load=LIGHT):
    return assess(wind, rain, snow, load).level


@pytest.mark.parametrize(
    "wind, expected",
    [
        (0, L.LOW), (24.9, L.LOW),
        (25, L.MODERATE), (34.9, L.MODERATE),
        (35, L.HIGH), (44.9, L.HIGH),
        (45, L.SEVERE), (54.9, L.SEVERE),
        (55, L.NO_TRAVEL), (80, L.NO_TRAVEL),
    ],
)
def test_wind_bands(wind, expected):
    assert level(wind=wind) == expected


@pytest.mark.parametrize(
    "rain, expected",
    [
        (0, L.LOW), (0.099, L.LOW),
        (0.10, L.MODERATE), (0.249, L.MODERATE),
        (0.25, L.HIGH), (0.499, L.HIGH),
        (0.50, L.SEVERE), (1.00, L.SEVERE),
        (1.001, L.NO_TRAVEL), (2.5, L.NO_TRAVEL),
    ],
)
def test_rain_bands(rain, expected):
    assert level(rain=rain) == expected


@pytest.mark.parametrize(
    "snow, expected",
    [
        (0, L.LOW), (0.49, L.LOW),
        (0.5, L.MODERATE), (0.99, L.MODERATE),
        (1.0, L.HIGH), (1.99, L.HIGH),
        (2.0, L.SEVERE), (3.0, L.SEVERE),
        (3.01, L.NO_TRAVEL),
    ],
)
def test_snow_bands(snow, expected):
    assert level(snow=snow) == expected


@pytest.mark.parametrize(
    "wind, load, expected",
    [
        # >= 55 mph: No Travel whatever the load
        (55, 0, L.NO_TRAVEL),
        (60, 80_000, L.NO_TRAVEL),
        # 45-54 mph: No Travel only above 30,000 lb
        (45, 30_000, L.SEVERE),
        (45, 30_001, L.NO_TRAVEL),
        (54.9, 30_001, L.NO_TRAVEL),
        (50, 20_000, L.SEVERE),
        # 35-44 mph: Severe only above 40,000 lb
        (35, 40_000, L.HIGH),
        (35, 40_001, L.SEVERE),
        (44.9, 45_000, L.SEVERE),
        # the 35-44 rule does not reach into 45+ and the 45-54 rule not into 35-44
        (44.9, 79_000, L.SEVERE),
        # below 35 mph the load does not matter
        (34.9, 80_000, L.MODERATE),
        (20, 80_000, L.LOW),
    ],
)
def test_load_rules(wind, load, expected):
    assert level(wind=wind, load=load) == expected


def test_checkpoint_takes_the_worst_factor():
    assert level(wind=30, rain=0.3, snow=0.6) == L.HIGH
    assert level(wind=10, rain=0.0, snow=2.5) == L.SEVERE
    # a load rule can make wind the worst factor
    assert level(wind=47, rain=0.3, load=35_000) == L.NO_TRAVEL


def test_reasons_name_every_factor_at_the_final_level():
    result = assess(36, 0.3, 0.0, LIGHT)
    assert result.level == L.HIGH
    assert result.reasons == ["wind 36 mph", "rain 0.30 in/hr"]


def test_reason_mentions_load_rule():
    result = assess(40, 0.0, 0.0, 42_000)
    assert result.level == L.SEVERE
    assert len(result.reasons) == 1 and "40,000 lb" in result.reasons[0]


def test_low_has_no_reasons():
    assert assess(5, 0, 0, LIGHT).reasons == []
