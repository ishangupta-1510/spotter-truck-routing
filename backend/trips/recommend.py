"""Per-route risk summary and the ranking that picks the recommended route.

Ranking, most important first (from the brief):
  1. fewest Severe miles, where any No Travel miles rank a route below every route without them
  2. fewest High miles
  3. lowest average risk (mile-weighted mean of the level index, Low=0 ... No Travel=4)
  4. shortest travel time
Miles are compared to 0.1 mile and the average to 0.01 so float noise cannot decide a tie.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from .risk import RiskLevel


@dataclass
class RouteRisk:
    miles_by_level: dict[RiskLevel, float] = field(
        default_factory=lambda: {level: 0.0 for level in RiskLevel}
    )
    unknown_miles: float = 0.0  # beyond the forecast range
    avg_risk: float | None = None
    max_level: RiskLevel | None = None

    def miles(self, level: RiskLevel) -> float:
        return round(self.miles_by_level[level], 1)


def summarize(segments: Sequence[tuple[float, RiskLevel | None]]) -> RouteRisk:
    """`segments` are (miles, level) pairs, one per checkpoint; level None = no forecast."""
    summary = RouteRisk()
    weighted = 0.0
    known = 0.0
    for miles, level in segments:
        if level is None:
            summary.unknown_miles += miles
            continue
        summary.miles_by_level[level] += miles
        weighted += miles * int(level)
        known += miles
        if summary.max_level is None or level > summary.max_level:
            summary.max_level = level
    summary.avg_risk = weighted / known if known > 0 else None
    return summary


def rank_key(risk: RouteRisk, travel_s: float) -> tuple:
    no_travel = risk.miles(RiskLevel.NO_TRAVEL)
    avg = round(risk.avg_risk, 2) if risk.avg_risk is not None else float("inf")
    return (
        no_travel > 0,
        no_travel,
        risk.miles(RiskLevel.SEVERE),
        risk.miles(RiskLevel.HIGH),
        avg,
        round(travel_s),
    )


def rank(options: Sequence[tuple[RouteRisk, float]]) -> list[int]:
    """Indexes of `options` ((risk, travel seconds) pairs), best first. Stable on full ties."""
    return sorted(range(len(options)), key=lambda i: rank_key(*options[i]))


def format_duration(seconds: float) -> str:
    minutes = round(seconds / 60)
    h, m = divmod(minutes, 60)
    return f"{h} h {m:02d} m" if h else f"{m} min"


def _miles(v: float) -> str:
    return f"{v:,.1f} mi"


# (position in rank_key, what is being compared, value formatter)
_CRITERIA = (
    (1, "No Travel miles", _miles),
    (2, "Severe-risk miles", _miles),
    (3, "High-risk miles", _miles),
    (4, "average risk", lambda v: f"{v:.2f}"),
    (5, "travel time", format_duration),
)


def _decider(best: tuple[RouteRisk, float], other: tuple[RouteRisk, float]):
    """First criterion where `best` and `other` differ: (position, noun, best value, other value)."""
    bk, ok = rank_key(*best), rank_key(*other)
    for position, noun, fmt in _CRITERIA:
        if bk[position] != ok[position]:
            return position, noun, bk[position], ok[position], fmt
    return None


def _versus(decided, other_name: str) -> str:
    position, noun, b, o, fmt = decided
    if position == 1 and b == 0:
        return f"Avoids No Travel conditions ({other_name} has {fmt(o)})."
    if position == 4:
        return f"Lower average risk than {other_name} ({fmt(b)} vs {fmt(o)})."
    if position == 5:
        return f"Same weather risk as {other_name} and faster ({fmt(b)} vs {fmt(o)})."
    return f"Fewer {noun} than {other_name} ({fmt(b)} vs {fmt(o)})."


def explain(ranked: Sequence[tuple[str, RouteRisk, float]]) -> str:
    """Why the first of `ranked` ((name, risk, travel seconds), best first) is recommended."""
    if len(ranked) < 2:
        return "Only route available."
    best_name, best_risk, best_time = ranked[0]
    runner_name, runner_risk, runner_time = ranked[1]
    fastest_name, fastest_risk, fastest_time = min(ranked, key=lambda o: o[2])

    decided = _decider((best_risk, best_time), (runner_risk, runner_time))
    sentences = [
        _versus(decided, runner_name) if decided else f"Ties with {runner_name} on every criterion."
    ]
    if fastest_name != best_name and fastest_time < best_time:
        if fastest_name != runner_name:
            vs_fastest = _decider((best_risk, best_time), (fastest_risk, fastest_time))
            if vs_fastest:
                _, noun, b, o, fmt = vs_fastest
                sentences.append(
                    f"Beats the fastest route, {fastest_name}, on {noun} ({fmt(b)} vs {fmt(o)})."
                )
        sentences.append(
            f"Trade-off: {format_duration(best_time - fastest_time)} longer than {fastest_name}."
        )
    return " ".join(sentences)
