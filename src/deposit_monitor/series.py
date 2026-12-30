"""The series catalogue: every EVDS series the project uses, described in one place.

The most important field is `basis`. TCMB publishes deposit and loan rates as
annual COMPOUND rates, while the funding cost and TLREF are SIMPLE rates.
Subtracting one from the other without converting gives a wrong spread.
"""

from dataclasses import dataclass
from enum import StrEnum


class Basis(StrEnum):
    COMPOUND = "compound"  # annual effective rate, interest on interest included
    SIMPLE = "simple"  # annual simple rate, as quoted in the money market
    INDEX = "index"  # an index level, not a rate
    CHANGE = "change"  # annual percentage change (inflation)


class Frequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


@dataclass(frozen=True)
class Series:
    id: str  # our own short name, used in the database and the API
    code: str  # EVDS code
    label: str  # shown on the dashboard, so it is in Turkish
    frequency: Frequency
    basis: Basis
    name_must_contain: tuple[str, ...]  # words expected in the official EVDS name
    low: float  # plausible range: catches unit errors such as 0.45 instead of 45
    high: float
    max_age_days: int  # older than this means the series has stopped updating


def _deposit(id_: str, code: str, label: str, *words: str) -> Series:
    return Series(
        id=id_,
        code=code,
        label=label,
        frequency=Frequency.WEEKLY,
        basis=Basis.COMPOUND,
        name_must_contain=(*words, "TL Mevduat"),
        low=1,
        high=100,
        max_age_days=21,
    )


def _loan(id_: str, code: str, label: str, *words: str) -> Series:
    return Series(
        id=id_,
        code=code,
        label=label,
        frequency=Frequency.WEEKLY,
        basis=Basis.COMPOUND,
        name_must_contain=words,
        low=1,
        high=150,
        max_age_days=21,
    )


CATALOGUE: tuple[Series, ...] = (
    # New TL deposits opened during the week, weighted by amount.
    _deposit("deposit_1m", "TP.TRY.MT01", "1 aya kadar mevduat", "1 Aya Kadar"),
    _deposit("deposit_3m", "TP.TRY.MT02", "3 aya kadar mevduat", "3 Aya Kadar"),
    _deposit("deposit_6m", "TP.TRY.MT03", "6 aya kadar mevduat", "6 Aya Kadar"),
    _deposit("deposit_12m", "TP.TRY.MT04", "1 yıla kadar mevduat", "1 Yıla Kadar"),
    _deposit("deposit_over_12m", "TP.TRY.MT05", "1 yıl ve üzeri mevduat", "Daha Uzun"),
    _deposit("deposit_total", "TP.TRY.MT06", "Toplam mevduat", "Toplam"),
    # New TL loans.
    _loan("loan_commercial", "TP.KTF18", "Ticari kredi (KMH ve kart hariç)", "Ticari", "Hariç"),
    _loan("loan_consumer", "TP.KTF10", "İhtiyaç kredisi", "İhtiyaç"),
    _loan("loan_housing", "TP.KTF12", "Konut kredisi", "Konut"),
    # Money market. AOFM is what banks actually pay the central bank on average.
    Series(
        "funding_cost",
        "TP.APIFON4",
        "TCMB ortalama fonlama maliyeti (AOFM)",
        Frequency.DAILY,
        Basis.SIMPLE,
        ("Ağırlıklı Ortalama", "Fonlama"),
        1,
        100,
        10,
    ),
    Series(
        "tlref",
        "TP.BISTTLREF.ORAN",
        "TLREF",
        Frequency.DAILY,
        Basis.SIMPLE,
        ("TLREF",),
        1,
        100,
        10,
    ),
    Series(
        "policy_rate_bis",
        "TP.BISPOLFAIZ.TUR",
        "Politika faizi (aylık)",
        Frequency.MONTHLY,
        Basis.SIMPLE,
        ("Türkiye",),
        1,
        100,
        100,
    ),
    # Inflation, for real rates.
    Series(
        "cpi",
        "TP.TUKFIY2025.GENEL",
        "TÜFE endeksi (2025=100)",
        Frequency.MONTHLY,
        Basis.INDEX,
        ("Genel",),
        1,
        1000,
        75,
    ),
    Series(
        "cpi_expected_12m",
        "TP.ENFBEK.PKA12ENF",
        "12 ay sonrası enflasyon beklentisi",
        Frequency.MONTHLY,
        Basis.CHANGE,
        ("12 Ay",),
        1,
        150,
        75,
    ),
)

BY_ID = {s.id: s for s in CATALOGUE}
