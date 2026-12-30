"""The HTTP API and the dashboard page. Interactive documentation is at /docs."""

import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from deposit_monitor import analytics, store
from deposit_monitor.note import current_note
from deposit_monitor.rules import BUCKETS, CHECKED_ON
from deposit_monitor.series import BY_ID
from deposit_monitor.signals import current_signals

WEB = Path(__file__).parent / "web"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Create the database and bring its views up to date once, before the first request.
    store.connect().close()
    yield


app = FastAPI(
    title="deposit-pricing-monitor",
    description="Decision support for Turkish lira deposit pricing. Source: TCMB EVDS.",
    lifespan=lifespan,
)


def database() -> Iterator[sqlite3.Connection]:
    with closing(store.connect_read_only()) as db:
        yield db


Database = Annotated[sqlite3.Connection, Depends(database)]


@app.exception_handler(LookupError)
def no_data(_: Request, error: LookupError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=503)


# The functions below take a plain connection, so export.py can call them without a server.


@app.get("/api/snapshot")
def get_snapshot(db: Database) -> dict:
    """Everything the first screen needs: rates, maturity buckets and signals."""
    wrong, total = analytics.naive_sign_errors(db)
    return {
        **analytics.snapshot(db),
        "signals": current_signals(db),
        "naive_sign_errors": {"wrong": wrong, "total": total},
        "rules_checked_on": CHECKED_ON,
    }


@app.get("/api/note")
def get_note(db: Database) -> dict:
    """The weekly note, only if every number in it still matches the data."""
    return current_note(db)


@app.get("/api/history/{series_id}")
def get_history(series_id: str, db: Database) -> list[dict]:
    """Weekly history of one maturity bucket. Every rate is a term rate, so they compare."""
    bucket = next((b for b in BUCKETS if b.series_id == series_id), None)
    if bucket is None:
        raise HTTPException(404, f"Unknown bucket. Use one of: {[b.series_id for b in BUCKETS]}")
    result = []
    for week in analytics.weeks(db):
        view = analytics.view_bucket(week, bucket)
        result.append(
            {
                "day": week["day"],
                "deposit": view.simple,
                "funding": view.funding,
                "policy": view.policy,
                "spread": view.spread_funding,
                "published": view.published,
            }
        )
    return result


@app.get("/api/scenario")
def get_scenario(
    db: Database,
    days: Annotated[int, Query(ge=1, le=365, description="Term in days")],
    rate: Annotated[float, Query(ge=0, le=150, description="Annual simple rate offered, %")],
    amount: Annotated[float, Query(gt=0, le=1e12, description="Deposit in lira")] = 1_000_000,
    funding_rate: Annotated[float | None, Query(ge=0, le=150, description="Replaces AOFM")] = None,
) -> analytics.Scenario:
    """What happens to the margin at this price? Shows consequences, recommends nothing."""
    return analytics.scenario(db, days, rate, amount, funding_rate)


@app.get("/api/series/{series_id}")
def get_series(
    series_id: str, db: Database, start: date = date(2019, 1, 1), end: date | None = None
) -> dict:
    """One series exactly as TCMB publishes it, with a note on what kind of number it is."""
    series = BY_ID.get(series_id)
    if series is None:
        raise HTTPException(404, f"Unknown series. Use one of: {list(BY_ID)}")
    rows = db.execute(
        "SELECT day, value FROM observations WHERE series_id = ? AND day BETWEEN ? AND ?"
        " ORDER BY day",
        (series_id, start.isoformat(), (end or date.today()).isoformat()),
    )
    return {
        "id": series.id,
        "code": series.code,
        "label": series.label,
        "basis": series.basis,
        "observations": [{"day": day, "value": value} for day, value in rows],
    }


@app.get("/api/quality")
def get_quality(db: Database) -> list[dict]:
    """Values that were left out (error) or flagged for a person to check (warning)."""
    rows = db.execute(
        "SELECT series_id, day, rule, severity, detail FROM quality_issues ORDER BY day DESC"
    )
    names = ("series_id", "day", "rule", "severity", "detail")
    return [dict(zip(names, row, strict=True)) for row in rows]


# Mounted last, so /api and /docs are matched first.
app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
