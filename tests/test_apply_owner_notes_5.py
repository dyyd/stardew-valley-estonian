"""tools/apply_owner_notes_5.py: Tiigerlimukas and Jamss in every inflected form, and the bundle frame."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from sdvet.build import choose
from sdvet.db import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("apply_owner_notes_5", ROOT / "tools" / "apply_owner_notes_5.py")
notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(notes)


@pytest.mark.parametrize("old, new", [
    ("Tiigrilimuka muna", "Tiigerlimuka muna"),
    ("Tiigrilimukate salu", "Tiigerlimukate salu"),
    ("Seal on tiigrilimukaid.", "Seal on tiigerlimukaid."),
    ("Tiigerlimukas", "Tiigerlimukas"),
    ("Glasuuritud bataat", "Glasuuritud jamss"),
    ("Bataat", "Jamss"),
    ("bataadi aeg", "jamsi aeg"),
    ("küpset bataati", "küpset jamssi"),
    ("need bataadid", "need jamsid"),
    ("kolm bataate", "kolm jamsse"),
    ("bataatide hind", "jamsside hind"),
    ("bataatidega", "jamssidega"),
    ("bataadiga", "jamsiga"),
    ("bataadisse", "jamsisse"),
    ("Bataadiseemned", "Jamsiseemned"),
    ("glasuuritud bataadid", "glasuuritud jamsid"),
    ("Lumejamss ja jamsi aeg", "Lumejamss ja jamsi aeg"),
])
def test_retext_inflects_like_the_owner_terms(old, new):
    assert notes.retext(old) == new


def make_store(tmp_path):
    store = Store(tmp_path / "s.db")
    rows = [("Strings/Objects", "GlazedYams_Name", "Glazed Yams", "Glasuuritud bataat", "items"),
            ("Strings/Objects", "TigerSlimeEgg_Name", "Tiger Slime Egg", "Tiigrilimuka muna", "items"),
            ("Data/TV/CookingChannel", "11#f1", "Yams today: one ripe yam and two more.",
             "Täna bataat! Võta üks küpne bataat ja kaks bataati.", "mail"),
            ("Strings/Objects", "Yam_Name", "Yam", "Jamss", "items"),
            ("Strings/UI", "JunimoNote_BundleName", "{0} Bundle", "Pakk: {0}", "ui")]
    for asset, key, en, et, grp in rows:
        store.upsert_string(asset, key, en, {}, grp=grp)
        store.add_candidate(store.row_id(asset, key), "claude-opus-5-5", "multi", et, [])
    return store


def test_rule_rows_are_reviewed_by_the_owner_and_idempotent(tmp_path):
    store = make_store(tmp_path)
    log = notes.apply(store, edits={})
    assert {(r[1], r[4]) for r in log} == {
        ("Strings/Objects|GlazedYams_Name", "Glasuuritud jamss"),
        ("Strings/Objects|TigerSlimeEgg_Name", "Tiigerlimuka muna"),
        ("Data/TV/CookingChannel|11#f1", "Täna jamss! Võta üks küpne jamss ja kaks jamssi.")}
    rid = store.row_id("Strings/Objects", "GlazedYams_Name")
    assert log[[r[1] for r in log].index("Strings/Objects|GlazedYams_Name")][0] == rid
    assert choose(store, rid) == ("Glasuuritud jamss", "reviewed")
    assert store.row(rid)["reviews"][-1]["reviewer"] == "owner-feedback"
    assert notes.apply(store, edits={}) == []
    assert notes.leftovers(store) == []


def test_bundle_frame_is_an_import_todo_review(tmp_path):
    store = make_store(tmp_path)
    log = notes.apply(store, edits={("Strings/UI", "JunimoNote_BundleName"): "{0} pakk"}, rules=False)
    assert [(r[1], r[4], r[5]) for r in log] == [("Strings/UI|JunimoNote_BundleName", "{0} pakk", "import-todo")]
    rid = store.row_id("Strings/UI", "JunimoNote_BundleName")
    assert store.row(rid)["reviews"][-1]["reviewer"] == "import-todo"


GLOSSARY = [{"en": "Tiger Slime", "et": "Tiigerlimukas", "rejected": ["Tiigrilimukas"]},
            {"en": "Yam", "et": "Jamss", "rejected": ["Bataat"]}]


def test_glossary_entries_replace_the_old_terms(tmp_path):
    path = tmp_path / "g.json"
    path.write_text(json.dumps([{"en": "Tiger Slime", "et": "Tiigrilimukas"}], ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    done = notes.update_glossary(path, GLOSSARY)
    data = {e["en"]: e for e in json.loads(path.read_text(encoding="utf-8"))}
    assert "Tiger Slime" in done and data["Tiger Slime"]["et"] == "Tiigerlimukas"
    assert data["Yam"]["et"] == "Jamss" and "Bataat" in data["Yam"]["rejected"]
    assert notes.update_glossary(path, GLOSSARY) == []


def test_main_reads_edits_and_glossary_from_the_data_file(tmp_path):
    store = make_store(tmp_path)
    store.db.close()
    data, gloss = tmp_path / "notes5.json", tmp_path / "g.json"
    data.write_text(json.dumps({"edits": [{"asset": "Strings/UI", "key": "JunimoNote_BundleName", "text": "{0} pakk"}],
                                "glossary": GLOSSARY}), encoding="utf-8")
    gloss.write_text("[]\n", encoding="utf-8")
    args = ["--db", str(tmp_path / "s.db"), "--data", str(data), "--glossary", str(gloss), "--repo-glossary", "",
            "--no-backup"]
    notes.main(args)
    store = Store(tmp_path / "s.db")
    assert choose(store, store.row_id("Strings/UI", "JunimoNote_BundleName")) == ("{0} pakk", "reviewed")
    assert [e["en"] for e in json.loads(gloss.read_text(encoding="utf-8"))] == ["Tiger Slime", "Yam"]
    assert notes.apply(store, {("Strings/UI", "JunimoNote_BundleName"): "{0} pakk"}) == []


def test_main_says_where_missing_data_lives(tmp_path):
    with pytest.raises(ValueError, match="outside the repo"):
        notes.main(["--db", str(tmp_path / "s.db"), "--data", str(tmp_path / "none.json"), "--no-backup"])
