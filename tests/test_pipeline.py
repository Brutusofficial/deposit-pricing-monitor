"""End-to-end tests of the pipeline with a fake EVDS and an in-memory database."""

from datetime import date

import pytest

from deposit_monitor import pipeline, store
from deposit_monitor.evds import EvdsClient, EvdsError, RawObservation

TODAY = date(2026, 12, 30)


class FakeEvds:
    """Returns the same small answer for every series unless told otherwise."""

    def __init__(self):
        self.values = {"18-12-2026": "40", "11-12-2026": "39.5"}
        self.broken: set[str] = set()
        self.starts: dict[str, date] = {}

    def raw_observations(self, code, start, end):
        self.starts[code] = start
        if code in self.broken:
            raise EvdsError("no answer")
        return [RawObservation(day, value) for day, value in self.values.items()]


@pytest.fixture
def db():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def update(db, tmp_path):
    policy = tmp_path / "policy.csv"
    policy.write_text("effective_date,rate\n2026-10-23,36.00\n")

    def run(evds, full=False):
        return pipeline.update(db, evds, TODAY, full, policy)

    return run


def values(db, table="observations", series="deposit_3m"):
    return db.execute(f"SELECT * FROM {table} WHERE series_id = ?", (series,)).fetchall()


def test_running_twice_changes_nothing(db, update):
    evds = FakeEvds()
    update(evds)
    before = values(db), values(db, "raw_observations")
    second = update(evds)
    assert sum(second.new.values()) == sum(second.revised.values()) == 0
    assert (values(db), values(db, "raw_observations")) == before


def test_a_revision_updates_clean_data_and_keeps_the_old_raw_value(db, update):
    evds = FakeEvds()
    update(evds)
    evds.values["18-12-2026"] = "40.7"
    report = update(evds)
    assert (report.new["deposit_3m"], report.revised["deposit_3m"]) == (0, 1)
    assert values(db)[-1] == ("deposit_3m", "2026-12-18", 40.7)
    history = [r[2] for r in values(db, "raw_observations") if r[1] == "18-12-2026"]
    assert history == ["40", "40.7"]


def test_a_value_that_is_revised_back_counts_as_the_latest(db, update):
    evds = FakeEvds()
    for value in ("40", "41", "40"):
        evds.values["18-12-2026"] = value
        update(evds)
    assert values(db)[-1][2] == 40


def test_one_failing_series_does_not_stop_the_others_or_lose_old_data(db, update):
    evds = FakeEvds()
    update(evds)
    evds.broken.add("TP.TRY.MT02")
    report = update(evds)
    assert report.failed == {"deposit_3m": "no answer"}
    assert len(values(db)) == 2


def test_later_updates_only_read_the_recent_past(db, update):
    evds = FakeEvds()
    update(evds)
    assert evds.starts["TP.TRY.MT02"] == pipeline.HISTORY_START
    update(evds)
    assert evds.starts["TP.TRY.MT02"] == date(2026, 12, 18) - pipeline.REVISION_WINDOW
    update(evds, full=True)
    assert evds.starts["TP.TRY.MT02"] == pipeline.HISTORY_START


def test_policy_file_is_compared_with_the_bis_series(db, update):
    evds = FakeEvds()
    evds.values = {"2026-11": "36"}
    rules = {i.rule for i in update(evds).issues}
    assert "policy_mismatch" not in rules
    evds.values = {"2026-11": "37"}
    issues = [i for i in update(evds).issues if i.rule == "policy_mismatch"]
    assert [i.detail for i in issues] == ["BIS 37, our file 36.0"]


def test_long_periods_are_cut_at_new_year_without_gaps_or_overlaps(monkeypatch):
    client = EvdsClient("test-key")
    windows = []
    monkeypatch.setattr(
        client, "_window", lambda code, start, end: windows.append((start, end)) or []
    )
    client.raw_observations("TP.A", date(2019, 5, 17), TODAY)
    assert windows == [
        (date(2019, 5, 1), date(2020, 12, 31)),
        (date(2021, 1, 1), date(2022, 12, 31)),
        (date(2023, 1, 1), date(2024, 12, 31)),
        (date(2025, 1, 1), TODAY),
    ]


def test_the_same_day_twice_in_one_answer_is_stored_once(db):
    rows = [RawObservation("2026-11", "36"), RawObservation("2026-11", "36")]
    assert store.add_raw(db, "cpi", rows, "2026-12-30T00:00:00") == (1, 0)


def test_the_real_policy_file_is_sorted_and_plausible():
    rows = store.POLICY_CSV.read_text().splitlines()[1:]
    days = [date.fromisoformat(row.split(",")[0]) for row in rows]
    assert days == sorted(set(days))
    assert all(5 <= float(row.split(",")[1]) <= 60 for row in rows)
