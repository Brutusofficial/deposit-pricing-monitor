"""Quality rules: turn raw text into clean numbers and report everything suspicious.

Principle: a value that cannot be right is left out (error). A value that is only unusual
is kept and flagged (warning). Turkish rates really did jump by many points in a week in
2023, so deleting "outliers" would delete exactly the weeks that matter most.
"""

from dataclasses import dataclass
from datetime import date
from statistics import median

from deposit_monitor.evds import EvdsError, Observation, RawObservation, parse_day
from deposit_monitor.series import Basis, Frequency, Series

# Longest normal distance in days between two observations. Daily series pause for
# weekends and for religious holidays, which can close the market for over a week.
MAX_GAP = {Frequency.DAILY: 11, Frequency.WEEKLY: 7, Frequency.MONTHLY: 31}

# A step is unusual if it is both large in absolute terms and large compared with
# how much the same series normally moves.
MIN_JUMP = 3.0  # percentage points for rates, percent for an index
JUMP_MULTIPLE = 8
HISTORY = 26  # observations used to judge what is normal, half a year of weekly data


@dataclass(frozen=True)
class Issue:
    series_id: str
    day: str
    rule: str
    severity: str
    detail: str


def clean(
    series: Series, rows: list[RawObservation], today: date
) -> tuple[list[Observation], list[Issue]]:
    """`rows` must hold one row per day: the latest version of each raw value."""
    issues: list[Issue] = []

    def report(day: str, rule: str, severity: str, detail: str) -> None:
        issues.append(Issue(series.id, day, rule, severity, detail))

    good: dict[date, float] = {}
    for row in rows:
        try:
            day, value = parse_day(row.day_text), float(row.value_text or "")
        except (EvdsError, ValueError):
            report(row.day_text, "unreadable", "error", f"cannot read {row.value_text!r}")
            continue
        if day > today:
            report(str(day), "future_date", "error", f"dated after {today}")
        elif not series.low <= value <= series.high:  # also catches NaN and wrong units
            limits = f"{series.low:g}-{series.high:g}"
            report(str(day), "out_of_range", "error", f"{value:g} is outside {limits}")
        else:
            good[day] = value

    observations = [Observation(day, good[day]) for day in sorted(good)]
    steps: list[float] = []
    for before, after in zip(observations, observations[1:], strict=False):
        gap = (after.day - before.day).days
        if gap > MAX_GAP[series.frequency]:
            report(str(after.day), "gap", "warning", f"{gap} days since the previous value")

        step = after.value - before.value
        if series.basis is Basis.INDEX:
            step = step / before.value * 100
        # Without enough history, only the fixed limit applies.
        usual = median(steps[-HISTORY:]) if len(steps) >= HISTORY else 0.0
        if abs(step) > max(MIN_JUMP, JUMP_MULTIPLE * usual):
            report(
                str(after.day),
                "jump",
                "warning",
                f"{before.value:.2f} -> {after.value:.2f}, usual step is {usual:.2f}",
            )
        steps.append(abs(step))

    if not observations:
        report(str(today), "no_data", "error", "no usable observations")
    elif (age := (today - observations[-1].day).days) > series.max_age_days:
        report(str(observations[-1].day), "stale", "warning", f"last value is {age} days old")
    return observations, issues
