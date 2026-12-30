"""Things a decision maker should notice this week. Fixed, explainable rules, no model."""

import sqlite3
from dataclasses import dataclass

from deposit_monitor.analytics import view_bucket, weeks
from deposit_monitor.rules import BUCKETS

TREND_WEEKS = 4
TREND_POINTS = 1.0  # a move of one point in four weeks
STREAK_WEEKS = 4
POLICY_GAP_POINTS = 1.0

# Most important first: what changes the comparison itself comes before what moved.
ORDER = ("policy_gap", "sign_change", "inverted_curve", "trend")


@dataclass(frozen=True)
class Signal:
    rule: str
    series_id: str
    text: str


def tr(value: float, digits: int = 2) -> str:
    """Turkish number format: 1234.5 becomes 1.234,50"""
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def _streak(values: list[float]) -> int:
    """Length of the current run of rises (positive) or falls (negative)."""
    run = 0
    for before, after in zip(reversed(values[:-1]), reversed(values[1:]), strict=True):
        step = (after > before) - (after < before)
        if step == 0 or run * step < 0:
            break
        run += step
    return run


def current_signals(db: sqlite3.Connection) -> list[Signal]:
    history = weeks(db)
    if len(history) <= TREND_WEEKS:
        return []
    now, before, last = history[-1], history[-1 - TREND_WEEKS], history[-2]
    found: list[Signal] = []

    for bucket in BUCKETS:
        values = [week[bucket.series_id] for week in history]
        change = values[-1] - values[-1 - TREND_WEEKS]
        run = _streak(values)
        parts = []
        if abs(change) >= TREND_POINTS:
            parts.append(
                f"{TREND_WEEKS} haftada {tr(abs(change))} puan "
                f"{'arttı' if change > 0 else 'azaldı'} "
                f"(%{tr(before[bucket.series_id])} → %{tr(values[-1])})"
            )
        if abs(run) >= STREAK_WEEKS:
            parts.append(f"üst üste {abs(run)} haftadır {'artıyor' if run > 0 else 'azalıyor'}")
        if parts:
            text = f"{bucket.label} vadede faiz {', '.join(parts)}."
            found.append(Signal("trend", bucket.series_id, text))
        today, previous = view_bucket(now, bucket), view_bucket(last, bucket)
        if today.spread_funding * previous.spread_funding < 0:
            found.append(
                Signal(
                    "sign_change",
                    bucket.series_id,
                    f"{bucket.label} vadede mevduat, TCMB fonlamasına göre "
                    f"{'pahalı' if today.spread_funding > 0 else 'ucuz'} tarafa geçti: "
                    f"fark {tr(today.spread_funding)} puan.",
                )
            )

    short, long = view_bucket(now, BUCKETS[1]), view_bucket(now, BUCKETS[3])
    if short.published > long.published:
        found.append(
            Signal(
                "inverted_curve",
                "deposit_12m",
                f"Vade eğrisi ters: {long.label} (%{tr(long.published)}), "
                f"{short.label} vadeden (%{tr(short.published)}) düşük.",
            )
        )

    gap = now["funding_cost"] - now["policy_rate"]
    if abs(gap) >= POLICY_GAP_POINTS:
        found.append(
            Signal(
                "policy_gap",
                "funding_cost",
                f"Fiili fonlama maliyeti (%{tr(now['funding_cost'])}), politika faizinin "
                f"(%{tr(now['policy_rate'])}) {tr(abs(gap))} puan "
                f"{'üzerinde' if gap > 0 else 'altında'}.",
            )
        )
    return sorted(found, key=lambda signal: ORDER.index(signal.rule))
