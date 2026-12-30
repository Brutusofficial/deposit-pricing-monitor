"""A small client for EVDS, the data service of the Turkish central bank (TCMB).

Three things about this API are unusual:
  * the key goes in an HTTP header called `key`, never in the URL;
  * parameters are appended to the path without a question mark;
  * one request returns at most 1000 observations and silently drops the oldest.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import httpx2

BASE_URL = "https://evds3.tcmb.gov.tr/igmevdsms-dis/"
MAX_OBSERVATIONS = 1000


class EvdsError(Exception):
    """Raised with a message a person can act on. Never contains the API key."""


@dataclass(frozen=True)
class SeriesInfo:
    code: str
    name: str
    frequency: str
    end_date: str


@dataclass(frozen=True)
class RawObservation:
    """One cell exactly as EVDS sent it. Kept as text so nothing is lost before we store it."""

    day_text: str
    value_text: str | None


@dataclass(frozen=True)
class Observation:
    day: date  # first day of the month for monthly series
    value: float


def parse_day(text: str) -> date:
    """EVDS writes daily and weekly dates as 18-12-2026, monthly ones as 2026-11 or 2026-1."""
    for pattern in ("%d-%m-%Y", "%Y-%m"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    raise EvdsError(f"Unknown date format from EVDS: {text!r}")


class EvdsClient:
    def __init__(self, api_key: str, transport: httpx2.BaseTransport | None = None):
        if not api_key.strip():
            raise EvdsError("EVDS_API_KEY is empty. Copy .env.example to .env and add your key.")
        # Redirects stay off: the key must only ever be sent to the official address.
        self._http = httpx2.Client(
            headers={"key": api_key.strip()},
            timeout=30,
            follow_redirects=False,
            transport=transport,  # tests pass a fake transport here
        )

    def __enter__(self) -> "EvdsClient":
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    def _get(self, path: str) -> object:
        try:
            response = self._http.get(BASE_URL + path)
        except httpx2.HTTPError as error:
            raise EvdsError(f"Could not reach EVDS: {type(error).__name__}: {error}") from error
        if response.status_code in (401, 403):
            raise EvdsError("EVDS refused the key (HTTP 403). Check EVDS_API_KEY in .env.")
        if response.status_code != 200:
            raise EvdsError(f"EVDS answered HTTP {response.status_code} for {path}")
        try:
            return response.json()
        except ValueError as error:
            raise EvdsError(f"EVDS did not return JSON for {path}") from error

    def describe(self, code: str) -> SeriesInfo | None:
        """The official catalogue entry for one series, or None if the code does not exist."""
        rows = self._get(f"serieList/type=json&code={code}")
        for row in rows if isinstance(rows, list) else []:
            fields = {key.upper(): value for key, value in row.items()}
            if fields.get("SERIE_CODE") == code:
                return SeriesInfo(
                    code=code,
                    name=str(fields.get("SERIE_NAME") or ""),
                    frequency=str(fields.get("FREQUENCY_STR") or ""),
                    end_date=str(fields.get("END_DATE") or ""),
                )
        return None

    def raw_observations(self, code: str, start: date, end: date) -> list[RawObservation]:
        """Every row between two dates, untouched.

        Long periods are split into requests of at most two calendar years, 731 rows for a
        daily series. The cuts fall on 1 January, and the start moves back to the first of its
        month, because a cut inside a month can return that month twice or not at all.
        """
        rows: list[RawObservation] = []
        start = start.replace(day=1)
        while start <= end:
            window_end = min(date(start.year + 1, 12, 31), end)
            rows += self._window(code, start, window_end)
            start = window_end + timedelta(days=1)
        return rows

    def _window(self, code: str, start: date, end: date) -> list[RawObservation]:
        payload = self._get(
            f"series={code}&startDate={start:%d-%m-%Y}&endDate={end:%d-%m-%Y}&type=json"
        )
        items = payload.get("items") if isinstance(payload, dict) else None
        if items is None:
            raise EvdsError(f"EVDS returned no 'items' list for {code}")
        if len(items) >= MAX_OBSERVATIONS:
            raise EvdsError(f"{code}: hit the 1000-row limit, ask for a shorter period")

        column = code.replace(".", "_")  # TP.TRY.MT02 comes back as TP_TRY_MT02
        if items and not any(column in item for item in items):
            raise EvdsError(f"{code}: column {column} is missing from the answer")
        return [
            RawObservation(
                day_text=str(item["Tarih"]),
                value_text=None if item.get(column) in (None, "") else str(item[column]),
            )
            for item in items
        ]

    def observations(self, code: str, start: date, end: date) -> list[Observation]:
        """Parsed values, oldest first. Empty cells are skipped, never filled in."""
        result = [
            Observation(parse_day(row.day_text), float(row.value_text))
            for row in self.raw_observations(code, start, end)
            if row.value_text is not None
        ]
        return sorted(result, key=lambda observation: observation.day)
