"""Checks a note written by a language model against the fact sheet. No model is involved.

The verifier trusts nothing the model says about itself. It finds every number in the text
and asks four questions, in this order:
  1. Is this value in our data?
  2. Is the unit right? A rate has a percent sign, a difference is in points.
  3. Does it belong to the thing the sentence is about? "Politika faizi %39,00" is wrong
     even though 39,00 is a real number: it is the funding cost.
  4. Does the direction match? Up or down, cheaper or dearer.
Then it looks for claims the data cannot support: reasons, forecasts, advice, records.

It is built to reject when in doubt. A good note that is refused costs one more try; a wrong
note that is published costs trust.
"""

import re
from dataclasses import dataclass
from datetime import date

from deposit_monitor.facts import Fact, Kind, turkish_date


@dataclass(frozen=True)
class Problem:
    rule: str
    text: str  # the part of the note that is wrong
    detail: str  # in Turkish: shown on the dashboard and sent back to the model


@dataclass(frozen=True)
class Match:
    text: str
    fact_id: str
    description: str
    value: float


def fold(text: str) -> str:
    """Lower case with the same length as the input, so positions stay valid."""
    return text.replace("İ", "i").replace("I", "ı").lower()


# Longer phrases first: "beklenen enflasyon" must not be read as plain "enflasyon".
SUBJECTS = re.compile(
    r"(?P<expectation>beklenen (?:yıllık )?enflasyon|enflasyon beklenti|beklenti)"
    r"|(?P<inflation>enflasyon|tüfe)"
    r"|(?P<policy>politika faiz)"
    r"|(?P<funding>fonlama|aofm)"
    r"|(?P<deposit_1m>\b(?:1|bir) aya kadar)"
    r"|(?P<deposit_3m>\b(?:3|üç) aya kadar)"
    r"|(?P<deposit_6m>\b(?:6|altı) aya kadar)"
    r"|(?P<deposit_12m>\b(?:1|bir) yıla kadar)"
)
# Numbers that are part of a name, not a figure. Anything else with a digit is checked.
NAMES = re.compile(r"\b(?:1|3|6) aya kadar|\b1 yıla kadar|\b12 ay sonra\w*|\b12 aylık|\b4 hafta\w*")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")

UP = r"\b(?:art(?!ık\b|ı\b)\w*|yüksel(?!t)\w*|çık\w*)"
DOWN = r"\b(?:azal\w*|düş(?!ük)\w*|gerile\w*|in(?:di|er|en|iyor|miş|me)\w*)"
ABOVE = r"\b(?:pahalı\w*|üzerinde\w*|üstünde\w*|yüksek\w*)"
BELOW = r"\b(?:ucuz\w*|altında\w*|düşük\w*)"
KNOWN_NAMES = {"TCMB", "AOFM", "TL"}
DIRECTION = {
    Kind.CHANGE: (re.compile(UP), re.compile(DOWN)),
    Kind.GAP: (re.compile(ABOVE), re.compile(BELOW)),
}
ANY_DIRECTION = re.compile("|".join((UP, DOWN, ABOVE, BELOW)))

WORD_NUMBER = (
    r"(?:bir|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|yirmi|otuz|kırk|elli|altmış|yetmiş"
    r"|seksen|doksan|yüz|yarım|çeyrek|buçuk)"
)
UNSUPPORTED = (
    (
        "negation",
        re.compile(r"\bdeğil\w*|\b\w+(?:ma|me)(?:dı|di|mış|miş|z)\b"),
        "Olumsuz cümle kurma, bilgiyi listedeki gibi yaz.",
    ),
    (
        "judgement",
        re.compile(
            r"\b(?:sabit|cazip|avantaj|güçl|zayıf|hızl|yavaş|belirgin|ciddi|önemli|olumlu|olumsuz"
            r"|istikrar|geride|aştı|aşan|yakın|müşteri|kâr|hacim|hacmi)\w*"
        ),
        "Bu yorum veya konu veri listesinde yok.",
    ),
    (
        "foreign_script",
        re.compile(r"[^\u0000-\u024F\u2000-\u206F\u20BA\u2212]+"),
        "Metinde Türkçe olmayan karakterler var.",
    ),
    (
        "spelled_number",
        re.compile(rf"\byüzde {WORD_NUMBER}\b|\b{WORD_NUMBER}(?: \w+)? (?:puan|kat)\w*"),
        "Sayılar rakamla yazılmalı.",
    ),
    (
        "cause",
        re.compile(r"\b(?:çünkü|nedeniyle|sebebiyle|sayesinde|yüzünden|etkisiyle|dolayı\w*)\b"),
        "Veride neden bilgisi yok, neden belirtilemez.",
    ),
    (
        "forecast",
        re.compile(
            r"\b(?!gelecek\b)\w+(?:acak|ecek)(?:tır|tir)?\b|\bbekleniyor\b|\bbeklenmektedir\b"
            r"|\böngör\w*|\btahmin\w*|\bmuhtemel\w*"
        ),
        "Not yalnızca bu haftayı anlatır, tahmin içeremez.",
    ),
    (
        "advice",
        re.compile(r"\b(?!temeli\b)\w+(?:malı|meli)(?:dır|dir|yız|yiz)?\b|\böner\w*|\btavsiye\w*"),
        "Not öneri içeremez.",
    ),
    (
        "superlative",
        re.compile(r"\ben (?:yüksek|düşük|ucuz|pahalı|çok|az|hızlı)\w*|\brekor\w*|\btarihi\b"),
        "Sıralama veya rekor iddiası veri listesinde yok.",
    ),
)


def _value(token: str) -> tuple[float, int]:
    """Read 37,75 or 1.234,5 or 37.75. Returns the value and its number of decimals."""
    if "," in token:
        whole, _, decimals = token.replace(".", "").partition(",")
    elif token.count(".") == 1 and len(token.split(".")[1]) != 3:
        whole, decimals = token.split(".")
    else:
        whole, decimals = token.replace(".", ""), ""
    decimals = decimals.replace(",", "")
    return float(f"{whole}.{decimals or 0}"), len(decimals)


def _same(fact: Fact, number: float, decimals: int) -> bool:
    actual = abs(fact.value)
    if decimals == 0:  # "%39" is fine for 39,00 but not as a rounding of 38,29
        return abs(actual - number) < 0.005
    return abs(round(actual, decimals) - number) < 1e-9


def _subject_before(text: str, start: int, only: set[str] | None = None) -> str | None:
    """Turkish puts the subject first, so take the last one before the number.
    If there is none, take the first one after it ("%36,00 olan politika faizi")."""
    found = [m for m in SUBJECTS.finditer(text) if only is None or m.lastgroup in only]
    before = [m.lastgroup for m in found if m.start() < start]
    if before:
        return before[-1]
    return found[0].lastgroup if found else None


DEPOSITS = {"deposit_1m", "deposit_3m", "deposit_6m", "deposit_12m"}
OTHERS = {"policy", "funding", "inflation", "expectation"}


def _subject_fits(fact: Fact, text: str, start: int) -> bool:
    """Is the number attached to the right rate, and to the right comparison?"""
    if fact.id.endswith("_cost") and fact.subject in DEPOSITS:
        # Our own figure after conversion. Calling it the published rate would be wrong.
        if "yayımlanan" in text or not re.search(r"maliyet|basit faiz", text):
            return False
    if fact.kind is Kind.LEVEL:
        return _subject_before(text, start) == fact.subject
    if fact.id == "policy_gap":
        named = {m.lastgroup for m in SUBJECTS.finditer(text)}
        return {"policy", "funding"} <= named
    if _subject_before(text, start, DEPOSITS) != fact.subject:
        return False
    if fact.kind is Kind.CHANGE:
        # Our change is that of the published compound rate. In a sentence about the converted
        # cost it would be read as the change of that cost, which is a different number.
        if re.search(r"maliyet|basit faiz", text):
            return False
        return bool(re.search(r"\b(?:4|dört) hafta", text))  # not "this week"
    # Our gap is measured against central bank funding and nothing else.
    return _subject_before(text, start, OTHERS) == "funding"


# In "politika faizinin 3 puan üzerinde" the ending marks what we compare WITH.
COMPARED_WITH = re.compile(
    r"(?:(?P<policy>politika faiz)|(?P<funding>fonlama(?:sı)?(?: faiz| maliyet)?))"
    r"[iı]?(?:nin|nın|nden|ndan|den|dan|ne|na)\b"
)


def _funding_against_policy(text: str, start: int) -> bool:
    """True if the sentence measures funding against the policy rate, False if the reverse."""
    marked = [m.lastgroup for m in COMPARED_WITH.finditer(text, 0, start)]
    if marked:
        return marked[-1] == "policy"
    # No ending: "politika faizi %36, fonlama faizi %39 ve 3 puan üzerinde" is about the last one.
    return _subject_before(text, start, {"policy", "funding"}) == "funding"


def _direction(
    fact: Fact, text: str, start: int, windows: tuple[tuple[int, int], ...]
) -> tuple[str | None, set[int]]:
    """Does the text say up or down, cheaper or dearer, as the fact does?

    Returns the broken rule, or None if all is well, and where the direction words are.
    """
    if fact.kind is Kind.LEVEL:
        return None, set()
    sign = fact.value
    if fact.id == "policy_gap" and not _funding_against_policy(text, start):
        sign = -sign  # "politika faizi, fonlamanın 3 puan altında" says it the other way round
    positive, negative = DIRECTION[fact.kind]
    for low, high in windows:
        ups = {m.start() for m in positive.finditer(text, low, high)}
        downs = {m.start() for m in negative.finditer(text, low, high)}
        if ups or downs:
            right = bool(ups) == (sign > 0) and bool(downs) == (sign < 0)
            return (None if right else "wrong_direction"), ups | downs
    return "no_direction", set()


def check_sentence(
    sentence: str, facts: list[Fact], week: date
) -> tuple[list[Match], list[Problem]]:
    matches: list[Match] = []
    problems: list[Problem] = []
    text = fold(sentence)

    # Blank out names and the correct date, keeping every position the same.
    right_date = fold(turkish_date(week))
    visible = text.replace(right_date, " " * len(right_date))
    visible = NAMES.sub(lambda m: " " * len(m.group()), visible)
    numbers = list(NUMBER.finditer(visible))
    used_directions: set[int] = set()

    for index, found in enumerate(numbers):
        shown = found.group()
        start, end = found.span()
        number, decimals = _value(shown)
        candidates = [f for f in facts if _same(f, number, decimals)]
        if not candidates:
            problems.append(Problem("not_in_data", shown, f"{shown} veri listesinde yok."))
            continue

        is_rate = bool(re.search(r"(?:%\s?|\byüzde )$", text[:start]))
        is_points = bool(re.match(r"\s*puan", text[end:]))
        if is_rate == is_points:  # neither, or both
            candidates = []
        elif is_rate:
            candidates = [f for f in candidates if f.kind is Kind.LEVEL]
        else:
            candidates = [f for f in candidates if f.kind is not Kind.LEVEL]
        if not candidates:
            detail = f"{shown} yanlış birimle yazılmış. Oranlar %, farklar puan ile yazılır."
            problems.append(Problem("wrong_unit", shown, detail))
            continue

        fitting = [f for f in candidates if _subject_fits(f, text, start)]
        if not fitting:
            right = candidates[0]
            detail = (
                f"{shown} yanlış faize, döneme veya kıyasa bağlanmış."
                f" Doğrusu: {right.description}: {right.wording}."
            )
            problems.append(Problem("wrong_subject", shown, detail))
            continue

        # The verb follows the number: look up to the next number, then back to the previous one,
        # then to the end, for lists that share one verb ("... 2,14 puan, ... 2,92 puan arttı").
        after = (end, numbers[index + 1].start() if index + 1 < len(numbers) else len(text))
        before = (numbers[index - 1].end() if index else 0, start)
        # Two facts can share a value in the same week, so every fitting one gets a chance.
        results = [
            (f, *_direction(f, text, start, (after, before, (end, len(text))))) for f in fitting
        ]
        fact, rule, used = next((r for r in results if r[1] is None), results[0])
        if rule is not None:
            detail = f"{shown} puanın yönü yok veya yanlış. Doğrusu: {fact.wording}."
            problems.append(Problem(rule, shown, detail))
            continue
        used_directions |= used
        matches.append(Match(shown, fact.id, fact.description, fact.value))

    for name in re.findall(r"\b[A-ZÇĞİÖŞÜ]{2,}\b", sentence):
        if name not in KNOWN_NAMES:
            problems.append(Problem("unknown_name", name, f"{name} veri listesinde geçmiyor."))
    for rule, pattern, detail in UNSUPPORTED:
        problems += [Problem(rule, m.group(), detail) for m in pattern.finditer(visible)]
    if not numbers:
        problems.append(Problem("no_number", sentence, "Cümlede doğrulanabilecek sayı yok."))
    elif not problems:
        for m in ANY_DIRECTION.finditer(text):
            if m.start() not in used_directions:
                problems.append(
                    Problem("unsupported_claim", m.group(), "Bu ifade bir sayıya bağlı değil.")
                )
    return matches, problems


def check_note(
    sentences: list[str], facts: list[Fact], week: date
) -> tuple[list[Match], list[Problem]]:
    matches: list[Match] = []
    problems: list[Problem] = []
    for sentence in sentences:
        found, wrong = check_sentence(sentence, facts, week)
        matches += found
        problems += wrong

    seen: set[str] = set()
    for match in matches:
        # Policy, funding and inflation rates may come up again as context, results may not.
        if match.fact_id in seen and match.fact_id.startswith("deposit_"):
            detail = f"{match.description} bilgisi iki kez yazılmış. Bir kez yaz."
            problems.append(Problem("repetition", match.text, detail))
        seen.add(match.fact_id)
    return matches, problems
