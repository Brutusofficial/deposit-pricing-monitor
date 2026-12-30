"""The API is tested through HTTP, against a small made-up database file."""

import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from deposit_monitor import store
from deposit_monitor.api import app
from deposit_monitor.rules import BUCKETS

FRIDAYS = [date(2026, 12, 18) - timedelta(weeks=i) for i in range(8)]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # the app opens data/monitor.db relative to this folder
    (tmp_path / "data").mkdir()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def filled(client):
    db = store.connect()
    rows = [
        (s, day, 45.0)
        for s in (*(b.series_id for b in BUCKETS), "loan_commercial")
        for day in FRIDAYS
    ]
    rows += [(s, day, 39.0) for s in ("funding_cost", "tlref") for day in FRIDAYS]
    rows += [("cpi", date(2025, 11, 1), 100), ("cpi", date(2026, 11, 1), 130)]
    rows += [("cpi_expected_12m", date(2026, 11, 1), 25)]
    with db:
        db.executemany(
            "INSERT INTO observations VALUES (?, ?, ?)", [(s, d.isoformat(), v) for s, d, v in rows]
        )
        db.execute("INSERT INTO policy_rate VALUES ('2026-10-23', 36)")
    db.close()
    return client


def test_snapshot_has_what_the_page_needs(filled):
    body = filled.get("/api/snapshot").json()
    assert body["week"]["day"] == "2026-12-18"
    assert [b["series_id"] for b in body["buckets"]] == [b.series_id for b in BUCKETS]
    assert body["signals"][0]["rule"] == "policy_gap"
    assert body["naive_sign_errors"] == {"wrong": 8, "total": 8}


def test_history_works_for_weeks_without_inflation_data(filled):
    rows = filled.get("/api/history/deposit_3m").json()
    assert [r["day"] for r in rows] == sorted(d.isoformat() for d in FRIDAYS)
    assert rows[0]["spread"] == pytest.approx(rows[0]["deposit"] - rows[0]["funding"])


def test_scenario(filled):
    body = filled.get("/api/scenario", params={"days": 32, "rate": 38}).json()
    assert body["bucket"] == "3 aya kadar"
    assert body["margin"] == pytest.approx(body["funding"] - body["usable_cost"])


@pytest.mark.parametrize(
    "params",
    [
        {"days": 0, "rate": 38},
        {"days": 366, "rate": 38},
        {"days": 32, "rate": -1},
        {"days": 32, "rate": "nan"},
        {"days": 32, "rate": 38, "amount": 0},
        {"days": 32},
    ],
)
def test_scenario_refuses_impossible_input(filled, params):
    assert filled.get("/api/scenario", params=params).status_code == 422


def test_series_says_what_kind_of_rate_it_is(filled):
    body = filled.get("/api/series/deposit_3m", params={"start": "2026-12-11"}).json()
    assert body["basis"] == "compound"
    assert [o["day"] for o in body["observations"]] == ["2026-12-11", "2026-12-18"]


@pytest.mark.parametrize("path", ["/api/series/unknown", "/api/history/unknown"])
def test_unknown_names_give_404(filled, path):
    assert filled.get(path).status_code == 404


def test_empty_database_tells_the_user_what_to_do(client):
    response = client.get("/api/snapshot")
    assert response.status_code == 503
    assert "update" in response.json()["detail"]


def test_requests_cannot_write_to_the_database(filled):
    db = store.connect_read_only()
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        db.execute("DELETE FROM observations")
    db.close()


def test_note_endpoint_without_a_note(filled):
    assert filled.get("/api/note").json() == {"status": "missing"}


def test_page_and_its_files_are_served(client):
    page = client.get("/").text
    for file in ("style.css", "app.js", "vendor/echarts.common.min.js"):
        assert file in page
        assert client.get("/" + file).status_code == 200
