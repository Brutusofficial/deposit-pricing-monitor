"""Regulation and modelling assumptions, each with its source or its reason.

These are the numbers EVDS does not provide. They change by decree, so they sit in one
file with the date they were checked, instead of being scattered through the code.
"""

from dataclasses import dataclass
from datetime import date

CHECKED_ON = date(2026, 12, 30)

# Interest paid on TL required reserves, as a share of the average funding cost.
# TCMB press release 2026-52, 26 November 2026: raised from 86% to 90%.
RESERVE_YIELD_SHARE = 0.90
# We have not collected the history of these rules, so reserve-adjusted figures are
# calculated only from this date on. Earlier weeks show the unadjusted spread.
RULES_VALID_FROM = date(2026, 11, 26)


@dataclass(frozen=True)
class Bucket:
    series_id: str
    label: str
    # TCMB does not publish the average term inside a bucket. `days` is our assumption;
    # `min_days` and `max_days` are the limits of the bucket and give the uncertainty range.
    days: int
    min_days: int
    max_days: int
    # Communique on Required Reserves (2013/15), TL deposits, consolidated text on tcmb.gov.tr.
    reserve_ratio: float
    # Withholding tax on the depositor's interest: Presidential Decree 10041, 9 July 2025.
    withholding_tax: float


BUCKETS = (
    Bucket("deposit_1m", "1 aya kadar", 30, 1, 31, 17, 17.5),
    Bucket("deposit_3m", "3 aya kadar", 32, 32, 92, 17, 17.5),
    Bucket("deposit_6m", "6 aya kadar", 93, 93, 184, 10, 17.5),
    Bucket("deposit_12m", "1 yıla kadar", 185, 185, 365, 10, 15),
)


def bucket_for(days: int) -> Bucket:
    """The bucket a deposit of this length belongs to."""
    for bucket in BUCKETS:
        if days <= bucket.max_days:
            return bucket
    raise ValueError(f"terms above {BUCKETS[-1].max_days} days are not supported")
