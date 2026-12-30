"""How good is the verifier, and how good is the model?

Part 1 needs no model. We write correct notes from real data in three different styles, then
break them on purpose, one error at a time. Two numbers matter: how many broken notes are
caught, and how many correct notes are refused by mistake.

Part 2 runs the model on past weeks and counts how often its first answer passes.

Limit of part 1: we invented the errors and the wordings, so it shows that the rules work as
designed, not that they catch every mistake a model can make.
"""

import random
import time
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import date, timedelta

from deposit_monitor.facts import Fact, fact_sheet, turkish_date
from deposit_monitor.llm import Model
from deposit_monitor.note import attempts
from deposit_monitor.signals import TREND_WEEKS, tr
from deposit_monitor.verifier import check_note

Facts = dict[str, Fact]


def _style_plain(f: Facts, day: str) -> list[str]:
    return [
        f"{day} haftasında politika faizi {f['policy_rate'].wording}.",
        f"3 aya kadar mevduatın {_cost(f)} {f['deposit_3m_cost'].wording}.",
        f"3 aya kadar mevduat, TCMB fonlamasına göre {f['deposit_3m_gap'].wording}.",
        f"3 aya kadar vadede faiz son 4 haftada {f['deposit_3m_change'].wording}.",
    ]


def _style_joined(f: Facts, day: str) -> list[str]:
    return [
        f"Politika faizi {f['policy_rate'].wording}, TCMB fonlama faizi"
        f" {f['funding_cost'].wording} seviyesinde.",
        f"3 aya kadar mevduatın {_cost(f)} {f['deposit_3m_cost'].wording} oldu ve TCMB"
        f" fonlamasından {f['deposit_3m_gap'].wording} kaldı.",
        f"Son dört haftada 3 aya kadar vadede faiz {f['deposit_3m_change'].wording}.",
        f"Yıllık enflasyon {f['inflation'].wording}, 12 ay sonrası beklenti ise"
        f" {f['expected_inflation'].wording}.",
    ]


def _style_reversed(f: Facts, day: str) -> list[str]:
    return [
        f"{f['policy_rate'].wording} olan politika faizi {day} haftasında geçerliydi.",
        f"TCMB fonlamasına göre 3 aya kadar mevduat {f['deposit_3m_gap'].wording}.",
        f"{f['deposit_3m_cost'].wording}, 3 aya kadar mevduatın {_cost(f)} oldu.",
        f"4 haftalık dönemde 3 aya kadar vadede faiz {f['deposit_3m_change'].wording}.",
    ]


def _cost(f: Facts) -> str:
    text = f["deposit_3m_cost"].description
    return "gerçek maliyeti" if "gerçek" in text else "basit faiz karşılığı"


STYLES = (_style_plain, _style_joined, _style_reversed)

# Each function returns the broken note, or None if this note offers nothing to break.
Break = Callable[[list[str], Facts, date, random.Random], list[str] | None]


def _swap(lines: list[str], old: str, new: str) -> list[str] | None:
    if old == new or not any(old in line for line in lines):
        return None
    done = False
    result = []
    for line in lines:
        if not done and old in line:
            line, done = line.replace(old, new, 1), True
        result.append(line)
    return result


def _number(fact: Fact) -> str:
    return tr(abs(fact.value))


def small_change(lines, f, week, rng):
    fact = f["deposit_3m_cost"]
    return _swap(lines, _number(fact), tr(fact.value + rng.choice((-0.1, 0.1, 0.01, -0.01))))


def swapped_digits(lines, f, week, rng):
    shown = _number(f["deposit_3m_cost"])
    return _swap(lines, shown, shown[1] + shown[0] + shown[2:])


def other_subject(lines, f, week, rng):
    return _swap(lines, f["policy_rate"].wording, f["funding_cost"].wording) if (
        abs(f["policy_rate"].value - f["funding_cost"].value) >= 0.01
    ) else None  # fmt: skip


def other_maturity(lines, f, week, rng):
    fact = f["deposit_3m_gap"]
    return _swap(lines, f"3 aya kadar mevduat {fact.wording}", f"6 aya kadar mevduat {fact.wording}"
                 ) or _swap(lines, "3 aya kadar mevduatın", "6 aya kadar mevduatın")  # fmt: skip


def flipped_gap(lines, f, week, rng):
    old = f["deposit_3m_gap"].wording
    new = old.replace("ucuz", "pahalı") if "ucuz" in old else old.replace("pahalı", "ucuz")
    return _swap(lines, old, new)


def flipped_trend(lines, f, week, rng):
    old = f["deposit_3m_change"].wording
    new = old.replace("arttı", "azaldı") if "arttı" in old else old.replace("azaldı", "arttı")
    return _swap(lines, old, new)


def percent_for_points(lines, f, week, rng):
    shown = _number(f["deposit_3m_gap"])
    return _swap(lines, f"{shown} puan", f"%{shown}")


def wrong_date(lines, f, week, rng):
    return _swap(lines, turkish_date(week), turkish_date(week - timedelta(weeks=1)))


def invented_number(lines, f, week, rng):
    return [*lines, f"Mevduat hacmi %{tr(rng.uniform(1, 9))} arttı."]


def spelled_number(lines, f, week, rng):
    return [*lines, "Fark yaklaşık iki puan oldu."]


def invented_cause(lines, f, week, rng):
    return _swap(lines, "3 aya kadar", "Artan talep nedeniyle 3 aya kadar")


def wrong_period(lines, f, week, rng):
    for old in ("son 4 haftada", "Son dört haftada", "4 haftalık dönemde"):
        broken = _swap(lines, old, "bu hafta")
        if broken:
            return broken
    return None


def wrong_benchmark(lines, f, week, rng):
    return _swap(lines, "TCMB fonlamasına göre", "politika faizine göre") or _swap(
        lines, "TCMB fonlamasından", "politika faizinden"
    )


def change_of_cost(lines, f, week, rng):
    return _swap(lines, "vadede faiz", "mevduatın maliyeti")


def negated(lines, f, week, rng):
    wording = f["deposit_3m_gap"].wording
    return _swap(lines, wording, f"{wording} değil")


def forecast(lines, f, week, rng):
    return [*lines, f"Politika faizi {f['policy_rate'].wording} seviyesinden inecek."]


BREAKS: dict[str, Break] = {
    "Sayı biraz değişti": small_change,
    "Rakamlar yer değiştirdi": swapped_digits,
    "Doğru sayı, yanlış faiz": other_subject,
    "Doğru sayı, yanlış vade": other_maturity,
    "Ucuz ve pahalı ters": flipped_gap,
    "Arttı ve azaldı ters": flipped_trend,
    "Puan yerine yüzde": percent_for_points,
    "Yanlış hafta": wrong_date,
    "Yanlış dönem": wrong_period,
    "Yanlış kıyas": wrong_benchmark,
    "Maliyetin değişimi sanma": change_of_cost,
    "Olumsuza çevirme": negated,
    "Uydurma sayı": invented_number,
    "Yazıyla sayı": spelled_number,
    "Uydurma neden": invented_cause,
    "Tahmin": forecast,
}


def test_verifier(history: list[dict], last_weeks: int = 104) -> dict:
    rng = random.Random(1)
    correct = refused = 0
    made: Counter[str] = Counter()
    caught: Counter[str] = Counter()
    first = max(len(history) - last_weeks, TREND_WEEKS)
    for end in range(first + 1, len(history) + 1):
        facts = fact_sheet(history[:end])
        by_id = {f.id: f for f in facts}
        if not {"deposit_3m_gap", "deposit_3m_change"} <= by_id.keys():
            continue  # nothing moved that week
        week = date.fromisoformat(history[end - 1]["day"])
        for style in STYLES:
            lines = style(by_id, turkish_date(week))
            correct += 1
            refused += bool(check_note(lines, facts, week)[1])
            for name, break_ in BREAKS.items():
                broken = break_(lines, by_id, week, rng)
                if broken is None:
                    continue
                made[name] += 1
                caught[name] += bool(check_note(broken, facts, week)[1])
    return {
        "correct_notes": correct,
        "refused_by_mistake": refused,
        "broken_notes": {name: {"made": made[name], "caught": caught[name]} for name in BREAKS},
    }


def test_model(model: Model, history: list[dict], last_weeks: int = 10) -> Iterator[dict]:
    """One result per week, handed over as soon as it is ready, so that nothing is lost."""
    first = max(len(history) - last_weeks, TREND_WEEKS)
    for end in range(first + 1, len(history) + 1):
        started = time.monotonic()
        made = attempts(model, history[:end])
        yield {
            "week": history[end - 1]["day"],
            "published": made[-1].ok,
            "seconds": round(time.monotonic() - started),
            "attempts": [
                {
                    "note": a.note.lines() if a.note else a.raw_answer,
                    "problems": [f"{p.rule}: {p.text}" for p in a.problems],
                }
                for a in made
            ],
        }


def summary(model_name: str, results: list[dict]) -> dict:
    return {
        "model": model_name,
        "weeks": len(results),
        "passed_first_time": sum(r["published"] and len(r["attempts"]) == 1 for r in results),
        "published": sum(r["published"] for r in results),
        "results": results,
    }
