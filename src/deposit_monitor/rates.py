"""Rate arithmetic. Pure functions with no database, so each one can be checked by hand.

All rates are annual percentages: 45 means 45%.

The common yardstick is the TERM RATE: the annual simple rate for one deposit term. That is
how a branch quotes a price ("32 days, 38%"), and both kinds of source data can be turned
into it. Only rates on the same yardstick may be subtracted from each other.
"""

DAYS_IN_YEAR = 365


def simple_to_compound(rate: float, days: int) -> float:
    """What a simple rate earns in a year if the deposit is renewed every `days` days.

    This is the formula in TCMB's metadata: ((1 + a/365*b)^(365/b) - 1) * 100
    """
    growth = 1 + rate / 100 * days / DAYS_IN_YEAR
    return (growth ** (DAYS_IN_YEAR / days) - 1) * 100


def compound_to_simple(rate: float, days: int) -> float:
    """The inverse: which quoted simple rate leads to this annual compound rate?"""
    growth = (1 + rate / 100) ** (days / DAYS_IN_YEAR)
    return (growth - 1) * DAYS_IN_YEAR / days * 100


def rolled_to_term(rate: float, reset_days: int, days: int) -> float:
    """Borrowing short and renewing: the term rate of rolling a simple rate for `days` days.

    Overnight money at 39% costs more than 39% over 32 days, because each night's interest
    is refinanced too. Assumes the rate stays constant and compounds every calendar day,
    which slightly overstates the cost: weekends are in fact one period of three days.
    """
    growth = (1 + rate / 100 * reset_days / DAYS_IN_YEAR) ** (days / reset_days)
    return (growth - 1) * DAYS_IN_YEAR / days * 100


def usable_funding_cost(rate: float, reserve_ratio: float, reserve_yield: float) -> float:
    """Cost of each lira the bank can actually use, after required reserves.

    Of 100 lira collected, `reserve_ratio` percent is locked at the central bank and earns
    `reserve_yield`. The interest on all 100 is carried by the part that is left.
    """
    locked = reserve_ratio / 100
    return (rate - locked * reserve_yield) / (1 - locked)


def break_even_deposit_rate(
    alternative: float, reserve_ratio: float, reserve_yield: float
) -> float:
    """The deposit rate at which the bank is indifferent between deposits and `alternative`."""
    locked = reserve_ratio / 100
    return (1 - locked) * alternative + locked * reserve_yield


def real_rate(nominal: float, inflation: float) -> float:
    """Fisher equation. Both inputs must be annual compound rates."""
    return ((1 + nominal / 100) / (1 + inflation / 100) - 1) * 100
