"""tools/apply_owner_notes_6.py: a Community Center bundle is "pakk", never "kimp"; real bouquets stay."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from sdvet.build import choose
from sdvet.db import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("apply_owner_notes_6", ROOT / "tools" / "apply_owner_notes_6.py")
notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(notes)

ROWS = [("Strings/Locations", "Done1", "Two more bundles to go!", "Veel kaks kimpu jäänud!", "maps"),
        ("Strings/Locations", "Done2", "One bundle {0}.", "Üks kimp {0}.", "maps"),
        ("Strings/Objects", "Flowers_Name", "Flowers", "Lillekimp", "items"),
        ("Data/mail", "letter", "A bunch of herbs, please.", "Palun üks kimbuke ürte.", "mail")]
EDITS = [{"asset": "Strings/Locations", "key": "Done1", "replace": [["kimpu", "pakki"]]},
         {"asset": "Strings/Locations", "key": "Done2", "replace": [["kimp", "pakk"]]}]
KEEP = [{"asset": "Strings/Objects", "key": "Flowers_Name"}]
GLOSSARY = [{"en": "Bundle", "et": "pakk", "rejected": ["kimp"], "reason": "test"}]


def make_store(tmp_path):
    store = Store(tmp_path / "s.db")
    for asset, key, en, et, grp in ROWS:
        store.upsert_string(asset, key, en, {}, grp=grp)
        store.add_candidate(store.row_id(asset, key), "claude-opus-5-5", "multi", et, [])
    return store


def test_bundle_rows_become_pakk_reviewed_by_the_owner_and_idempotent(tmp_path):
    store = make_store(tmp_path)
    log = notes.apply(store, notes.corrections.key_edits(EDITS))
    assert [(r[1], r[3], r[4], r[5]) for r in log] == [
        ("Strings/Locations|Done1", "Veel kaks kimpu jäänud!", "Veel kaks pakki jäänud!", "owner-feedback"),
        ("Strings/Locations|Done2", "Üks kimp {0}.", "Üks pakk {0}.", "owner-feedback")]
    rid = store.row_id("Strings/Locations", "Done2")
    assert choose(store, rid) == ("Üks pakk {0}.", "reviewed")
    assert store.row(rid)["reviews"][-1]["reviewer"] == "owner-feedback"
    assert notes.apply(store, notes.corrections.key_edits(EDITS)) == []


def test_bouquets_are_left_alone(tmp_path):
    store = make_store(tmp_path)
    notes.apply(store, notes.corrections.key_edits(EDITS))
    assert choose(store, store.row_id("Strings/Objects", "Flowers_Name")) == ("Lillekimp", "candidate")


def test_unchecked_lists_kimp_rows_that_are_neither_edited_nor_kept(tmp_path):
    store = make_store(tmp_path)
    left = notes.unchecked(store, notes.corrections.key_edits(EDITS), notes.keys(KEEP))
    assert [x.split(" ", 1)[1].split(":")[0] for x in left] == ["Data/mail|letter"]


def test_an_edit_whose_old_text_is_gone_is_an_error(tmp_path):
    store = make_store(tmp_path)
    bad = notes.corrections.key_edits([{"asset": "Strings/Objects", "key": "Flowers_Name", "replace": [["kimbud", "pakid"]]}])
    with pytest.raises(notes.EditError):
        notes.apply(store, bad)


def test_main_reads_the_data_file_and_updates_the_glossary(tmp_path):
    make_store(tmp_path).db.close()
    data, gloss, log = tmp_path / "notes6.json", tmp_path / "g.json", tmp_path / "log.tsv"
    data.write_text(json.dumps({"edits": EDITS, "keep": KEEP, "glossary": GLOSSARY}), encoding="utf-8")
    gloss.write_text("[]\n", encoding="utf-8")
    notes.main(["--db", str(tmp_path / "s.db"), "--data", str(data), "--glossary", str(gloss), "--repo-glossary", "",
                "--no-backup", "--log", str(log)])
    store = Store(tmp_path / "s.db")
    assert choose(store, store.row_id("Strings/Locations", "Done1"))[1] == "reviewed"
    assert json.loads(gloss.read_text(encoding="utf-8"))[0]["et"] == "pakk"
    assert log.read_text(encoding="utf-8").count("\n") == 3


def test_main_says_where_missing_data_lives(tmp_path):
    with pytest.raises(ValueError, match="outside the repo"):
        notes.main(["--db", str(tmp_path / "s.db"), "--data", str(tmp_path / "none.json"), "--no-backup"])
