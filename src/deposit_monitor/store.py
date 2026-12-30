"""Everything that touches the SQLite database."""

import csv
import sqlite3
from datetime import date
from importlib.resources import files
from pathlib import Path

from deposit_monitor.evds import RawObservation
from deposit_monitor.quality import Issue, clean
from deposit_monitor.series import CATALOGUE

DB_PATH = Path("data/monitor.db")
POLICY_CSV = Path("data/policy_rate.csv")

# The newest version of every raw value. fetched_at is ISO text, so MAX() finds the latest.
# SQLite guarantees that value_text comes from the same row as that maximum.
LATEST_RAW = """
    SELECT day_text, value_text, MAX(fetched_at)
    FROM raw_observations WHERE series_id = ? GROUP BY day_text
"""


def connect(path: Path | str = DB_PATH) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(files("deposit_monitor").joinpath("schema.sql").read_text("utf-8"))
    with db:  # commits at the end, or rolls everything back if something fails
        db.executemany(
            """INSERT INTO series VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (id) DO UPDATE SET code = excluded.code, label = excluded.label,
                   frequency = excluded.frequency, basis = excluded.basis""",
            [(s.id, s.code, s.label, s.frequency, s.basis) for s in CATALOGUE],
        )
    return db


def connect_read_only(path: Path | str = DB_PATH) -> sqlite3.Connection:
    """For the API. It cannot change the data, whatever a request contains.

    FastAPI may open and use the connection in different worker threads, one after the
    other, so SQLite's same-thread check is switched off. Connections are never shared.
    """
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, check_same_thread=False)


def latest_raw(db: sqlite3.Connection, series_id: str) -> dict[str, str]:
    return {day: value for day, value, _ in db.execute(LATEST_RAW, (series_id,))}


def add_raw(
    db: sqlite3.Connection, series_id: str, rows: list[RawObservation], fetched_at: str
) -> tuple[int, int]:
    """Append new and revised values. Returns how many of each there were."""
    known = latest_raw(db, series_id)
    received = {r.day_text: r.value_text for r in rows if r.value_text is not None}
    fresh = {day: value for day, value in received.items() if known.get(day) != value}
    revised = sum(day in known for day in fresh)
    with db:
        db.executemany(
            "INSERT INTO raw_observations VALUES (?, ?, ?, ?)",
            [(series_id, day, value, fetched_at) for day, value in fresh.items()],
        )
    return len(fresh) - revised, revised


def rebuild_clean(db: sqlite3.Connection, today: date) -> list[Issue]:
    """Throw away the clean tables and build them again from raw, in one transaction."""
    all_issues: list[Issue] = []
    with db:
        db.execute("DELETE FROM observations")
        db.execute("DELETE FROM quality_issues")
        for series in CATALOGUE:
            rows = [RawObservation(d, v) for d, v in latest_raw(db, series.id).items()]
            observations, issues = clean(series, rows, today)
            db.executemany(
                "INSERT INTO observations VALUES (?, ?, ?)",
                [(series.id, o.day.isoformat(), o.value) for o in observations],
            )
            all_issues += issues
        all_issues += _policy_mismatches(db)
        db.executemany(
            "INSERT INTO quality_issues VALUES (?, ?, ?, ?, ?)",
            [(i.series_id, i.day, i.rule, i.severity, i.detail) for i in all_issues],
        )
    return all_issues


def load_policy_rate(db: sqlite3.Connection, path: Path) -> None:
    with path.open(encoding="utf-8") as file:
        rows = [
            (date.fromisoformat(r["effective_date"]).isoformat(), float(r["rate"]))
            for r in csv.DictReader(file)
        ]
    with db:
        db.execute("DELETE FROM policy_rate")
        db.executemany("INSERT INTO policy_rate VALUES (?, ?)", rows)


def _policy_mismatches(db: sqlite3.Connection) -> list[Issue]:
    """Our hand-kept policy rate file must agree with the monthly BIS series.

    For each month, compare the BIS value with the rate in force on the last day of it.
    """
    rows = db.execute(
        """
        SELECT o.day, o.value, (
            SELECT p.rate FROM policy_rate p
            WHERE p.effective_date <= date(o.day, 'start of month', '+1 month', '-1 day')
            ORDER BY p.effective_date DESC LIMIT 1
        ) AS ours
        FROM observations o WHERE o.series_id = 'policy_rate_bis'
        """
    )
    return [
        Issue("policy_rate_bis", day, "policy_mismatch", "warning", f"BIS {bis:g}, our file {ours}")
        for day, bis, ours in rows
        if ours is None or abs(bis - ours) > 0.001
    ]


def newest_day(db: sqlite3.Connection, series_id: str) -> date | None:
    query = "SELECT MAX(day) FROM observations WHERE series_id = ?"
    (day,) = db.execute(query, (series_id,)).fetchone()
    return date.fromisoformat(day) if day else None
