"""Weather risk rules for one checkpoint. Pure functions; thresholds are plain data.

Band edges follow the brief. Values are continuous, so each band's lower edge is
inclusive and the next band starts where it ends:
  wind  25 <= w < 35 is Moderate, 35 <= w < 45 High, 45 <= w < 55 Severe, w >= 55 No Travel
  rain  0.10 <= r < 0.25 Moderate, 0.25 <= r < 0.50 High, 0.50 <= r <= 1.00 Severe, r > 1.00 No Travel
  snow  0.5 <= s < 1.0 Moderate, 1.0 <= s < 2.0 High, 2.0 <= s <= 3.0 Severe, s > 3.0 No Travel
The brief writes the No Travel edge as ">= 55" for wind but "> 1.00" / "> 3.0" for rain and
snow, so exactly 1.00 in/hr rain and 3.0 in/hr snow stay Severe.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return LEVEL_LABELS[self]


LEVEL_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


@dataclass(frozen=True)
class Band:
    """`value` at or above `threshold` (strictly above when `inclusive` is False) is `level`."""

    threshold: float
    level: RiskLevel
    inclusive: bool = True

    def matches(self, value: float) -> bool:
        return value >= self.threshold if self.inclusive else value > self.threshold


# Ordered from the worst band down; the first match wins, no match means Low.
WIND_BANDS_MPH = (
    Band(55, RiskLevel.NO_TRAVEL),
    Band(45, RiskLevel.SEVERE),
    Band(35, RiskLevel.HIGH),
    Band(25, RiskLevel.MODERATE),
)
RAIN_BANDS_IN_HR = (
    Band(1.00, RiskLevel.NO_TRAVEL, inclusive=False),
    Band(0.50, RiskLevel.SEVERE),
    Band(0.25, RiskLevel.HIGH),
    Band(0.10, RiskLevel.MODERATE),
)
SNOW_BANDS_IN_HR = (
    Band(3.0, RiskLevel.NO_TRAVEL, inclusive=False),
    Band(2.0, RiskLevel.SEVERE),
    Band(1.0, RiskLevel.HIGH),
    Band(0.5, RiskLevel.MODERATE),
)


@dataclass(frozen=True)
class LoadRule:
    """Wind in [min_wind, max_wind) with a load above `load_over_lb` raises the level to `level`."""

    min_wind_mph: float
    max_wind_mph: float
    load_over_lb: float
    level: RiskLevel

    def applies(self, wind_mph: float, load_lb: float) -> bool:
        return (
            self.min_wind_mph <= wind_mph < self.max_wind_mph and load_lb > self.load_over_lb
        )

    def describe(self) -> str:
        return (
            f"load over {self.load_over_lb:,.0f} lb "
            f"({self.min_wind_mph:g}-{self.max_wind_mph - 1:g} mph load rule)"
        )


# ">= 55 mph is No Travel for any load" is already the top wind band.
LOAD_RULES = (
    LoadRule(45, 55, 30_000, RiskLevel.NO_TRAVEL),
    LoadRule(35, 45, 40_000, RiskLevel.SEVERE),
)


def band_level(value: float, bands: tuple[Band, ...]) -> RiskLevel:
    for band in bands:
        if band.matches(value):
            return band.level
    return RiskLevel.LOW


@dataclass(frozen=True)
class Assessment:
    level: RiskLevel
    wind_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel
    reasons: list[str] = field(default_factory=list)


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Assessment:
    """Worst of wind / rain / snow after the load rules.

    `wind_mph` is the wind value the rules are applied to; the caller decides
    which one (this project passes max(sustained, gust), see weather.effective_wind).
    `reasons` names every factor that reaches the final level.
    """
    wind_level = band_level(wind_mph, WIND_BANDS_MPH)
    wind_reason = f"wind {wind_mph:.0f} mph"
    for rule in LOAD_RULES:
        if rule.applies(wind_mph, load_lb) and rule.level > wind_level:
            wind_level = rule.level
            wind_reason = f"wind {wind_mph:.0f} mph with {rule.describe()}"
    rain_level = band_level(rain_in_hr, RAIN_BANDS_IN_HR)
    snow_level = band_level(snow_in_hr, SNOW_BANDS_IN_HR)
    level = max(wind_level, rain_level, snow_level)

    reasons: list[str] = []
    if level > RiskLevel.LOW:
        if wind_level == level:
            reasons.append(wind_reason)
        if rain_level == level:
            reasons.append(f"rain {rain_in_hr:.2f} in/hr")
        if snow_level == level:
            reasons.append(f"snow {snow_in_hr:.2f} in/hr")
    return Assessment(level, wind_level, rain_level, snow_level, reasons)


def level_only(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> int:
    """Fast path for the heatmap grid: just the numeric level."""
    return int(assess(wind_mph, rain_in_hr, snow_in_hr, load_lb).level)
