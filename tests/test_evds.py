"""The client is tested against a fake server. All numbers here are made up for the tests."""

from datetime import date

import httpx2
import pytest

from deposit_monitor.evds import EvdsClient, EvdsError, parse_day

KEY = "secret-test-key"
START, END = date(2026, 12, 1), date(2026, 12, 31)


def client_returning(response: httpx2.Response, seen: list | None = None) -> EvdsClient:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(request)
        return response

    return EvdsClient(KEY, transport=httpx2.MockTransport(handler))


def test_key_is_sent_as_header_and_never_in_the_url():
    seen: list[httpx2.Request] = []
    client_returning(httpx2.Response(200, json={"items": []}), seen).observations(
        "TP.A", START, END
    )
    assert seen[0].headers["key"] == KEY
    assert KEY not in str(seen[0].url)
    assert str(seen[0].url).endswith(
        "/igmevdsms-dis/series=TP.A&startDate=01-12-2026&endDate=31-12-2026&type=json"
    )


def test_observations_are_sorted_and_empty_cells_are_skipped():
    items = [
        {"Tarih": "18-12-2026", "TP_A": "12.5"},
        {"Tarih": "11-12-2026", "TP_A": None},
        {"Tarih": "04-12-2026", "TP_A": "11"},
    ]
    client = client_returning(httpx2.Response(200, json={"items": items}))
    result = client.observations("TP.A", START, END)
    assert [(o.day, o.value) for o in result] == [
        (date(2026, 12, 4), 11.0),
        (date(2026, 12, 18), 12.5),
    ]


def test_reaching_the_row_limit_is_an_error_because_old_rows_are_dropped_silently():
    items = [{"Tarih": "01-12-2026", "TP_A": "1"}] * 1000
    client = client_returning(httpx2.Response(200, json={"items": items}))
    with pytest.raises(EvdsError, match="1000-row limit"):
        client.observations("TP.A", START, END)


def test_missing_column_is_an_error_not_an_empty_result():
    items = [{"Tarih": "01-12-2026", "TP_OTHER": "1"}]
    client = client_returning(httpx2.Response(200, json={"items": items}))
    with pytest.raises(EvdsError, match="TP_A is missing"):
        client.observations("TP.A", START, END)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx2.Response(403), "refused the key"),
        (httpx2.Response(302, headers={"location": "https://example.com/"}), "HTTP 302"),
        (httpx2.Response(200, text="<html></html>"), "did not return JSON"),
    ],
)
def test_bad_answers_raise_a_clear_error_without_the_key(response, message):
    with pytest.raises(EvdsError, match=message) as error:
        client_returning(response).observations("TP.A", START, END)
    assert KEY not in str(error.value)


def test_describe_returns_none_for_an_unknown_code():
    assert client_returning(httpx2.Response(200, json=[])).describe("TP.A") is None


def test_empty_key_is_rejected_before_any_request():
    with pytest.raises(EvdsError, match="EVDS_API_KEY is empty"):
        EvdsClient("  ")


def test_date_formats():
    assert parse_day("18-12-2026") == date(2026, 12, 18)
    assert parse_day("2026-11") == date(2026, 11, 1)
    assert parse_day("2026-1") == date(2026, 1, 1)
    with pytest.raises(EvdsError):
        parse_day("2026-Q4")
