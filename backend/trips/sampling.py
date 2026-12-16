"""Place checkpoints every N miles along a route and work out the truck's ETA at each.

ETAs follow the route's own per-segment travel times (slow in towns, fast on
interstates) rather than assuming a constant speed, then go through the HOS clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Sequence

from . import hos
from .geo import LatLon, cumulative, interpolate_along

ALLOWED_INTERVALS_MI = (10, 25, 50)


@dataclass(frozen=True)
class Checkpoint:
    index: int
    mile: float
    point: LatLon
    driving_s: float
    eta: datetime
    # Length of route this checkpoint stands for when miles are counted per risk level:
    # from halfway to the previous checkpoint to halfway to the next one.
    segment_mi: float


def checkpoint_miles(total_mi: float, interval_mi: float) -> list[float]:
    """0, interval, 2*interval, ... plus the destination itself."""
    if interval_mi <= 0:
        raise ValueError("interval must be positive")
    miles = []
    m = 0.0
    while m < total_mi - 1e-9:
        miles.append(m)
        m += interval_mi
    miles.append(total_mi)
    return miles


def segment_lengths(miles: Sequence[float]) -> list[float]:
    """Midpoint split; the lengths add up to the full route length."""
    if len(miles) == 1:
        return [0.0]
    bounds = [miles[0]]
    bounds += [(a + b) / 2 for a, b in zip(miles, miles[1:])]
    bounds.append(miles[-1])
    return [b - a for a, b in zip(bounds, bounds[1:])]


def sample_route(
    points: Sequence[LatLon],
    segment_miles: Sequence[float],
    segment_seconds: Sequence[float],
    interval_mi: float,
    departure: datetime,
    apply_hos: bool = True,
) -> list[Checkpoint]:
    """`segment_miles[i]` / `segment_seconds[i]` describe the leg from points[i] to points[i+1]."""
    if len(points) < 2 or len(segment_miles) != len(points) - 1:
        raise ValueError("need at least two points and one length per segment")
    if len(segment_seconds) != len(segment_miles):
        raise ValueError("need one duration per segment")
    cum_mi = cumulative(segment_miles)
    cum_s = cumulative(segment_seconds)
    miles = checkpoint_miles(cum_mi[-1], interval_mi)
    lengths = segment_lengths(miles)

    checkpoints = []
    for idx, (mile, seg_len) in enumerate(zip(miles, lengths)):
        point, i, frac = interpolate_along(points, cum_mi, mile)
        driving_s = cum_s[i] + (cum_s[i + 1] - cum_s[i]) * frac
        eta = departure + timedelta(seconds=hos.elapsed_seconds(driving_s, apply_hos))
        checkpoints.append(Checkpoint(idx, mile, point, driving_s, eta, seg_len))
    return checkpoints
