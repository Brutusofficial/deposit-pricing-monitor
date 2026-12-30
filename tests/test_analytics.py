"""Analytics on a small made-up database where every answer can be worked out."""

from datetime import date, timedelta

import pytest

from deposit_monitor import analytics, rates, store
from deposit_monitor.rules import BUCKETS
from deposit_monitor.signals import _streak, current_signals, tr

LAST = date(2026, 12, 18)


def fill(db, series_id, values: dict[date, float]):
    with db:
        db.executemany(
            "INSERT INTO observations VALUES (?, ?, ?)",
            [(series_id, day.isoformat(), value) for day, value in values.items()],
        )


@pytest.fixture
def db():
    connection = store.connect(":memory:")
    fridays = [LAST - timedelta(weeks=i) for i in range(5, -1, -1)]
    for series_id in ("deposit_1m", "deposit_3m", "deposit_6m", "loan_commercial"):
        fill(connection, series_id, dict.fromkeys(fridays, 45.0))
    fill(connection, "deposit_12m", dict.fromkeys(fridays, 46.0))
    days = [LAST - timedelta(days=i) for i in range(60)]
    fill(connection, "funding_cost", dict.fromkeys(days, 39.0))
    fill(connection, "tlref", dict.fromkeys(days, 39.0))
    fill(
        connection,
        "cpi",
        {
            date(2025, 11, 1): 100,
            date(2026, 11, 1): 130,
            date(2025, 10, 1): 100,
            date(2026, 10, 1): 140,
        },
    )
    fill(connection, "cpi_expected_12m", {date(2026, 11, 1): 25})
    with connection:
        connection.execute("INSERT INTO policy_rate VALUES ('2026-10-23', 39)")
    yield connection
    connection.close()


def set_value(db, series_id, day, value):
    with db:
        db.execute(
            "UPDATE observations SET value = ? WHERE series_id = ? AND day = ?",
            (value, series_id, day.isoformat()),
        )


def test_daily_rates_are_averaged_over_the_seven_days_of_the_week(db):
    set_value(db, "funding_cost", LAST, 46)
    set_value(db, "funding_cost", LAST - timedelta(days=7), 99)  # belongs to the week before
    assert analytics.latest_week(db)["funding_cost"] == pytest.approx(40)


def test_inflation_is_not_used_before_it_is_published(db):
    by_day = {week["day"]: week["inflation"] for week in analytics.weeks(db)}
    assert by_day["2026-12-04"] == pytest.approx(40)  # November is not out yet
    assert by_day["2026-12-11"] == pytest.approx(30)


def test_the_unconverted_spread_has_the_wrong_sign(db):
    """The central claim of the project. 45% compound looks dearer than 39%, but is cheaper."""
    view = analytics.view_bucket(analytics.latest_week(db), BUCKETS[1])
    assert view.naive_spread == pytest.approx(6)
    assert view.spread_funding < 0
    # Cross-check on the other yardstick: compare both as annual compound rates.
    assert view.published < rates.simple_to_compound(39, 1)
    assert analytics.naive_sign_errors(db) == (6, 6)


def test_reserve_adjustment_is_not_applied_before_the_rules_we_checked(db):
    views = {w["day"]: analytics.view_bucket(w, BUCKETS[1]) for w in analytics.weeks(db)}
    assert views["2026-11-20"].usable_cost is None
    assert views["2026-11-27"].usable_cost is not None


def test_scenario_at_break_even_has_no_margin(db):
    first = analytics.scenario(db, days=32, rate=38)
    assert first.margin > 0
    at_break_even = analytics.scenario(db, days=32, rate=first.break_even)
    assert at_break_even.margin == pytest.approx(0)
    assert at_break_even.margin_lira == pytest.approx(0, abs=1e-6)


def test_scenario_margin_in_lira_by_hand(db):
    result = analytics.scenario(db, days=32, rate=38, amount=1_000_000)
    paid = 1_000_000 * 0.38 * 32 / 365
    earned_on_reserves = 170_000 * 0.351 * 32 / 365
    saved = 830_000 * result.funding / 100 * 32 / 365
    assert result.margin_lira == pytest.approx(saved + earned_on_reserves - paid)


def test_scenario_reacts_to_a_different_funding_rate(db):
    now = analytics.scenario(db, days=32, rate=38)
    after_cut = analytics.scenario(db, days=32, rate=38, funding_rate=36)
    assert after_cut.margin < now.margin


def test_scenario_withholding_tax_for_the_customer(db):
    assert analytics.scenario(db, days=32, rate=40).customer_net == pytest.approx(33)


def test_empty_database_gives_a_clear_message():
    empty = store.connect(":memory:")
    with pytest.raises(LookupError, match="update"):
        analytics.latest_week(empty)
    empty.close()


def rules(db):
    return {(s.rule, s.series_id) for s in current_signals(db)}


def test_a_quiet_market_gives_no_signals(db):
    assert rules(db) == set()


def test_each_signal_fires_on_its_own_condition(db):
    for i in range(5):
        set_value(db, "deposit_3m", LAST - timedelta(weeks=i), 50 - 3 * i)
    set_value(db, "deposit_12m", LAST, 30)
    with db:
        db.execute("UPDATE policy_rate SET rate = 36")
    assert {
        ("trend", "deposit_3m"),
        ("sign_change", "deposit_3m"),
        ("inverted_curve", "deposit_12m"),
        ("policy_gap", "funding_cost"),
    } <= rules(db)


def test_trend_and_streak_for_one_maturity_are_one_sentence(db):
    for i in range(5):
        set_value(db, "deposit_3m", LAST - timedelta(weeks=i), 50 - i)
    (signal,) = [s for s in current_signals(db) if s.series_id == "deposit_3m"]
    assert signal.text == (
        "3 aya kadar vadede faiz 4 haftada 4,00 puan arttı (%46,00 → %50,00), "
        "üst üste 5 haftadır artıyor."
    )


def test_streak_counts_only_the_current_run():
    assert _streak([5, 1, 2, 3]) == 2
    assert _streak([3, 2, 1]) == -2
    assert _streak([1, 2, 2]) == 0


def test_turkish_numbers():
    assert tr(1234.5) == "1.234,50"
    assert tr(-0.7) == "-0,70"
