"""tools/apply_import_todo.py: settled import to-do terms applied to ui/items rows and recorded in the glossary."""

import importlib.util
import json
import sys
from pathlib import Path

from sdvet.build import choose, shipped_rows
from sdvet.db import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("apply_import_todo", ROOT / "tools" / "apply_import_todo.py")
todo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(todo)

SFC = "Strings/StringsFromCSFiles"


def make_store(tmp_path):
    store = Store(tmp_path / "s.db")
    rows = [(SFC, "SeedShop.cs.9701", "a fresh", "värske"),
            (SFC, "Utility.cs.5837", "Luau Festival", "Luau"),
            ("Strings/SpecialOrderStrings", "Pierre_Objective_1_Text",
             "Leave the turnips by the counter in Pierre's shop.", "Jäta naerid Pierre poes leti juurde.")]
    for asset, key, en, et in rows:
        store.upsert_string(asset, key, en, {}, grp="ui")
        store.add_candidate(store.row_id(asset, key), "claude-opus-5-5", "multi", et, [])
    return store


def test_edits_are_reviewed_idempotent_and_the_article_ships_empty(tmp_path):
    store = make_store(tmp_path)
    edits = {(SFC, "SeedShop.cs.9701"): "", (SFC, "Utility.cs.5837"): "Rannapidu",
             ("Strings/SpecialOrderStrings", "Pierre_Objective_1_Text"): [("Pierre poes", "Pierre'i poes")]}
    log = todo.apply(store, edits)
    assert len(log) == 3
    assert choose(store, store.row_id(SFC, "SeedShop.cs.9701")) == ("", "reviewed")
    assert store.row(store.row_id(SFC, "Utility.cs.5837"))["reviews"][-1]["reviewer"] == "import-todo"
    shipped = {r["key"]: t for r, t in shipped_rows(store, {"ui"})}
    assert shipped["SeedShop.cs.9701"] == ""
    assert shipped["Pierre_Objective_1_Text"] == "Jäta naerid Pierre'i poes leti juurde."
    assert todo.apply(store, edits) == []


def test_glossary_entries_are_replaced_or_appended_keeping_the_format(tmp_path):
    path = tmp_path / "g.json"
    path.write_text(json.dumps([{"en": "Winter Star", "et": "Winter Star"}, {"en": "Bread", "et": "Sai"}],
                               ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    done = todo.update_glossary(path, [{"en": "Winter Star", "et": "Talvetähe pidu"}, {"en": "Gridball", "et": "ruudupall"},
                                       {"en": "Bread", "et": "Sai"}])
    assert done == ["Winter Star", "Gridball"]
    data = json.loads(path.read_text(encoding="utf-8"))
    assert [e["en"] for e in data] == ["Winter Star", "Bread", "Gridball"]
    assert data[0]["et"] == "Talvetähe pidu"
    assert path.read_text(encoding="utf-8").startswith('[\n  {\n    "en"')
