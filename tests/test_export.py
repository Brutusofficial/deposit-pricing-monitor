"""The static demo must show the same figures as the API."""

import json
import shutil
import subprocess
from datetime import date, timedelta

import pytest

from deposit_monitor import analytics, api, store
from deposit_monitor.export import export, scenario_inputs
from deposit_monitor.rules import BUCKETS

FIELDS = (
    "usable_cost", "margin", "margin_lira", "break_even",
    "market_rate", "customer_net", "customer_real",
)  # fmt: skip


@pytest.fixture
def db():
    connection = store.connect(":memory:")
    fridays = [date(2026, 12, 18) - timedelta(weeks=i) for i in range(6)]
    rows = [(b.series_id, d, 40.0 + i) for i, b in enumerate(BUCKETS) for d in fridays]
    rows += [(s, d, 39.0) for s in ("funding_cost", "tlref", "loan_commercial") for d in fridays]
    rows += [("cpi", date(2025, 11, 1), 100), ("cpi", date(2026, 11, 1), 130)]
    rows += [("cpi_expected_12m", date(2026, 11, 1), 24)]
    with connection:
        connection.executemany(
            "INSERT INTO observations VALUES (?, ?, ?)", [(s, d.isoformat(), v) for s, d, v in rows]
        )
        connection.execute("INSERT INTO policy_rate VALUES ('2026-01-01', 36)")
    yield connection
    connection.close()


def test_export_writes_every_file_the_page_asks_for(db, tmp_path):
    assert export(db, tmp_path / "docs") == "2026-12-18"
    assert 'data-demo="true"' in (tmp_path / "docs" / "index.html").read_text("utf-8")
    names = {p.name for p in (tmp_path / "docs" / "data").iterdir()}
    assert names == {"snapshot.json", "note.json", "scenario_inputs.json"} | {
        f"history_{b.series_id}.json" for b in BUCKETS
    }
    saved = json.loads((tmp_path / "docs" / "data" / "history_deposit_3m.json").read_text("utf-8"))
    assert saved == api.get_history("deposit_3m", db)
    export(db, tmp_path / "docs")  # a second run overwrites the first


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_the_demo_calculator_matches_the_python_calculator(db):
    """The one formula that exists in two languages, compared case by case."""
    cases = [
        (days, rate, 1_000_000, aofm)
        for days in (1, 31, 32, 92, 93, 184, 185, 365)
        for rate in (0, 25, 37.75, 60)
        for aofm in (0, 36, 39, 52.5)
    ]
    source = (api.WEB / "app.js").read_text("utf-8")
    function = source[source.index("function computeScenario") :]
    function = function[: function.index("\n}\n") + 3]
    data = f"const cases = {json.dumps(cases)}, inputs = {json.dumps(scenario_inputs(db))};"
    call = "console.log(JSON.stringify(cases.map((c) => computeScenario(inputs, ...c))));"
    program = "\n".join((function, data, call))
    run = subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True)
    for (days, rate, amount, aofm), shown in zip(cases, json.loads(run.stdout), strict=True):
        expected = analytics.scenario(db, days, rate, amount, aofm)
        for field in FIELDS:
            assert shown[field] == pytest.approx(getattr(expected, field), abs=1e-6), (field, days)
