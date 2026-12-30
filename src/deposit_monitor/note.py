"""The weekly note: ask the model, verify, and publish only if every check passes."""

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from deposit_monitor.analytics import weeks
from deposit_monitor.facts import Fact, fact_sheet, turkish_date
from deposit_monitor.llm import Model, ModelTimeout
from deposit_monitor.verifier import Match, Problem, check_note

MAX_ATTEMPTS = 3


class Note(BaseModel):
    """The shape the model must answer in."""

    model_config = ConfigDict(extra="forbid")

    headline: str = Field(min_length=10, max_length=140)
    sentences: list[str] = Field(min_length=3, max_length=5)

    def lines(self) -> list[str]:
        return [self.headline, *self.sentences]


@dataclass(frozen=True)
class Attempt:
    number: int
    raw_answer: str
    note: Note | None
    matches: list[Match]
    problems: list[Problem]

    @property
    def ok(self) -> bool:
        return self.note is not None and not self.problems


INSTRUCTIONS = """\
Bir bankanın hazine ekibi için haftalık kısa bir durum notu yazıyorsun. Türkçe yaz.

Kurallar:
1. Yalnızca aşağıdaki listedeki bilgileri kullan. Sayıları listedeki yazımıyla aynen kopyala.
2. Hesap yapma, yeni sayı üretme, sayıları yazıyla yazma.
3. Her cümlede listeden en az bir sayı olsun ve sayının neye ait olduğu aynı cümlede yazsın.
   "Gerçek maliyet" bilgisini "gerçek maliyet" diye adlandır.
4. Oranları % ile, farkları "puan" ile ve yönüyle yaz: "1,25 puan arttı", "0,80 puan ucuz".
   Son 4 haftadaki değişimi, maliyetten ayrı bir cümlede ve "yayımlanan faiz" diye yaz.
5. Neden, tahmin, öneri veya "en yüksek" gibi sıralama yazma. Veride bunlar yok.
6. Kısa ve sade cümleler kur. Her cümlede en fazla iki sayı olsun.
7. "headline" şu kalıpta olsun, sayı ve yön listeden gelsin:
   "3 aya kadar mevduat, TCMB fonlamasına göre X puan ucuz."
   "sentences" bu farkı tekrarlamasın, başka bilgiler versin.

Cevabı şu JSON biçiminde ver: {"headline": "tek cümlelik özet", "sentences": ["cümle", ...]}
"sentences" 3 ile 5 cümle arasında olsun."""


def _messages(facts: list[Fact], week: date) -> list[dict]:
    listed = "\n".join(f"- {f.description}: {f.wording}" for f in facts)
    return [
        {"role": "system", "content": INSTRUCTIONS},
        {"role": "user", "content": f"Hafta: {turkish_date(week)}\n\nBilgiler:\n{listed}"},
    ]


def parse(raw: str) -> Note:
    """Accept a JSON object even if the model wrapped it in a code block or added text."""
    start = raw.find("{")
    if start < 0:
        raise ValueError("no JSON object")
    data, _ = json.JSONDecoder().raw_decode(raw[start:])
    return Note.model_validate(data)


def attempts(model: Model, history: list[dict]) -> list[Attempt]:
    """Up to three tries. After a rejection the model sees what was wrong with its note."""
    week = date.fromisoformat(history[-1]["day"])
    facts = fact_sheet(history)
    messages = _messages(facts, week)
    made: list[Attempt] = []
    for number in range(1, MAX_ATTEMPTS + 1):
        raw, note, matches = "", None, []
        try:
            raw = model.ask(messages, Note.model_json_schema(), number)
            note = parse(raw)
            matches, problems = check_note(note.lines(), facts, week)
        except ModelTimeout as error:
            made.append(Attempt(number, raw, None, [], [Problem("no_answer", "", str(error))]))
            continue
        except (ValueError, ValidationError) as error:  # bad JSON is a ValueError too
            detail = "Cevap istenen JSON biçiminde değil."
            problems = [Problem("invalid_format", type(error).__name__, detail)]
        made.append(Attempt(number, raw, note, matches, problems))
        if made[-1].ok:
            break
        wrong = "\n".join(f"- {p.text}: {p.detail}" for p in problems)
        again = f"Not reddedildi:\n{wrong}\n\nDüzeltip tamamını yeniden yaz."
        messages = [
            *messages[:2],
            {"role": "assistant", "content": raw},
            {"role": "user", "content": again},
        ]
    return made


def write_note(db: sqlite3.Connection, model: Model) -> list[Attempt]:
    history = weeks(db)
    if not history:
        raise LookupError("The database is empty. Run: python -m deposit_monitor update")
    made = attempts(model, history)
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with db:
        db.executemany(
            "INSERT INTO notes (week, created_at, model, attempt, status, raw_answer, issues)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    history[-1]["day"], now, model.name, a.number,
                    "published" if a.ok else "rejected", a.raw_answer,
                    json.dumps([asdict(p) for p in a.problems], ensure_ascii=False),
                )
                for a in made
            ],
        )  # fmt: skip
    return made


def current_note(db: sqlite3.Connection) -> dict:
    """What the dashboard may show for the latest week.

    A stored note is verified again on every read. If TCMB has revised a figure since the note
    was written, the note no longer matches the data and is withdrawn by itself.
    """
    history = weeks(db)
    if not history:
        raise LookupError("The database is empty. Run: python -m deposit_monitor update")
    week = history[-1]["day"]
    row = db.execute(
        "SELECT model, attempt, status, raw_answer, issues FROM notes"
        " WHERE week = ? ORDER BY id DESC LIMIT 1",
        (week,),
    ).fetchone()
    if row is None:
        return {"status": "missing"}
    model, attempt, status, raw, issues = row
    if status == "rejected":
        return {"status": "rejected", "model": model, "attempts": attempt,
                "problems": json.loads(issues)}  # fmt: skip
    note = parse(raw)
    matches, problems = check_note(note.lines(), fact_sheet(history), date.fromisoformat(week))
    if problems:
        return {"status": "outdated", "model": model, "problems": [asdict(p) for p in problems]}
    return {
        "status": "published",
        "model": model,
        "attempts": attempt,
        "headline": note.headline,
        "sentences": note.sentences,
        "checked": [asdict(m) for m in matches],
    }
