"""The arithmetic is checked against figures worked out by someone else or by hand."""

import pytest

from deposit_monitor import rates
from deposit_monitor.rules import bucket_for


@pytest.mark.parametrize(
    ("simple", "days", "compound"),
    [(7.25, 3, 7.52), (8.00, 33, 8.30), (8.50, 60, 8.81), (9.00, 150, 9.24)],
)
def test_matches_the_worked_examples_in_tcmb_metadata(simple, days, compound):
    assert rates.simple_to_compound(simple, days) == pytest.approx(compound, abs=0.006)


@pytest.mark.parametrize("days", [1, 32, 92, 365])
def test_the_two_conversions_undo_each_other(days):
    assert rates.compound_to_simple(rates.simple_to_compound(38, days), days) == pytest.approx(38)


def test_a_one_year_term_needs_no_conversion():
    assert rates.compound_to_simple(40, 365) == pytest.approx(40)


def test_rolling_overnight_money_costs_more_than_its_quoted_rate():
    assert rates.rolled_to_term(39, reset_days=1, days=1) == pytest.approx(39)
    assert rates.rolled_to_term(39, reset_days=1, days=32) == pytest.approx(39.65, abs=0.01)


def test_reserves_by_hand():
    # Collect 100 at 40%, lock 20 at 30%. Pay 40, get 6 back: 34 on 80 usable lira = 42.5%.
    assert rates.usable_funding_cost(40, 20, 30) == pytest.approx(42.5)


def test_reserves_that_earn_the_deposit_rate_cost_nothing():
    assert rates.usable_funding_cost(40, 17, 40) == pytest.approx(40)


def test_at_break_even_the_cost_equals_the_alternative():
    rate = rates.break_even_deposit_rate(39.65, 17, 35.1)
    assert rates.usable_funding_cost(rate, 17, 35.1) == pytest.approx(39.65)


def test_real_rate():
    assert rates.real_rate(32, 20) == pytest.approx(10)
    assert rates.real_rate(20, 20) == pytest.approx(0)


@pytest.mark.parametrize(
    ("days", "series"),
    [
        (31, "deposit_1m"),
        (32, "deposit_3m"),
        (92, "deposit_3m"),
        (93, "deposit_6m"),
        (365, "deposit_12m"),
    ],
)
def test_terms_fall_into_the_right_bucket(days, series):
    assert bucket_for(days).series_id == series


def test_terms_above_a_year_are_refused():
    with pytest.raises(ValueError):
        bucket_for(366)
