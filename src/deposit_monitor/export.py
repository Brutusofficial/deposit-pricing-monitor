"""Builds the public demo: the same page, with the API answers saved as files.

GitHub Pages can only serve files, so there is no Python behind the demo. The page notices the
mark we put on it and reads data/*.json instead of calling the API.
"""

import json
import shutil
import sqlite3
from dataclasses import asdict, is_dataclass
from datetime import date
from pathlib import Path

from deposit_monitor import api
from deposit_monitor.analytics import latest_week
from deposit_monitor.rules import BUCKETS, RESERVE_YIELD_SHARE


def _json_ready(value: object) -> object:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(type(value))


def scenario_inputs(db: sqlite3.Connection) -> dict:
    """Every number the browser needs for the calculator, so that none is typed twice."""
    week = latest_week(db)
    return {
        "reserve_yield_share": RESERVE_YIELD_SHARE,
        "expected_inflation": week["expected_inflation"],
        "buckets": [
            {
                "max_days": b.max_days,
                "reserve_ratio": b.reserve_ratio,
                "withholding_tax": b.withholding_tax,
                "published": week[b.series_id],
            }
            for b in BUCKETS
        ],
    }


def export(db: sqlite3.Connection, target: Path) -> str:
    shutil.copytree(api.WEB, target, dirs_exist_ok=True)
    page = (target / "index.html").read_text("utf-8")
    marked = page.replace('<html lang="tr">', '<html lang="tr" data-demo="true">')
    if marked == page:
        raise RuntimeError("index.html has changed: could not mark the page as a demo")
    (target / "index.html").write_text(marked, "utf-8")
    (target / ".nojekyll").touch()  # tells GitHub to serve the files as they are

    answers = {
        "snapshot": api.get_snapshot(db),
        "note": api.get_note(db),
        "scenario_inputs": scenario_inputs(db),
        **{f"history_{b.series_id}": api.get_history(b.series_id, db) for b in BUCKETS},
    }
    (target / "data").mkdir(exist_ok=True)
    for name, answer in answers.items():
        text = json.dumps(answer, ensure_ascii=False, default=_json_ready)
        (target / "data" / f"{name}.json").write_text(text + "\n", "utf-8")
    return answers["snapshot"]["week"]["day"]
