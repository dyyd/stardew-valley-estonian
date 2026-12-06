"""sdvet.agreement: chrF agreement between the machine drafts, TranslateGemma discounted (made-up strings)."""

import pytest

from sdvet.agreement import ENGINE_WEIGHTS, score_agreement
from sdvet.chrf import pairwise_agreement, symmetric_chrf
from sdvet.db import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "box", en="Blue box", sources={}, grp="ui")
    return s


def scores(s, rid):
    row = s.row(rid)
    return row["scores"].get("agreement"), {c["engine"] + "/" + c["source"]: c["scores"].get("agreement")
                                            for c in row["candidates"]}


def test_weighted_pairwise_agreement_discounts_a_draft():
    texts = {1: "Sinine kast", 2: "Sinine kast", 3: "Kollane kott"}
    full, _ = pairwise_agreement(texts)
    low, per = pairwise_agreement(texts, {3: 0.1})
    assert low > full  # the odd one out counts less
    off = symmetric_chrf("Sinine kast", "Kollane kott")
    assert per[1] == pytest.approx((1.0 + 0.1 * off) / 1.1)
    assert per[3] == pytest.approx(off)
    assert pairwise_agreement(texts, {1: 0, 2: 0, 3: 0}) == (None, {})


def test_translategemma_counts_clearly_less_than_tartunlp():
    assert ENGINE_WEIGHTS["translategemma"] <= 0.25 * ENGINE_WEIGHTS["tartunlp"]


def test_gemma_disagreeing_barely_moves_the_row_agreement(store):
    rid = store.row_id("Strings/UI", "box")
    store.add_candidate(rid, "tartunlp", "eng", "Sinine kast", [])
    store.add_candidate(rid, "tartunlp", "ger", "Sinine kast", [])
    store.add_candidate(rid, "translategemma", "eng", "Pikakarvalised kassid", [])
    assert score_agreement(store, groups=["ui"]) == 1
    row, per = scores(store, rid)
    off = symmetric_chrf("Sinine kast", "Pikakarvalised kassid")
    w = ENGINE_WEIGHTS["translategemma"]
    assert row == pytest.approx((1.0 + 2 * w * off) / (1 + 2 * w))
    assert row > 0.75
    assert per["translategemma/eng"] == pytest.approx(off)  # it is still scored, for comparison


def test_placeholder_broken_gemma_drafts_are_left_out(store):
    rid = store.row_id("Strings/UI", "box")
    store.add_candidate(rid, "tartunlp", "eng", "Sinine kast", [])
    store.add_candidate(rid, "tartunlp", "ger", "Sinine kast", [])
    store.add_candidate(rid, "translategemma", "eng", "Kollane kott [Nimi]", ["missing:1", "codes_differ"])
    store.add_candidate(rid, "translategemma", "rus", "Kollane kott", ["runaway"])
    store.set_score(rid, "agreement", 0.2, candidate_id=store.candidates(rid)[2]["id"])  # stale, from before
    score_agreement(store, groups=["ui"])
    row, per = scores(store, rid)
    assert row == pytest.approx(1.0)
    assert per == {"tartunlp/eng": pytest.approx(1.0), "tartunlp/ger": pytest.approx(1.0),
                   "translategemma/eng": None, "translategemma/rus": None}
    assert len(store.candidates(rid)) == 4  # the drafts stay in the database


def test_broken_tartunlp_drafts_still_count(store):
    rid = store.row_id("Strings/UI", "box")
    store.add_candidate(rid, "tartunlp", "eng", "Sinine kast", [])
    store.add_candidate(rid, "tartunlp", "rus", "Sinine kast", ["codes_differ"])
    assert score_agreement(store, groups=["ui"]) == 1


def test_only_machine_drafts_take_part(store):
    rid = store.row_id("Strings/UI", "box")
    store.add_candidate(rid, "tartunlp", "eng", "Sinine kast", [])
    store.add_candidate(rid, "claude-opus-5-5", "multi", "Kollane kott", [])
    store.add_candidate(rid, "grok-review", "multi", "Roheline kott", [])
    assert score_agreement(store, groups=["ui"]) == 0
    assert scores(store, rid)[0] is None


def test_row_that_drops_below_two_drafts_loses_its_old_score(store):
    rid = store.row_id("Strings/UI", "box")
    store.add_candidate(rid, "tartunlp", "eng", "Sinine kast", [])
    store.add_candidate(rid, "translategemma", "eng", "Sinine [Nimi]", ["missing:1"])
    store.set_score(rid, "agreement", 0.4)
    assert score_agreement(store, groups=["ui"]) == 0
    assert scores(store, rid)[0] is None


def test_scoring_by_row_ids_touches_only_those_rows(store):
    store.upsert_string("Strings/UI", "cup", en="Cup", sources={}, grp="ui")
    box, cup = store.row_id("Strings/UI", "box"), store.row_id("Strings/UI", "cup")
    for rid in (box, cup):
        store.add_candidate(rid, "tartunlp", "eng", "Sinine kast", [])
        store.add_candidate(rid, "tartunlp", "ger", "Sinine kast", [])
    assert score_agreement(store, ids=[cup]) == 1
    assert scores(store, box)[0] is None and scores(store, cup)[0] == pytest.approx(1.0)
