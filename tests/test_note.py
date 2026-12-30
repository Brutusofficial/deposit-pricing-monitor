"""The note flow with a fake model that answers from a script. No real model is needed."""

import json
from datetime import date, timedelta

import httpx2
import pytest

from deposit_monitor import evaluation, store
from deposit_monitor.analytics import weeks
from deposit_monitor.config import Settings
from deposit_monitor.facts import fact_sheet
from deposit_monitor.llm import ApiModel, ModelError, ModelTimeout, OllamaModel, from_settings
from deposit_monitor.note import current_note, parse, write_note

LAST = date(2026, 12, 18)
GOOD = {
    "headline": "TCMB fonlama faizi, politika faizinin 3,00 puan üzerinde.",
    "sentences": [
        "Politika faizi %36,00 seviyesinde.",
        "TCMB fonlama faizi %39,00 seviyesinde.",
        "Yıllık enflasyon %30,00 oldu.",
    ],
}
BAD = {**GOOD, "headline": "TCMB fonlama faizi, politika faizinin 4,00 puan üzerinde."}


class ScriptedModel:
    name = "fake-model"

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def ask(self, messages, schema, attempt):
        self.asked.append(messages)
        answer = self.answers[min(attempt, len(self.answers)) - 1]
        return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)


@pytest.fixture
def db():
    connection = store.connect(":memory:")
    rows = []
    for i in range(8):
        day = LAST - timedelta(weeks=i)
        rows += [(s, day, 45.0 - i / 4) for s in ("deposit_1m", "deposit_3m", "deposit_6m")]
        rows += [("deposit_12m", day, 41.0), ("loan_commercial", day, 47.0)]
        rows += [("funding_cost", day, 39.0), ("tlref", day, 39.0)]
    for month, value in ((date(2025, 11, 1), 100), (date(2026, 11, 1), 130)):
        rows.append(("cpi", month, value))
    rows += [("cpi", date(2025, 10, 1), 100), ("cpi", date(2026, 10, 1), 130)]
    rows += [("cpi", date(2025, 9, 1), 100), ("cpi", date(2026, 9, 1), 130)]
    rows += [("cpi_expected_12m", date(2026, m, 1), 24.0) for m in (9, 10, 11)]
    with connection:
        connection.executemany(
            "INSERT INTO observations VALUES (?, ?, ?)", [(s, d.isoformat(), v) for s, d, v in rows]
        )
        connection.execute("INSERT INTO policy_rate VALUES ('2026-01-01', 36)")
    yield connection
    connection.close()


def test_a_correct_note_is_published_with_its_sources(db):
    write_note(db, ScriptedModel(GOOD))
    shown = current_note(db)
    assert shown["status"] == "published"
    assert shown["model"] == "fake-model"
    assert [c["text"] for c in shown["checked"]] == ["3,00", "36,00", "39,00", "30,00"]


def test_a_wrong_note_is_never_published(db):
    made = write_note(db, ScriptedModel(BAD))
    assert len(made) == 3
    shown = current_note(db)
    assert shown["status"] == "rejected"
    assert "headline" not in shown
    assert shown["problems"][0]["text"] == "4,00"


def test_the_model_is_told_what_was_wrong_and_may_correct_it(db):
    model = ScriptedModel(BAD, GOOD)
    assert [a.ok for a in write_note(db, model)] == [False, True]
    assert "4,00 veri listesinde yok" in model.asked[1][-1]["content"]
    assert current_note(db)["attempts"] == 2


def test_a_published_note_is_withdrawn_when_the_data_is_revised(db):
    write_note(db, ScriptedModel(GOOD))
    with db:
        db.execute("UPDATE policy_rate SET rate = 35")
    shown = current_note(db)
    assert shown["status"] == "outdated"
    assert "headline" not in shown


def test_long_maturities_give_no_gap_to_the_model(db):
    ids = {f.id for f in fact_sheet(weeks(db))}
    assert {"deposit_1m_gap", "deposit_3m_gap", "deposit_12m_cost"} <= ids
    assert not {"deposit_6m_gap", "deposit_12m_gap"} & ids


def test_no_note_yet(db):
    assert current_note(db) == {"status": "missing"}


@pytest.mark.parametrize("answer", ["", "Merhaba!", '{"headline": "x"}', "[1, 2]", '{"a": '])
def test_answers_in_the_wrong_format_are_rejected(db, answer):
    made = write_note(db, ScriptedModel(answer))
    assert not made[-1].ok
    assert made[-1].problems[0].rule == "invalid_format"


def test_json_inside_a_code_block_is_accepted():
    text = json.dumps(GOOD, ensure_ascii=False)
    assert parse(f"```json\n{text}\n```\nBaşka bir metin").headline == GOOD["headline"]


def test_the_verifier_catches_every_generated_error_and_refuses_no_correct_note(db):
    result = evaluation.test_verifier(weeks(db))
    assert result["correct_notes"] > 0
    assert result["refused_by_mistake"] == 0
    for name, count in result["broken_notes"].items():
        assert count["made"] == count["caught"], name


def test_model_evaluation_counts_first_answers(db):
    results = list(evaluation.test_model(ScriptedModel(BAD, GOOD), weeks(db), last_weeks=1))
    result = evaluation.summary("fake-model", results)
    assert (result["passed_first_time"], result["published"], result["weeks"]) == (0, 1, 1)
    assert [a["problems"] for a in results[0]["attempts"]] == [["not_in_data: 4,00"], []]


def test_an_answer_that_takes_too_long_costs_one_attempt_not_the_whole_run(db):
    class SlowOnce(ScriptedModel):
        def ask(self, messages, schema, attempt):
            if attempt == 1:
                raise ModelTimeout("No answer")
            return super().ask(messages, schema, attempt)

    made = write_note(db, SlowOnce(GOOD))
    assert [a.problems[0].rule if a.problems else "ok" for a in made] == ["no_answer", "ok"]


def test_ollama_request(monkeypatch):
    sent = {}

    def fake_post(url, **kwargs):
        sent.update(kwargs["json"], url=url)
        request = httpx2.Request("POST", url)
        return httpx2.Response(200, json={"message": {"content": "hi"}}, request=request)

    monkeypatch.setattr(httpx2, "post", fake_post)
    model = OllamaModel("qwen3.5:9b", "http://localhost:11434/")
    assert model.ask([], {"type": "object"}, 1) == "hi"
    assert sent["url"] == "http://localhost:11434/api/chat"
    assert sent["think"] is False and sent["format"] == {"type": "object"}
    assert sent["options"]["num_predict"] > 0  # the answer must have an upper limit


def test_a_stopped_model_gives_a_clear_message():
    with pytest.raises(ModelError, match="Is it running"):
        OllamaModel("m", "http://127.0.0.1:9").ask([], {}, 1)


def test_the_model_can_be_swapped_in_settings():
    settings = Settings(
        llm_provider="api", llm_model="m", llm_api_url="https://example.com/v1", llm_api_key="k"
    )
    assert isinstance(from_settings(settings), ApiModel)
    with pytest.raises(ModelError, match="LLM_API_KEY"):
        from_settings(Settings(llm_provider="api", llm_api_key=""))
