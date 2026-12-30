"""The data pipeline: EVDS -> raw table -> quality rules -> clean table."""

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from deposit_monitor import store
from deposit_monitor.evds import EvdsClient, EvdsError
from deposit_monitor.quality import Issue
from deposit_monitor.series import CATALOGUE

HISTORY_START = date(2019, 1, 1)
# TCMB may correct past weeks, so every update reads the last few months again.
REVISION_WINDOW = timedelta(days=120)


@dataclass
class Report:
    new: dict[str, int] = field(default_factory=dict)
    revised: dict[str, int] = field(default_factory=dict)
    failed: dict[str, str] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)


def update(
    db: sqlite3.Connection,
    client: EvdsClient,
    today: date,
    full: bool = False,
    policy_csv: Path = store.POLICY_CSV,
) -> Report:
    report = Report()
    fetched_at = datetime.now(UTC).isoformat(timespec="microseconds")
    for series in CATALOGUE:
        newest = None if full else store.newest_day(db, series.id)
        start = max(newest - REVISION_WINDOW, HISTORY_START) if newest else HISTORY_START
        try:
            rows = client.raw_observations(series.code, start, today)
        except EvdsError as error:
            # One failing series must not stop the others. Old data stays in place.
            report.failed[series.id] = str(error)
            continue
        report.new[series.id], report.revised[series.id] = store.add_raw(
            db, series.id, rows, fetched_at
        )
    store.load_policy_rate(db, policy_csv)
    report.issues = store.rebuild_clean(db, today)
    return report
