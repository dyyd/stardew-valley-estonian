"""tools/apply_prepared.py (issues #26 and #29): prepared row edits, names file then rephrased file."""

import importlib.util
import json
import sys
from pathlib import Path

from sdvet.build import choose
from sdvet.db import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("apply_prepared", ROOT / "tools" / "apply_prepared.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def add_row(store: Store, rid: int, asset: str, key: str, en: str, et: str | None):
    store.db.execute(
        "INSERT INTO strings (id, asset, key, en, en_hash, grp) VALUES (?,?,?,?,?,?)",
        (rid, asset, key, en, "h", "dialogue"),
    )
    if et is not None:
        store.add_candidate(rid, "claude-opus-5-5", "multi", et, [])
    store.db.commit()


def make_store(tmp_path) -> Store:
    store = Store(tmp_path / "s.db")
    add_row(store, 1, "Strings/UI", "Meet", "Meet me at the tavern.", "Kohtume kõrtsis.")
    add_row(store, 2, "Strings/UI", "Moved", "The inn is open.", "Trakter on lahti.")
    add_row(store, 3, "Strings/Objects", "Corn_Name", "Brightcorn", None)  # ships identical to English
    add_row(store, 4, "Strings/UI", "Take", "Take {0}.", "Võta {0}.")
    add_row(store, 5, "Strings/UI", "Give", "Give {0} to {1}.", "Anna {0} isikule {1}.")
    add_row(store, 6, "Strings/UI", "Same", "Hello.", "Tere, kivi.")
    add_row(store, 7, "Strings/Furniture", "Pebble", "A bright sleeping pebble.", "Hele magav Kivi.")
    add_row(store, 8, "Strings/UI", "Plain", "Welcome.", "Tere tulemast.")  # English copy, no separate Estonian
    store.add_candidate(8, "claude-opus-5-5", "multi", "Welcome.", [])
    store.db.commit()
    return store


NAMES = [
    {"id": 1, "key": "Strings/UI|Meet", "old": "Kohtume kõrtsis.", "new": "Kohtume trahteris.", "what": "tavern"},
    {"id": 2, "key": "Strings/UI|Moved", "old": "Kõrts on lahti.", "new": "Trahter on lahti.", "what": "tavern"},
    {"id": 3, "key": "Strings/Objects|Corn_Name", "old": None, "new": "Erekorn", "what": "corn"},
    {"id": 4, "key": "Strings/UI|Take", "old": "Võta {0}.", "new": "Võta {0}t.", "what": "slot"},
    {"id": 5, "key": "Strings/UI|Give", "old": "Anna {0} isikule {1}.", "new": "Anna {1} kätte ese {0}.", "what": "order"},
    {"id": 99, "key": "Strings/UI|Missing", "old": "Puudub.", "new": "Kadunud.", "what": "missing"},
    {"id": 6, "key": "Strings/UI|Wrong", "old": "Tere, kivi.", "new": "Tere, kivi!", "what": "key"},
]
REPHRASED = [
    {"id": 7, "key": "Strings/Furniture|Pebble", "old": "Hele magav kivi.", "new": "Oranž magav kivi.", "what": "oranž"},
]


def test_aligns_reordered_codes_and_rejects_a_glued_ending():
    assert tool.placeholder_problems("Give {0} to {1}.", "Anna {1} kätte ese {0}.") == []
    assert tool.placeholder_problems("Take {0}.", "Võta {0}t.") == ["inflected:1"]
    assert "missing:1" in tool.placeholder_problems("Hello, @.", "Tere.")


def test_apply_writes_matches_skips_the_rest_and_chains_files(tmp_path):
    store = make_store(tmp_path)
    names = list(NAMES) + [
        {"id": 7, "key": "Strings/Furniture|Pebble", "old": "Hele magav Kivi.",
         "new": "Hele magav kivi.", "what": "kivi"},
    ]
    reports = tool.apply_files(store, [("apply_names.json", names), ("apply_rephrased.json", REPHRASED)])
    by_id = {it["id"]: it for it in reports[0]["applied"]}
    assert set(by_id) == {1, 3, 5, 7}
    assert choose(store, 1) == ("Kohtume trahteris.", "reviewed")
    assert store.row(1)["reviews"][-1]["reviewer"] == "owner-feedback"
    assert choose(store, 3) == ("Erekorn", "reviewed")  # old null: shipped identical to English
    assert choose(store, 5) == ("Anna {1} kätte ese {0}.", "reviewed")
    assert choose(store, 7) == ("Oranž magav kivi.", "reviewed")  # rephrased old is the names result
    assert [it["id"] for it in reports[0]["skipped_changed"]] == [2]
    assert [it["id"] for it in reports[0]["skipped_check"]] == [4]
    assert {it["id"] for it in reports[0]["skipped_other"]} == {99, 6}
    assert choose(store, 2)[0] == "Trakter on lahti."  # mismatch: not written
    assert choose(store, 4)[0] == "Võta {0}."  # check failure: not written
    assert reports[1]["applied"][0]["id"] == 7
    assert choose(store, 8)[1] == "candidate"  # identical English left alone (not in the files)


def test_old_null_does_not_match_a_real_translation(tmp_path):
    store = make_store(tmp_path)
    rows = [{"id": 1, "key": "Strings/UI|Meet", "old": None, "new": "Kohtume.", "what": "tavern"}]
    report = tool.apply_rows(store, rows)
    assert report["applied"] == [] and report["skipped_changed"][0]["id"] == 1
    assert choose(store, 1)[0] == "Kohtume kõrtsis."


def test_second_run_changes_nothing(tmp_path):
    store = make_store(tmp_path)
    names = [
        {"id": 1, "key": "Strings/UI|Meet", "old": "Kohtume kõrtsis.", "new": "Kohtume trahteris.", "what": "tavern"},
        {"id": 7, "key": "Strings/Furniture|Pebble", "old": "Hele magav Kivi.",
         "new": "Hele magav kivi.", "what": "kivi"},
    ]
    files = [("apply_names.json", names), ("apply_rephrased.json", REPHRASED)]
    first = tool.apply_files(store, files)
    assert sum(len(r["applied"]) for r in first) == 3
    second = tool.apply_files(store, files)
    assert sum(len(r["applied"]) for r in second) == 0
    assert choose(store, 7)[0] == "Oranž magav kivi."


def test_dry_run_writes_nothing_but_chains(tmp_path):
    store = make_store(tmp_path)
    n = store.db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
    names = [
        {"id": 7, "key": "Strings/Furniture|Pebble", "old": "Hele magav Kivi.",
         "new": "Hele magav kivi.", "what": "kivi"},
    ]
    reports = tool.apply_files(
        store, [("apply_names.json", names), ("apply_rephrased.json", REPHRASED)], dry=True)
    assert [it["id"] for it in reports[0]["applied"]] == [7]
    assert [it["id"] for it in reports[1]["applied"]] == [7]
    assert store.db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == n
    assert choose(store, 7)[0] == "Hele magav Kivi."


def test_main_reads_both_files(tmp_path, capsys):
    make_store(tmp_path).db.close()
    names, reph = tmp_path / "names.json", tmp_path / "reph.json"
    names.write_text(json.dumps({"rows": [
        {"id": 1, "key": "Strings/UI|Meet", "old": "Kohtume kõrtsis.", "new": "Kohtume trahteris.", "what": "tavern"},
    ]}), encoding="utf-8")
    reph.write_text(json.dumps({"rows": []}), encoding="utf-8")
    tool.main(["--db", str(tmp_path / "s.db"), "--names", str(names), "--rephrased", str(reph), "--no-backup"])
    out = capsys.readouterr().out
    assert "apply_names.json: applied 1" in out
    assert "changed 1 rows" in out


def test_a_longer_code_is_not_split():
    assert tool.placeholder_problems("Wait.#$b#Hi.", "Oota.#$b#Tere.") == []


def test_punctuation_only_difference_keeps_the_shipped_marks_and_still_edits(tmp_path):
    store = make_store(tmp_path)
    # The spelling pass already turned "..." into "…". The prepared line still has the dots.
    store.add_review(1, "edit", "Oota… kõrtsis.", reviewer="owner-feedback")
    rows = [{"id": 1, "key": "Strings/UI|Meet", "old": "Oota... kõrtsis.",
             "new": "Oota... trahteris.", "what": "tavern"}]
    # The candidate is still the original; the review above is what ships. Reset the row's text first.
    # add_review replaced the shipping text. The prepared old must be that text with dots.
    report = tool.apply_rows(store, rows)
    assert report["skipped_changed"] == [] and report["applied"][0]["id"] == 1
    assert choose(store, 1)[0] == "Oota… trahteris."
    assert tool.apply_rows(store, rows)["applied"] == []


def test_a_real_word_change_is_not_treated_as_punctuation(tmp_path):
    store = make_store(tmp_path)
    rows = [{"id": 2, "key": "Strings/UI|Moved", "old": "Kõrts on lahti.",
             "new": "Trahter on lahti.", "what": "tavern"}]
    report = tool.apply_rows(store, rows)
    assert report["applied"] == [] and report["skipped_changed"][0]["id"] == 2


def test_rephrased_old_matches_the_punctuated_names_result(tmp_path):
    store = make_store(tmp_path)
    store.add_review(7, "edit", "Hele… magav Kivi.", reviewer="owner-feedback")
    names = [{"id": 7, "key": "Strings/Furniture|Pebble", "old": "Hele... magav Kivi.",
              "new": "Hele... magav kivi.", "what": "kivi"}]
    reph = [{"id": 7, "key": "Strings/Furniture|Pebble", "old": "Hele... magav kivi.",
             "new": "Oranž... magav kivi.", "what": "oranž"}]
    reports = tool.apply_files(store, [("apply_names.json", names), ("apply_rephrased.json", reph)])
    assert [it["id"] for it in reports[0]["applied"]] == [7]
    assert [it["id"] for it in reports[1]["applied"]] == [7]
    assert choose(store, 7)[0] == "Oranž… magav kivi."
    assert sum(len(r["applied"]) for r in tool.apply_files(
        store, [("apply_names.json", names), ("apply_rephrased.json", reph)])) == 0
