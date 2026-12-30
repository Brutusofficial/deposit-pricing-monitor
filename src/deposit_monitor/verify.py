"""Checks every catalogue entry against EVDS before we build anything on top of it.

A wrong code does not crash: it quietly returns some other series. So for each
code we ask four questions: does it exist, is it the series we think it is,
is it still being updated, and is the latest value in a sensible range?
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from deposit_monitor.evds import EvdsClient, EvdsError, Observation, SeriesInfo
from deposit_monitor.series import Series


@dataclass
class Check:
    series: Series
    info: SeriesInfo | None = None
    latest: Observation | None = None
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def fold(text: str) -> str:
    """Lower-case for comparison. Python turns 'İ' into two characters and 'I' into 'i',
    so the Turkish letters are mapped by hand first."""
    return text.translate(str.maketrans("İIı", "iii")).lower()


def check_series(client: EvdsClient, series: Series, today: date) -> Check:
    check = Check(series)
    try:
        check.info = client.describe(series.code)
        if check.info is None:
            check.problems.append("code not found in the EVDS catalogue")
            return check

        missing = [w for w in series.name_must_contain if fold(w) not in fold(check.info.name)]
        if missing:
            check.problems.append(f"official name does not contain: {', '.join(missing)}")

        start = today - timedelta(days=series.max_age_days + 100)
        observations = client.observations(series.code, start, today)
    except EvdsError as error:
        check.problems.append(str(error))
        return check

    if not observations:
        check.problems.append("no recent observations")
        return check

    check.latest = observations[-1]
    age = (today - check.latest.day).days
    if age > series.max_age_days:
        check.problems.append(f"last value is {age} days old, limit is {series.max_age_days}")
    if not series.low <= check.latest.value <= series.high:
        check.problems.append(
            f"value {check.latest.value} is outside {series.low:g}-{series.high:g}"
        )
    return check
