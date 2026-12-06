"""tools/import_grok_review.py: Grok second-opinion suggestions become a separate candidate; only listed clear
errors are auto-applied as reviewed final text."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from sdvet.build import choose
from sdvet.db import Store
from sdvet.mask import mask

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("import_grok_review", ROOT / "tools" / "import_grok_review.py")
igr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(igr)

ROWS = {
    1: ("Strings/Locations", "A", "Your hat looks great, @."),
    2: ("Strings/Locations", "B", "You climbed {0} stairs."),
    3: ("Strings/StringsFromMaps", "C", "You two should rest now."),
}
ET = {1: "Mu müts näeb hea välja, @.", 2: "Ronisid üles mitu treppi: {0}.", 3: "Teil on nüüd aeg puhata."}


@pytest.fixture
def setup(tmp_path):
    store = Store(tmp_path / "s.db")
    for rid, (asset, key, en) in ROWS.items():
        store.db.execute("INSERT INTO strings (id, asset, key, en, en_hash, grp) VALUES (?,?,?,?,?,?)",
                         (rid, asset, key, en, "h", "maps"))
        store.add_candidate(rid, "claude-opus-5-5", "multi", ET[rid], [])
    store.db.commit()
    d = tmp_path / "batches" / "maps"
    d.mkdir(parents=True)
    rows = []
    for rid, (asset, key, en) in ROWS.items():
        m, toks = mask(en)
        rows.append({"id": rid, "asset": asset, "key": key, "en": m, "codes": {str(t.id): t.text for t in toks}})
    (d / "0001.json").write_text(json.dumps({"batch": "maps/0001", "rows": rows}), encoding="utf-8")
    (d / "0001.out.json").write_text(json.dumps({"batch": "maps/0001", "rows": []}), encoding="utf-8")
    review = {"batch": "maps/0001", "reviewer": "grok-4.7", "rows": [
        {"id": 1, "severity": "error", "issue": "reversed", "suggestion": 'Su müts näeb hea välja, <x id="1"/>.'},
        {"id": 2, "severity": "minor", "issue": "stiff", "suggestion": "Ronisid treppidest üles."},  # drops {0}
        {"id": 3, "severity": "error", "issue": "formal", "suggestion": "Sul on nüüd aeg puhata."},
    ]}
    (d / "0001.review.json").write_text(json.dumps(review), encoding="utf-8")
    return store, tmp_path / "batches"


AUTO = {1: [("Mu müts", "Su müts")],
        2: [("mitu treppi: {0}", "{0} treppi")],
        3: [("Teil", "Sul")]}


def test_suggestions_become_grok_review_candidates_with_check_problems(setup):
    store, root = setup
    recs = igr.import_reviews(store, root, ["maps"])
    assert len(recs) == 3
    cands = {rid: [c for c in store.candidates(rid) if c["engine"] == "grok-review"] for rid in ROWS}
    assert cands[1][0]["text"] == "Su müts näeb hea välja, @."
    assert cands[1][0]["problems"] == ["grok-flag:error"]
    assert "missing:1" in cands[2][0]["problems"] and "grok-flag:minor" in cands[2][0]["problems"]
    igr.import_reviews(store, root, ["maps"])
    assert len([c for c in store.candidates(1) if c["engine"] == "grok-review"]) == 1


def test_auto_apply_only_listed_clean_rows_and_never_protected(setup):
    store, root = setup
    recs = igr.import_reviews(store, root, ["maps"])
    log = igr.auto_apply(store, recs, AUTO, protected={3})
    assert [x[0] for x in log] == [1]  # 2: suggestion fails the placeholder check; 3: protected
    assert choose(store, 1) == ("Su müts näeb hea välja, @.", "reviewed")
    assert store.row(1)["reviews"][-1]["reviewer"] == "grok-review-auto"
    assert choose(store, 2)[1] == "candidate" and choose(store, 3)[1] == "candidate"
    assert igr.auto_apply(store, recs, AUTO, protected={3}) == []


def test_auto_data_may_not_list_protected_register_rows(tmp_path):
    assert {2723, 14337} <= igr.PROTECTED
    path = tmp_path / "auto.json"
    path.write_text(json.dumps({"auto": [{"id": 5, "replace": [["a", "b"]]}]}), encoding="utf-8")
    assert igr.load_auto(path) == {5: [("a", "b")]}
    path.write_text(json.dumps({"auto": [{"id": 2723, "replace": [["teie", "sina"]]}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="protected"):
        igr.load_auto(path)
