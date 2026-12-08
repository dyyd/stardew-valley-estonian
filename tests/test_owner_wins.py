"""Issue #19: a person's accept/pick/edit decides a row; later machine edits never replace it, and machine tools skip
it. A person's flag only marks the row for attention: its text keeps shipping."""

import importlib.util
import sys
from collections import Counter
from pathlib import Path

import pytest

from sdvet import corrections
from sdvet.build import choose, shipped_rows
from sdvet.db import PEOPLE, Store, is_person

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ENGINE = "claude-opus-5-5"


@pytest.fixture
def store(tmp_path):
    """Invented rows, each with a clean Claude candidate."""
    s = Store(tmp_path / "s.db")
    for key, en, et in [("A", "Apple", "Õun"), ("B", "Pear", "Pirn"), ("C", "Plum", "Ploom"), ("D", "Fig", "Viiger")]:
        s.upsert_string("Strings/UI", key, en, {}, grp="ui")
        s.add_candidate(s.row_id("Strings/UI", key), ENGINE, "eng", et, [])
    return s


def rid(s, key):
    return s.row_id("Strings/UI", key)


def test_the_person_reviewers_are_one_shared_definition():
    assert PEOPLE == ("owner-feedback", "owner-review", "owner-decision")
    assert is_person(None) and is_person("owner-feedback") and is_person("owner-review")
    assert is_person("owner-decision")
    assert not is_person("grok-review-auto") and not is_person("import-todo")
    assert load("progress").PEOPLE is PEOPLE


@pytest.mark.parametrize("person", ["owner-feedback", "owner-review", None])
def test_a_later_machine_edit_does_not_replace_a_persons_review(store, person):
    a = rid(store, "A")
    store.add_review(a, "edit", "Õunake", reviewer=person)
    store.add_review(a, "edit", "Masina õun", reviewer="grok-review-auto")
    store.add_review(a, "edit", "Teine masina õun", reviewer="import-todo")
    assert choose(store, a) == ("Õunake", "reviewed")
    assert store.final_text(a) == "Õunake"
    assert store.decision(a)["reviewer"] == person


def test_a_later_persons_review_replaces_an_earlier_one(store):
    a = rid(store, "A")
    store.add_review(a, "edit", "Õunake", reviewer="owner-feedback")
    store.add_review(a, "edit", "Masina õun", reviewer="import-todo")
    store.add_review(a, "edit", "Õunapuu vili", reviewer="owner-review")
    assert choose(store, a) == ("Õunapuu vili", "reviewed")
    store.add_review(a, "accept", "Õunapuu vili")  # NULL = the first review tool, still a person
    assert store.decision(a)["reviewer"] is None


def test_a_persons_flag_keeps_the_persons_text_shipping(store):
    b = rid(store, "B")
    store.add_review(b, "edit", "Pirnike", reviewer="owner-feedback")
    store.add_review(b, "flag", "vale sõna", reviewer="owner-review")
    assert choose(store, b) == ("Pirnike", "reviewed") and store.person_flagged(b)
    store.add_review(b, "edit", "Masina pirn", reviewer="grok-review-auto")  # the person's edit still wins
    assert choose(store, b) == ("Pirnike", "reviewed") and store.person_flagged(b)
    store.add_review(b, "edit", "Pirn", reviewer="owner-review")  # a newer person's edit clears the flag
    assert choose(store, b) == ("Pirn", "reviewed") and not store.person_flagged(b)
    shipped = {r["key"]: t for r, t in shipped_rows(store, {"ui"})}
    assert shipped["B"] == "Pirn"


def test_a_persons_flag_without_a_persons_edit_keeps_the_machine_text_shipping(store):
    b, c = rid(store, "B"), rid(store, "C")
    store.add_review(b, "edit", "Masina pirn", reviewer="import-todo")
    store.add_review(b, "flag", "vale sõna", reviewer="owner-review")
    assert choose(store, b) == ("Masina pirn", "reviewed") and store.person_flagged(b)
    store.add_review(c, "flag", reviewer=None)  # no review text at all: the candidate keeps shipping
    assert choose(store, c) == ("Ploom", "candidate") and store.decision(c) is None and store.person_flagged(c)


def test_without_a_person_the_newest_machine_review_wins_and_machine_flags_are_ignored(store):
    c = rid(store, "C")
    store.add_review(c, "edit", "Ploomike", reviewer="grok-review-auto")
    store.add_review(c, "edit", "Ploomipuu vili", reviewer="import-todo")
    store.add_review(c, "flag", "kahtlane", reviewer="grok-review-auto")
    assert choose(store, c) == ("Ploomipuu vili", "reviewed")
    assert store.person_review(c) is None
    d = rid(store, "D")
    assert choose(store, d) == ("Viiger", "candidate") and store.decision(d) is None


def test_build_ships_the_persons_text_and_flagged_rows(store):
    a, b = rid(store, "A"), rid(store, "B")
    store.add_review(a, "edit", "Õunake", reviewer="owner-feedback")
    store.add_review(a, "edit", "Masina õun", reviewer="import-todo")
    store.add_review(b, "flag", reviewer="owner-feedback")
    skipped = Counter()
    shipped = {r["key"]: t for r, t in shipped_rows(store, {"ui"}, skipped)}
    assert shipped == {"A": "Õunake", "B": "Pirn", "C": "Ploom", "D": "Viiger"}
    assert not skipped


def test_person_guard_skips_and_reports_person_rows(store):
    a, c = rid(store, "A"), rid(store, "C")
    store.add_review(a, "edit", "Õunake", reviewer="owner-review")
    store.add_review(c, "edit", "Ploomike", reviewer="grok-review-auto")
    guard = corrections.PersonGuard(store)
    assert guard.skip(a, "Strings/UI|A") and not guard.skip(c, "Strings/UI|C")
    assert guard.skipped == [(a, "Strings/UI|A", "owner-review", "edit")]
    lines = []
    guard.report(lines.append)
    assert lines == ["skipped 1 rows with a person's review (not edited):", f"  {a} Strings/UI|A (owner-review edit)"]


def test_apply_import_todo_skips_person_rows(store):
    todo = load("apply_import_todo")
    a, b = rid(store, "A"), rid(store, "B")
    store.add_review(a, "edit", "Õunake", reviewer="owner-feedback")
    guard = corrections.PersonGuard(store)
    log = todo.apply(store, {("Strings/UI", "A"): "Masina õun", ("Strings/UI", "B"): "Pirnike"}, guard=guard)
    assert [x[0] for x in log] == ["Strings/UI|B"]
    assert [x[0] for x in guard.skipped] == [a]
    assert [r["reviewer"] for r in store.row(a)["reviews"]] == ["owner-feedback"]  # nothing stored
    assert choose(store, b) == ("Pirnike", "reviewed")


def test_apply_owner_notes_5_import_todo_edits_skip_person_rows(store):
    notes = load("apply_owner_notes_5")
    a = rid(store, "A")
    store.add_review(a, "edit", "Õunake", reviewer=None)
    guard = corrections.PersonGuard(store)
    assert notes.apply(store, {("Strings/UI", "A"): "Masina õun"}, rules=False, guard=guard) == []
    assert guard.skipped == [(a, "Strings/UI|A", "review tool (NULL)", "edit")]


def test_apply_owner_notes_7_stores_the_machine_text_as_the_owners(store):
    notes = load("apply_owner_notes_7")
    a = rid(store, "A")
    store.add_review(a, "edit", "Õunake", reviewer="owner-feedback")
    store.add_review(a, "edit", "Masina õun", reviewer="import-todo")
    assert choose(store, a) == ("Õunake", "reviewed")
    log = notes.apply(store, {("Strings/UI", "A"): "Masina õun"})
    assert [(x[0], x[3], x[4], x[5]) for x in log] == [(a, "Õunake", "Masina õun", "owner-feedback")]
    assert choose(store, a) == ("Masina õun", "reviewed") and store.decision(a)["reviewer"] == "owner-feedback"
    assert notes.apply(store, {("Strings/UI", "A"): "Masina õun"}) == []  # re-runnable


def test_import_grok_review_auto_apply_skips_person_rows(store):
    igr = load("import_grok_review")
    a, c = rid(store, "A"), rid(store, "C")
    store.add_review(a, "edit", "Õunake", reviewer="owner-review")
    recs = [{"id": i, "file": "ui/0001.review.json", "status": "stored", "check": [], "seen": choose(store, i)[0]}
            for i in (a, c)]
    guard = corrections.PersonGuard(store)
    log = igr.auto_apply(store, recs, {a: [("Õunake", "Õun")], c: [("Ploom", "Ploomike")]}, protected=set(),
                         guard=guard)
    assert [x[0] for x in log] == [c]
    assert guard.skipped == [(a, "ui/0001.review.json", "owner-review", "edit")]
    assert choose(store, a) == ("Õunake", "reviewed") and choose(store, c) == ("Ploomike", "reviewed")
