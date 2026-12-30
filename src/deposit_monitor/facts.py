"""The fact sheet: the only numbers the language model is allowed to use.

Each fact also carries what the verifier needs: whose number it is, whether it is a rate or
a difference, and in which direction it points.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from deposit_monitor.analytics import view_bucket
from deposit_monitor.rules import BUCKETS
from deposit_monitor.signals import TREND_WEEKS, tr

MONTHS = (
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)  # fmt: skip


# Our funding cost assumes that today's rate stays the same for the whole term. Over a long
# term the gap therefore also contains expected rate changes, and "5,69 puan ucuz" would mislead
# without that explanation. The dashboard explains it; the model does not get the number at all.
LONGEST_GAP_DAYS = 92
# Smaller movements are true but not worth a sentence ("0,01 puan azaldı").
SMALLEST_CHANGE = 0.10


class Kind(StrEnum):
    LEVEL = "level"  # a rate, written with a percent sign
    GAP = "gap"  # a difference between two rates, in points: cheaper or dearer
    CHANGE = "change"  # a movement over time, in points: up or down


@dataclass(frozen=True)
class Fact:
    id: str
    kind: Kind
    subject: str  # "policy", "funding", "inflation", "expectation" or a bucket's series id
    value: float
    description: str
    wording: str  # exactly how the model should write it


def turkish_date(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def _points(value: float, positive: str, negative: str) -> str:
    return f"{tr(abs(value))} puan {positive if value > 0 else negative}"


def fact_sheet(history: list[dict]) -> list[Fact]:
    """Facts about the last week in `history` (rows of the `weekly` view, oldest first)."""
    week, earlier = history[-1], history[-1 - TREND_WEEKS]

    def level(id_: str, subject: str, value: float, description: str) -> Fact:
        return Fact(id_, Kind.LEVEL, subject, value, description, f"%{tr(value)}")

    facts = [
        level("policy_rate", "policy", week["policy_rate"], "Politika faizi"),
        level("funding_cost", "funding", week["funding_cost"], "TCMB fonlama faizi"),
        level("inflation", "inflation", week["inflation"], "Yıllık enflasyon"),
        level(
            "expected_inflation", "expectation", week["expected_inflation"],
            "12 ay sonrası enflasyon beklentisi",
        ),
    ]  # fmt: skip
    policy_gap = week["funding_cost"] - week["policy_rate"]
    if abs(policy_gap) >= 0.01:
        wording = _points(policy_gap, "üzerinde", "altında")
        facts.append(
            Fact("policy_gap", Kind.GAP, "policy", policy_gap,
                 "TCMB fonlama faizi, politika faizinin ne kadar üzerinde veya altında", wording)
        )  # fmt: skip

    for bucket in BUCKETS:
        view = view_bucket(week, bucket)
        name, key = bucket.label, bucket.series_id
        if view.usable_cost is None:
            cost, cost_name = view.simple, "basit faiz karşılığı"
        else:
            cost, cost_name = view.usable_cost, "gerçek maliyeti"
        gap = view.spread_funding if view.spread_usable is None else view.spread_usable
        change = week[key] - earlier[key]
        facts.append(level(f"{key}_cost", key, cost, f"{name} mevduatın {cost_name}"))
        if abs(gap) >= 0.01 and bucket.days <= LONGEST_GAP_DAYS:
            facts.append(
                Fact(f"{key}_gap", Kind.GAP, key, gap,
                     f"{name} mevduat, aynı vadede TCMB fonlamasına göre",
                     _points(gap, "pahalı", "ucuz"))
            )  # fmt: skip
        if abs(change) >= SMALLEST_CHANGE:
            facts.append(
                Fact(f"{key}_change", Kind.CHANGE, key, change,
                     f"{name} vadede yayımlanan faiz, son {TREND_WEEKS} haftada",
                     _points(change, "arttı", "azaldı"))
            )  # fmt: skip
    return facts
