"""Every rule is tested with a small made-up series that breaks exactly one thing."""

from datetime import date, timedelta

import pytest

from deposit_monitor.evds import RawObservation
from deposit_monitor.quality import clean
from deposit_monitor.series import BY_ID

DEPOSIT = BY_ID["deposit_3m"]
CPI = BY_ID["cpi"]
FIRST = date(2026, 1, 2)


def weekly(*values: float | str) -> list[RawObservation]:
    return [
        RawObservation(f"{FIRST + timedelta(weeks=i):%d-%m-%Y}", str(v))
        for i, v in enumerate(values)
    ]


def run(rows, series=DEPOSIT, today=None):
    observations, issues = clean(series, rows, today or FIRST + timedelta(weeks=len(rows)))
    return [o.value for o in observations], [(i.rule, i.severity) for i in issues]


def test_normal_data_passes_without_issues():
    assert run(weekly(40, 40.5, 41)) == ([40, 40.5, 41], [])


@pytest.mark.parametrize(
    ("bad", "rule"),
    [("abc", "unreadable"), ("0.41", "out_of_range"), ("410", "out_of_range")],
)
def test_impossible_values_are_left_out(bad, rule):
    values, issues = run(weekly(40, bad, 41))
    assert values == [40, 41]
    assert (rule, "error") in issues


def test_nan_does_not_slip_through():
    values, issues = run(weekly(40, "nan"))
    assert values == [40]
    assert ("out_of_range", "error") in issues


def test_future_dates_are_left_out():
    values, issues = run(weekly(40, 41), today=FIRST + timedelta(days=1))
    assert values == [40]
    assert issues == [("future_date", "error")]


def test_a_large_real_move_is_flagged_but_kept():
    values, issues = run(weekly(15, 15, 26))
    assert values == [15, 15, 26]
    assert issues == [("jump", "warning")]


def test_a_series_that_always_moves_a_lot_is_not_flagged_for_it():
    noisy = [40 + 4 * (i % 2) for i in range(60)]
    _, issues = run(weekly(*noisy))
    # Flagged only until there is enough history to know that 4 points is normal here.
    assert len(issues) == 26


def test_a_missing_week_is_flagged_and_never_filled_in():
    rows = weekly(40, 40, 40)
    del rows[1]
    values, issues = run(rows, today=FIRST + timedelta(weeks=3))
    assert values == [40, 40]
    assert issues == [("gap", "warning")]


def test_a_series_that_stopped_updating_is_flagged():
    _, issues = run(weekly(40), today=FIRST + timedelta(days=60))
    assert issues == [("stale", "warning")]


def test_an_empty_series_is_an_error():
    assert run([], today=FIRST) == ([], [("no_data", "error")])


def test_index_steps_are_measured_in_percent_not_points():
    rows = [RawObservation("2026-01", "100"), RawObservation("2026-02", "102.9")]
    assert run(rows, CPI, date(2026, 3, 1))[1] == []
    rows[1] = RawObservation("2026-02", "104")
    assert run(rows, CPI, date(2026, 3, 1))[1] == [("jump", "warning")]
