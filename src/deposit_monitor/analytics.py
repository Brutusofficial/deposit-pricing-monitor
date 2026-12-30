"""From clean data to the figures a pricing decision needs."""

import sqlite3
from dataclasses import asdict, dataclass
from datetime import date

from deposit_monitor import rates
from deposit_monitor.rules import (
    BUCKETS,
    RESERVE_YIELD_SHARE,
    RULES_VALID_FROM,
    Bucket,
    bucket_for,
)

OVERNIGHT, ONE_WEEK = 1, 7  # how often each money market rate is renewed


@dataclass(frozen=True)
class BucketView:
    """One maturity bucket in one week. Every rate except `published` is a term rate."""

    series_id: str
    label: str
    days: int
    published: float  # as TCMB prints it: annual compound
    simple: float  # what a branch would quote for this term
    funding: float  # rolling central bank funding (AOFM) for the same term
    policy: float  # rolling weekly repo at the policy rate for the same term
    spread_funding: float  # simple - funding, negative means deposits are cheaper
    spread_tlref: float
    spread_policy: float
    naive_spread: float  # published - AOFM without conversion, kept to show the mistake
    usable_cost: float | None  # after required reserves, None before RULES_VALID_FROM
    spread_usable: float | None
    spread_range: tuple[float, float] | None  # spread_usable at the limits of the bucket
    real_past: float | None  # against inflation of the last twelve months
    real_expected: float | None  # against expected inflation


@dataclass(frozen=True)
class Scenario:
    days: int
    rate: float
    amount: float
    bucket: str
    reserve_ratio: float
    reserve_yield: float
    funding: float
    usable_cost: float
    margin: float  # funding - usable_cost, positive means deposits are cheaper
    margin_lira: float
    break_even: float
    market_rate: float  # average the sector paid in this bucket, converted to this term
    customer_net: float  # annual simple rate after withholding tax
    customer_real: float  # net and compounded, against expected inflation


def _rows(db: sqlite3.Connection, query: str, *args: object) -> list[dict]:
    cursor = db.execute(query, args)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor]


def weeks(db: sqlite3.Connection) -> list[dict]:
    return _rows(db, "SELECT * FROM weekly ORDER BY day")


def latest_week(db: sqlite3.Connection) -> dict:
    found = _rows(db, "SELECT * FROM weekly ORDER BY day DESC LIMIT 1")
    if not found:
        raise LookupError("The database is empty. Run: python -m deposit_monitor update")
    return found[0]


def _real(nominal: float, inflation: float | None) -> float | None:
    return None if inflation is None else rates.real_rate(nominal, inflation)


def _usable_spread(published: float, aofm: float, days: int, reserve_ratio: float) -> float:
    simple = rates.compound_to_simple(published, days)
    cost = rates.usable_funding_cost(simple, reserve_ratio, aofm * RESERVE_YIELD_SHARE)
    return cost - rates.rolled_to_term(aofm, OVERNIGHT, days)


def view_bucket(week: dict, bucket: Bucket, days: int | None = None) -> BucketView:
    days = days or bucket.days
    published, aofm = week[bucket.series_id], week["funding_cost"]
    simple = rates.compound_to_simple(published, days)
    # AOFM is treated as overnight money. That is exact while banks are funded at the overnight
    # lending rate, and a slight overstatement when they are funded by weekly repo.
    funding = rates.rolled_to_term(aofm, OVERNIGHT, days)
    policy = rates.rolled_to_term(week["policy_rate"], ONE_WEEK, days)

    usable_cost = spread_usable = spread_range = None
    if date.fromisoformat(week["day"]) >= RULES_VALID_FROM:
        usable_cost = rates.usable_funding_cost(
            simple, bucket.reserve_ratio, aofm * RESERVE_YIELD_SHARE
        )
        spread_usable = usable_cost - funding
        limits = [
            _usable_spread(published, aofm, d, bucket.reserve_ratio)
            for d in (bucket.min_days, bucket.max_days)
        ]
        spread_range = (min(limits), max(limits))

    return BucketView(
        series_id=bucket.series_id,
        label=bucket.label,
        days=days,
        published=published,
        simple=simple,
        funding=funding,
        policy=policy,
        spread_funding=simple - funding,
        spread_tlref=simple - rates.rolled_to_term(week["tlref"], OVERNIGHT, days),
        spread_policy=simple - policy,
        naive_spread=published - aofm,
        usable_cost=usable_cost,
        spread_usable=spread_usable,
        spread_range=spread_range,
        real_past=_real(published, week["inflation"]),
        real_expected=_real(published, week["expected_inflation"]),
    )


def snapshot(db: sqlite3.Connection) -> dict:
    week = latest_week(db)
    return {
        "week": week,
        "buckets": [asdict(view_bucket(week, b)) for b in BUCKETS],
        # Both are annual compound rates, so here a plain subtraction is correct.
        "loan_margin": week["loan_commercial"] - week["deposit_3m"],
    }


def naive_sign_errors(db: sqlite3.Connection) -> tuple[int, int]:
    """In how many weeks does the unconverted spread point the wrong way?

    Returns (wrong weeks, all weeks) for deposits up to 3 months against AOFM.
    """
    views = [view_bucket(week, BUCKETS[1]) for week in weeks(db)]
    return sum((v.naive_spread > 0) != (v.spread_funding > 0) for v in views), len(views)


def scenario(
    db: sqlite3.Connection,
    days: int,
    rate: float,
    amount: float = 1_000_000,
    funding_rate: float | None = None,
) -> Scenario:
    """What if we pay `rate` (annual simple) for a deposit of `days` days?

    `funding_rate` replaces the current AOFM, to ask what happens if the central bank moves.
    It shows consequences only; it does not recommend a price.
    """
    week, bucket = latest_week(db), bucket_for(days)
    aofm = week["funding_cost"] if funding_rate is None else funding_rate
    reserve_yield = aofm * RESERVE_YIELD_SHARE
    funding = rates.rolled_to_term(aofm, OVERNIGHT, days)
    usable_cost = rates.usable_funding_cost(rate, bucket.reserve_ratio, reserve_yield)
    usable_amount = amount * (1 - bucket.reserve_ratio / 100)
    net = rate * (1 - bucket.withholding_tax / 100)
    return Scenario(
        days=days,
        rate=rate,
        amount=amount,
        bucket=bucket.label,
        reserve_ratio=bucket.reserve_ratio,
        reserve_yield=reserve_yield,
        funding=funding,
        usable_cost=usable_cost,
        margin=funding - usable_cost,
        margin_lira=(funding - usable_cost) / 100 * usable_amount * days / rates.DAYS_IN_YEAR,
        break_even=rates.break_even_deposit_rate(funding, bucket.reserve_ratio, reserve_yield),
        market_rate=rates.compound_to_simple(week[bucket.series_id], days),
        customer_net=net,
        customer_real=rates.real_rate(
            rates.simple_to_compound(net, days), week["expected_inflation"]
        ),
    )
