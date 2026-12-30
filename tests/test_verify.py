"""Each test breaks one thing and expects the check to notice it. Numbers are made up."""

from datetime import date

import pytest

from deposit_monitor.config import Settings
from deposit_monitor.evds import EvdsError, Observation, SeriesInfo
from deposit_monitor.series import BY_ID, CATALOGUE, Basis
from deposit_monitor.verify import check_series, fold

TODAY = date(2026, 12, 30)
SERIES = BY_ID["deposit_3m"]
GOOD_NAME = "3 Aya Kadar Vadeli (TL Mevduat, Akım, %)"


class FakeClient:
    def __init__(self, name=GOOD_NAME, day=date(2026, 12, 18), value=40.0, error=None):
        self.name, self.day, self.value, self.error = name, day, value, error

    def describe(self, code):
        if self.error:
            raise EvdsError(self.error)
        return SeriesInfo(code, self.name, "HAFTALIK", "") if self.name else None

    def observations(self, code, start, end):
        return [Observation(self.day, self.value)] if self.day else []


def test_a_correct_series_passes():
    assert check_series(FakeClient(), SERIES, TODAY).ok


@pytest.mark.parametrize(
    ("client", "problem"),
    [
        (FakeClient(name=None), "not found"),
        (FakeClient(name="3 Aya Kadar Vadeli (Euro Mevduat, Akım, %)"), "TL Mevduat"),
        (FakeClient(day=date(2026, 1, 2)), "days old"),
        (FakeClient(value=0.40), "outside"),
        (FakeClient(day=None), "no recent observations"),
        (FakeClient(error="EVDS refused the key"), "refused the key"),
    ],
)
def test_each_kind_of_problem_is_reported(client, problem):
    check = check_series(client, SERIES, TODAY)
    assert not check.ok
    assert problem in " ".join(check.problems)


def test_turkish_letters_compare_correctly():
    assert fold("İhtiyaç KREDİSİ") == fold("ihtiyaç kredisi")
    assert fold("Ağırlıklı") == fold("AĞIRLIKLI")


def test_catalogue_has_no_duplicates():
    assert len({s.code for s in CATALOGUE}) == len(CATALOGUE) == len(BY_ID)


def test_deposits_and_loans_are_compound_but_money_market_rates_are_simple():
    for series in CATALOGUE:
        if series.id.startswith(("deposit_", "loan_")):
            assert series.basis is Basis.COMPOUND
    assert BY_ID["funding_cost"].basis is Basis.SIMPLE
    assert BY_ID["tlref"].basis is Basis.SIMPLE


def test_the_key_is_hidden_when_settings_are_printed(monkeypatch):
    monkeypatch.setenv("EVDS_API_KEY", "secret-test-key")
    assert "secret-test-key" not in repr(Settings())
