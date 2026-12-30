"""Sentences the verifier must accept or refuse. All figures are made up for the test.

The refused sentences marked "tricky" once slipped through. They were written by hand to find
gaps that the generated errors in evaluation.py did not show.
"""

from datetime import date

import pytest

from deposit_monitor.facts import Fact, Kind
from deposit_monitor.verifier import check_note, check_sentence

WEEK = date(2026, 12, 18)
FACTS = [
    Fact("policy_rate", Kind.LEVEL, "policy", 36.0, "Politika faizi", "%36,00"),
    Fact("funding_cost", Kind.LEVEL, "funding", 39.0, "TCMB fonlama faizi", "%39,00"),
    Fact("inflation", Kind.LEVEL, "inflation", 30.08, "Yıllık enflasyon", "%30,08"),
    Fact("expected_inflation", Kind.LEVEL, "expectation", 24.04, "12 ay sonrası", "%24,04"),
    Fact("policy_gap", Kind.GAP, "policy", 3.0, "Fonlama ve politika", "3,00 puan üzerinde"),
    Fact("deposit_3m_cost", Kind.LEVEL, "deposit_3m", 38.29, "3 aya kadar maliyet", "%38,29"),
    Fact("deposit_3m_gap", Kind.GAP, "deposit_3m", -1.36, "3 aya kadar fark", "1,36 puan ucuz"),
    Fact("deposit_3m_change", Kind.CHANGE, "deposit_3m", 2.92, "3 aya kadar", "2,92 puan arttı"),
    Fact("deposit_6m_change", Kind.CHANGE, "deposit_6m", 3.7, "6 aya kadar", "3,70 puan arttı"),
]


def rules(sentence, facts=FACTS):
    return {p.rule for p in check_sentence(sentence, facts, WEEK)[1]}


@pytest.mark.parametrize(
    "sentence",
    [
        "Politika faizi %36,00 iken TCMB fonlama faizi %39,00 seviyesinde.",
        "%36,00 olan politika faizi 18 Aralık 2026 haftasında geçerliydi.",
        "TCMB fonlama faizi, politika faizinin 3,00 puan üzerinde.",
        "Politika faizi, TCMB fonlama faizinin 3,00 puan altında.",
        "3 aya kadar mevduatın gerçek maliyeti %38,29, TCMB fonlamasına göre 1,36 puan ucuz.",
        "Son 4 haftada faiz 3 aya kadar vadede 2,92 puan, 6 aya kadar vadede 3,70 puan arttı.",
        "Yıllık enflasyon %30,08, 12 ay sonrası enflasyon beklentisi %24,04.",
        "TCMB fonlama faizi %39 düzeyinde.",
        # Written by Qwen 3.5 9B. Correct, but the first version refused it.
        "Politika faizi %36,00 iken TCMB fonlama faizi %39,00 seviyesinde ve 3,00 puan üzerinde.",
        "TCMB fonlama faizi %39,00 iken politika faizi %36,00 ile 3,00 puan altında.",
        "TCMB fonlama faizi, politika faizine göre 3,00 puan yüksek.",
    ],
)
def test_correct_sentences_pass(sentence):
    assert rules(sentence) == set()


@pytest.mark.parametrize(
    ("sentence", "rule"),
    [
        ("Politika faizi %36,50 seviyesinde.", "not_in_data"),
        ("3 aya kadar mevduatın gerçek maliyeti %38 oldu.", "not_in_data"),
        ("11 Aralık 2026 haftasında politika faizi %36,00.", "not_in_data"),
        ("Politika faizi %39,00 seviyesinde.", "wrong_subject"),
        ("Son 4 haftada 6 aya kadar vadede faiz 2,92 puan arttı.", "wrong_subject"),
        ("3 aya kadar mevduat, TCMB fonlamasına göre %1,36 ucuz.", "wrong_unit"),
        ("3 aya kadar mevduat, TCMB fonlamasına göre 1,36 puan pahalı.", "wrong_direction"),
        ("Son 4 haftada 3 aya kadar vadede faiz 2,92 puan azaldı.", "wrong_direction"),
        ("Politika faizi, TCMB fonlama faizinin 3,00 puan üzerinde.", "wrong_direction"),
        ("Son 4 haftada 3 aya kadar vadede değişim 2,92 puan.", "no_direction"),
        ("TCMB fonlama faizi, politika faizinin 3,00 puan altında.", "wrong_direction"),
        ("Politika faizi, TCMB fonlamasından 3,00 puan yüksek.", "wrong_direction"),
        (
            "Politika faizi %36,00, TCMB fonlama faizi %39,00 ile 3,00 puan altında.",
            "wrong_direction",
        ),
        ("Politika faizi yüzde otuz altı.", "spelled_number"),
        ("Sıkı duruş nedeniyle politika faizi %36,00.", "cause"),
        ("Politika faizi %36,00 seviyesinden inecek.", "forecast"),
        ("Banka politika faizi %36,00 iken beklemelidir.", "advice"),
        ("Politika faizi %36,00 ile en düşük seviyede.", "superlative"),
        ("Mevduat faizleri tüm vadelerde yükseldi.", "no_number"),
        ("Mevduat faizleri arttı ve politika faizi %36,00.", "unsupported_claim"),
        # Tricky: these passed the first version.
        ("Son bir haftada 3 aya kadar vadede faiz 2,92 puan arttı.", "wrong_subject"),
        ("3 aya kadar mevduat, politika faizine göre 1,36 puan ucuz.", "wrong_subject"),
        ("3 aya kadar mevduatın yayımlanan faizi %38,29.", "wrong_subject"),
        ("3 aya kadar mevduat, TCMB fonlamasına göre 1,36 puan ucuz değil.", "negation"),
        ("Enflasyon düşerken politika faizi %36,00 seviyesinde.", "unsupported_claim"),
        ("Politika faizi %36,00 ile sabit kaldı.", "judgement"),
        ("Mevduat maliyeti cazip, politika faizi %36,00.", "judgement"),
        ("QNB için 3 aya kadar mevduat, TCMB fonlamasına göre 1,36 puan ucuz.", "unknown_name"),
        ("Politika faizi %36,00 olup 存款 artıyor.", "foreign_script"),
        # Qwen 3.5 9B wrote this kind of sentence and it was published in our evaluation: the
        # published compound rate moved by 2,92 points, the converted cost by another amount.
        (
            "3 aya kadar mevduatın gerçek maliyeti %38,29 oldu ve bu oran son 4 haftada 2,92 puan"
            " arttı.",
            "wrong_subject",
        ),
        # Written by Qwen 3.5 9B on 30 December 2026, with our test figures. The range was wrong.
        ("Mevduat faizleri TCMB fonlamasına göre 1,36 ile 3,00 puan arasında ucuz.", "wrong_unit"),
    ],
)
def test_wrong_sentences_are_refused(sentence, rule):
    assert rule in rules(sentence)


def test_two_facts_with_the_same_value_do_not_confuse_the_verifier():
    facts = [
        Fact("deposit_3m_gap", Kind.GAP, "deposit_3m", -0.64, "fark", "0,64 puan ucuz"),
        Fact("deposit_3m_change", Kind.CHANGE, "deposit_3m", -0.64, "değişim", "0,64 puan azaldı"),
    ]
    assert not rules("3 aya kadar mevduat, TCMB fonlamasına göre 0,64 puan ucuz.", facts)
    assert not rules("Son 4 haftada 3 aya kadar vadede faiz 0,64 puan azaldı.", facts)


def test_the_same_result_twice_is_refused_but_context_may_return():
    gap = "3 aya kadar mevduat, TCMB fonlamasına göre 1,36 puan ucuz."
    policy = "Politika faizi %36,00 seviyesinde."
    assert [p.rule for p in check_note([gap, gap], FACTS, WEEK)[1]] == ["repetition"]
    assert check_note([gap, policy, policy], FACTS, WEEK)[1] == []


def test_equal_values_of_two_maturities_are_kept_apart():
    """On 13 November 2026 two maturities both cost 35,28 and a correct note was refused."""
    facts = [
        Fact("deposit_1m_cost", Kind.LEVEL, "deposit_1m", 35.28, "1 ay", "%35,28"),
        Fact("deposit_6m_cost", Kind.LEVEL, "deposit_6m", 35.28, "6 ay", "%35,28"),
        Fact("deposit_1m_change", Kind.CHANGE, "deposit_1m", 1.15, "1 ay", "1,15 puan arttı"),
        Fact("deposit_6m_change", Kind.CHANGE, "deposit_6m", -1.15, "6 ay", "1,15 puan azaldı"),
    ]
    note = [
        "1 aya kadar mevduatın gerçek maliyeti %35,28 oldu.",
        "6 aya kadar mevduatın gerçek maliyeti %35,28 oldu.",
    ]
    matches, problems = check_note(note, facts, WEEK)
    assert [m.fact_id for m in matches] == ["deposit_1m_cost", "deposit_6m_cost"]
    assert problems == []
    # The same slip could also have let a wrong direction through.
    assert "wrong_direction" in rules("Son 4 haftada 1 aya kadar faiz 1,15 puan azaldı.", facts)
