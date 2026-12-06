"""The correction tools read their data through --data (kept outside the repo) and stay re-runnable."""

import importlib.util
import json
import sys
from pathlib import Path

from sdvet.build import choose
from sdvet.db import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def tool(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_store(tmp_path, rows):
    store = Store(tmp_path / "s.db")
    for asset, key, en, et in rows:
        store.upsert_string(asset, key, en, {}, grp="ui")
        store.add_candidate(store.row_id(asset, key), "claude-opus-5-5", "multi", et, [])
    store.db.close()
    return tmp_path / "s.db"


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_ui_fixes_dry_run_then_apply_then_nothing_left(tmp_path, capsys):
    ui = tool("apply_ui_fixes")
    db = make_store(tmp_path, [("Strings/UI", "Farm_Description", "Test Farm_Made up.", "Test Farm_Välja mõeldud."),
                               ("Strings/UI", "Label", "Seed", "Seeme")])
    data = write(tmp_path / "ui.json", {
        "candidates": [{"asset": "Strings/UI", "key": "Farm_Description", "text": "Testfarm_Välja mõeldud."}],
        "reviews": [{"asset": "Strings/UI", "key": "Label", "text": "Juhuseeme"}]})
    args = ["--db", str(db), "--data", str(data), "--no-backup"]
    ui.main(args + ["--dry"])
    assert "would change {'candidates': 1, 'reviews': 1}" in capsys.readouterr().out
    store = Store(db)
    assert choose(store, store.row_id("Strings/UI", "Label")) == ("Seeme", "candidate")
    ui.main(args)
    assert choose(store, store.row_id("Strings/UI", "Label")) == ("Juhuseeme", "reviewed")
    assert choose(store, store.row_id("Strings/UI", "Farm_Description"))[0] == "Testfarm_Välja mõeldud."
    ui.main(args)
    assert "changed {'candidates': 0, 'reviews': 0}" in capsys.readouterr().out.splitlines()[-1]


def test_owner_notes_2_edits_come_from_the_data_file(tmp_path, capsys):
    n2 = tool("apply_owner_notes_2")
    db = make_store(tmp_path, [("Strings/UI", "A", "Chocolate", "Šokolaad"), ("Strings/UI", "B", "Wait…", "Oota…")])
    data = write(tmp_path / "n2.json", {"edits": [{"asset": "Strings/UI", "key": "A", "replace": [["Šokolaad", "Kakao"]]}],
                                        "pending": [{"asset": "Strings/UI", "key": "B", "why": "test"}]})
    args = ["--db", str(db), "--data", str(data), "--groups", "ui", "--no-backup"]
    n2.main(args)
    out = capsys.readouterr().out
    # normalise keeps the full-mode … since issue #1 (the build makes the fallback), so B needs no punctuation fix
    assert "changed {'edit': 1}" in out and "Strings/UI|B: test" in out
    store = Store(db)
    assert choose(store, store.row_id("Strings/UI", "A")) == ("Kakao", "reviewed")
    n2.main(args)
    assert "changed nothing" in capsys.readouterr().out


def test_owner_notes_3_and_4_read_the_indented_glossary(tmp_path):
    for name in ("apply_owner_notes_3", "apply_owner_notes_4"):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps([{"en": "Sap", "et": "Vaik"}, {"en": "Bread", "et": "Sai"}], indent=2) + "\n",
                        encoding="utf-8")
        mod = tool(name)
        assert mod.update_glossary(path, [{"en": "Sap", "et": "Puumahl"}, {"en": "Bread", "et": "Sai"}]) == ["Sap"]
        assert json.loads(path.read_text(encoding="utf-8"))[0] == {"en": "Sap", "et": "Puumahl"}
        assert path.read_text(encoding="utf-8").startswith('[\n  {\n    "en"')
        assert mod.update_glossary(path, [{"en": "Sap", "et": "Puumahl"}]) == []


def test_import_batch_rules_and_edits_from_data():
    fix = tool("fix_import_batches")
    rules = fix.load_rules([{"name": "gridball", "pattern": r"\bGridball", "repl": "Ruudupall"},
                            {"name": "gridball", "pattern": r"\bgridball", "repl": "ruudupall"}])
    edits = {7: [("vana sõna", "uus sõna")]}
    row = {"id": 7, "asset": "Strings/UI", "key": "K", "en": "x", "codes": {}}
    steps = fix.fix_row(row, "Gridball ja gridball, vana sõna.", rules, edits)
    assert steps[-1][1] == "Ruudupall ja ruudupall, uus sõna."
    assert fix.fix_row(row, steps[-1][1], rules, edits) == []
