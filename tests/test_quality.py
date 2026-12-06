"""sdvet.quality: placeholder-neutral text for the scorers, SLOR, signal files and the review-queue confidence."""

import math

import pytest

from sdvet import quality
from sdvet.db import Store
from sdvet.mask import mask


@pytest.mark.parametrize("text, want", [
    ("Tere, @!$h", "Tere, Alex!"),
    ("Üks pakk veel... Head aega, {0}.", "Üks pakk veel... Head aega, Alex."),
    ("Maksab {0}g.", "Maksab 5g."),
    ("Esimene lõik.#$b#Teine lõik.$s", "Esimene lõik.\nTeine lõik."),
    ("Tema on tore^Tema on tore", "Tema on tore\nTema on tore"),
    ("Kallis @,^vaata seda! %item object 388 50 %%[#]Pealkiri", "Kallis Alex,\nvaata seda!\nPealkiri"),
    ("$q 102 sad#Kas sa tulid?#$r 103 0 a#Jah", "Kas sa tulid?\nJah"),
    ("Mul on [LocalizedText Strings\\Objects:Bouquet_Name] käes.", "Mul on Alex käes."),
])
def test_neutralise_swaps_inserts_for_a_name_and_drops_codes(text, want):
    assert quality.neutralise(text) == want


def test_neutralise_masked_uses_the_tokens_of_the_original():
    masked, tokens = mask("Tere, @!$h")
    assert quality.neutralise_masked('Hello, <x id="1"/>!<x id="2"/>', tokens) == "Hello, Alex!"
    assert quality.neutralise_masked("Hello!", tokens) == "Hello!"


def test_word_count_ignores_codes():
    assert quality.word_count("Tere, @!$h#$b#Kuidas läheb?") == 4


def test_slor_subtracts_the_unigram_log_probability_per_token():
    assert quality.slor([-2.0, -4.0], [-5.0, -7.0]) == pytest.approx(3.0)
    assert quality.slor([], []) is None


def test_unigram_is_smoothed_and_normalised():
    uni = quality.Unigram([[1, 2, 2], [2, 3]])
    total = sum(math.exp(uni.logprob(t)) for t in (1, 2, 3)) + math.exp(uni.logprob(99)) * (uni.vocab - 3)
    assert total == pytest.approx(1.0)
    assert uni.logprob(2) > uni.logprob(1) > uni.logprob(99)


def test_percentiles_within_group_rank_low_values_low():
    vals = {1: 0.1, 2: 0.5, 3: 0.9, 4: 0.3}
    grp = {1: "ui", 2: "ui", 3: "ui", 4: "mail"}
    p = quality.percentiles(vals, grp)
    assert p[1] < p[2] < p[3]
    assert p[4] == 0.5


def test_confidence_downweights_naturalness_on_short_rows():
    pct = {"backtrans_chrf": 0.9, "slor": 0.1}
    long_row = quality.confidence(pct, words=8)
    short_row = quality.confidence(pct, words=2)
    assert short_row > long_row
    assert quality.confidence({}, words=5) is None


def test_signal_file_round_trip_and_staleness(tmp_path):
    f = quality.SignalFile(tmp_path / "x.jsonl")
    f.add(1, "tekst", 0.5, extra="bt")
    f.add(2, "teine", 0.7)
    f.save()
    g = quality.SignalFile(tmp_path / "x.jsonl")
    assert g.value(1, "tekst") == 0.5
    assert g.value(1, "muutunud") is None
    assert g.records[1]["extra"] == "bt"


def test_scored_rows_shipped_and_owner_before(tmp_path):
    store = Store(tmp_path / "s.db")
    for key, en, et in [("A", "Hello", "Tere"), ("B", "Bye", "Nägemist"), ("C", "Same", "Same")]:
        store.upsert_string("Strings/UI", key, en, {}, grp="ui")
        store.add_candidate(store.row_id("Strings/UI", key), "claude-opus-5-5", "multi", et, [])
    b = store.row_id("Strings/UI", "B")
    store.add_review(b, "edit", "Head aega", needed_edit=True, reviewer="owner-feedback")
    assert [(r[0], r[3]) for r in quality.scored_rows(store)] == [(1, "Tere"), (b, "Head aega")]
    assert list(quality.scored_rows(store, "owner-before")) == [(b, "ui", "Bye", "Nägemist")]
    assert quality.owner_rows(store) == {b}


def test_owner_rows_follow_the_decision_rule(tmp_path):
    """A later machine edit does not take a row from the owner (issue #19); the review tool's owner-review counts."""
    store = Store(tmp_path / "s.db")
    for key in "ABC":
        store.upsert_string("Strings/UI", key, "Hello", {}, grp="ui")
        store.add_candidate(store.row_id("Strings/UI", key), "claude-opus-5-5", "multi", "Tere", [])
    a, b, c = (store.row_id("Strings/UI", k) for k in "ABC")
    store.add_review(a, "edit", "Tervist", needed_edit=True, reviewer="owner-feedback")
    store.add_review(a, "edit", "Tervitus", reviewer="import-todo")
    store.add_review(b, "accept", "Tere", reviewer="owner-review")
    store.add_review(c, "edit", "Hei", reviewer="grok-review-auto")
    assert quality.owner_rows(store) == {a, b}
    assert [(r[0], r[3]) for r in quality.scored_rows(store, "owner-before")] == [(a, "Tere")]


def test_store_scores_writes_row_level_signal(tmp_path):
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/UI", "A", "Hello", {}, grp="ui")
    rid = store.row_id("Strings/UI", "A")
    quality.store_scores(store, "slor", {rid: 1.25})
    assert store.row(rid)["scores"] == {"slor": 1.25}


def test_rate_survives_zero_elapsed_time():
    # issue #40: Windows' coarse clock can measure 0 s between two time.time() calls
    assert quality.rate(10, 2.0) == 5.0
    assert quality.rate(3, 0.0) > 0
