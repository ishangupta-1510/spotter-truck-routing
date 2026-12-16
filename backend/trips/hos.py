"""Hours-of-service clock: driving time -> elapsed wall-clock time.

A simplified FMCSA property-carrying schedule for a single driver who starts
the trip fully rested:
  * at most 11 hours of driving, then a 10-hour off-duty reset;
  * a 30-minute break once 8 hours of driving have accumulated since the last reset.
So every duty cycle is 8 h drive, 30 min break, 3 h drive, 10 h off (21.5 h of clock time).
The 14-hour window never binds here because a cycle is only 11.5 h on duty.
"""

from __future__ import annotations

import math

HOUR = 3600.0
MAX_DRIVING_S = 11 * HOUR
BREAK_AFTER_S = 8 * HOUR
BREAK_S = 0.5 * HOUR
RESET_S = 10 * HOUR
CYCLE_S = MAX_DRIVING_S + BREAK_S + RESET_S


def elapsed_seconds(driving_s: float, apply_hos: bool = True) -> float:
    """Clock time needed to accumulate `driving_s` of driving.

    Breaks are taken only once more driving is needed, so arriving exactly at
    the 8 h or 11 h mark does not add the break or reset that would follow it.
    """
    if not apply_hos or driving_s <= 0:
        return max(driving_s, 0.0)
    completed_cycles = math.ceil(driving_s / MAX_DRIVING_S) - 1
    in_cycle = driving_s - completed_cycles * MAX_DRIVING_S
    elapsed = completed_cycles * CYCLE_S + in_cycle
    if in_cycle > BREAK_AFTER_S:
        elapsed += BREAK_S
    return elapsed


def rest_counts(driving_s: float) -> tuple[int, int]:
    """(30-minute breaks, 10-hour resets) taken over a trip of `driving_s` driving."""
    if driving_s <= 0:
        return 0, 0
    resets = math.ceil(driving_s / MAX_DRIVING_S) - 1
    last = driving_s - resets * MAX_DRIVING_S
    breaks = resets + (1 if last > BREAK_AFTER_S else 0)
    return breaks, resets
