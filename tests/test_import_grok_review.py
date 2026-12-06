"""tools/import_grok_review.py: Grok second-opinion suggestions become a separate candidate; only listed clear
errors are auto-applied as reviewed final text, and only on rows nobody changed or reviewed since."""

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
    4: ("Strings/Locations", "D", "The hat is on the shelf."),
}
ET = {1: "Mu müts näeb hea välja, @.", 2: "Ronisid üles mitu treppi: {0}.", 3: "Teil on nüüd aeg puhata.",
      4: "Müts on riiulil."}
GLOSSARY = [{"en": "Hat", "et": "Müts", "rejected": ["Kübar"], "reason": "invented test rule"}]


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
    rows, outs = [], []
    for rid, (asset, key, en) in ROWS.items():
        m, toks = mask(en)
        rows.append({"id": rid, "asset": asset, "key": key, "en": m, "codes": {str(t.id): t.text for t in toks}})
        outs.append({"id": rid, "et": mask(ET[rid])[0]})
    (d / "0001.json").write_text(json.dumps({"batch": "maps/0001", "rows": rows}), encoding="utf-8")
    (d / "0001.out.json").write_text(json.dumps({"batch": "maps/0001", "rows": outs}), encoding="utf-8")
    review = {"batch": "maps/0001", "reviewer": "grok-4.7", "rows": [
        {"id": 1, "severity": "error", "issue": "reversed", "suggestion": 'Su müts näeb hea välja, <x id="1"/>.'},
        {"id": 2, "severity": "minor", "issue": "stiff", "suggestion": "Ronisid treppidest üles."},  # drops {0}
        {"id": 3, "severity": "error", "issue": "formal", "suggestion": "Sul on nüüd aeg puhata."},
        {"id": 4, "severity": "error", "issue": "word", "suggestion": "Kübar on riiulil."},
    ]}
    (d / "0001.review.json").write_text(json.dumps(review), encoding="utf-8")
    return store, tmp_path / "batches"


AUTO = {1: [("Mu müts", "Su müts")],
        2: [("mitu treppi: {0}", "{0} treppi")],
        3: [("Teil", "Sul")]}


def test_suggestions_become_grok_review_candidates_with_check_problems(setup):
    store, root = setup
    recs = igr.import_reviews(store, root, ["maps"])
    assert len(recs) == 4
    cands = {rid: [c for c in store.candidates(rid) if c["engine"] == "grok-review"] for rid in ROWS}
    assert cands[1][0]["text"] == "Su müts näeb hea välja, @."
    assert cands[1][0]["problems"] == ["grok-flag:error"]
    assert "missing:1" in cands[2][0]["problems"] and "grok-flag:minor" in cands[2][0]["problems"]
    assert recs[0]["seen"] == ET[1]
    igr.import_reviews(store, root, ["maps"])
    assert len([c for c in store.candidates(1) if c["engine"] == "grok-review"]) == 1


def test_auto_apply_only_listed_clean_rows_and_never_protected(setup):
    store, root = setup
    recs = igr.import_reviews(store, root, ["maps"])
    skipped = {}
    log = igr.auto_apply(store, recs, AUTO, protected={3}, skipped=skipped)
    assert [x[0] for x in log] == [1]  # 2: suggestion fails the placeholder check; 3: protected
    assert [r for r, _ in skipped["checks"]] == [2] and [r for r, _ in skipped["protected"]] == [3]
    assert choose(store, 1) == ("Su müts näeb hea välja, @.", "reviewed")
    assert store.row(1)["reviews"][-1]["reviewer"] == "grok-review-auto"
    assert choose(store, 2)[1] == "candidate" and choose(store, 3)[1] == "candidate"
    assert igr.auto_apply(store, recs, AUTO, protected={3}) == []


def test_reviewer_saw_the_remote_copy_when_the_local_out_file_was_edited(setup):
    store, root = setup
    d = root / "maps"
    (d / "0001.remote.out.json").write_text(json.dumps({"batch": "maps/0001", "rows": [
        {"id": 1, "et": 'Mu vana müts näeb hea välja, <x id="1"/>.'}]}), encoding="utf-8")
    recs = igr.import_reviews(store, root, ["maps"])
    assert recs[0]["seen"] == "Mu vana müts näeb hea välja, @."
    assert recs[1]["seen"] is None


def test_row_changed_since_the_review_is_not_auto_applied(setup):
    store, root = setup
    store.add_review(1, "edit", "Mu müts on tore, @.", needed_edit=True, reviewer="some-import-fix")
    store.add_review(3, "edit", "Teil  on nüüd aeg puhata. ", needed_edit=True, reviewer="some-import-fix")
    recs = igr.import_reviews(store, root, ["maps"])
    skipped = {}
    log = igr.auto_apply(store, recs, AUTO, protected=set(), skipped=skipped)
    assert [r for r, _ in skipped["changed"]] == [1]
    assert [x[0] for x in log] == [3]  # a whitespace-only difference is no change
    assert choose(store, 1)[0] == "Mu müts on tore, @."


def test_person_reviewed_or_flagged_rows_are_never_auto_applied(setup):
    store, root = setup
    store.add_review(1, "flag", reviewer="owner-review")
    store.add_review(3, "accept", ET[3], reviewer="owner-feedback")
    recs = igr.import_reviews(store, root, ["maps"])
    skipped = {}
    assert igr.auto_apply(store, recs, AUTO, protected=set(), skipped=skipped) == []
    assert sorted(r for r, _ in skipped["person"]) == [1, 3]
    assert choose(store, 1)[0] == ET[1]


def test_glossary_decisions_are_not_undone(setup):
    store, root = setup
    recs = igr.import_reviews(store, root, ["maps"])
    skipped = {}
    auto = {4: [("Müts", "Kübar")]}
    assert igr.auto_apply(store, recs, auto, protected=set(), glossary=GLOSSARY, skipped=skipped) == []
    assert [r for r, _ in skipped["glossary"]] == [4]
    assert "rejected" in skipped["glossary"][0][1] and "drops approved" in skipped["glossary"][0][1]
    assert igr.glossary_conflicts(GLOSSARY, "The hat.", "Mütsi pole.", "Mütsid on siin.") == []


@pytest.mark.parametrize("new, why", [
    ("Su müts näeb hea välja, @ile.", "glued"),
    ("Su müts näeb hea välja — @.", "charset"),
    ("Su müts näeb hea välja, @’", "charset"),
    ("Su müts näeb hea välja, @ ja @.", "appears more"),
])
def test_edits_that_fail_the_hard_checks_are_not_applied(setup, new, why):
    store, root = setup
    recs = igr.import_reviews(store, root, ["maps"])
    skipped = {}
    auto = {1: [(ET[1], new)]}
    assert igr.auto_apply(store, recs, auto, protected=set(), skipped=skipped) == []
    assert [r for r, _ in skipped["checks"]] == [1]
    detail = skipped["checks"][0][1]
    assert (why == "glued" and "glued" in detail) or (why == "charset" and "character set" in detail) or \
        (why == "appears more" and "more" in detail)


def test_hard_errors_allow_characters_the_english_line_has_and_the_full_mode_set():
    class Checker:
        def problems(self, en, text):
            return [], []
    assert igr.hard_errors(Checker(), "Wait — what?", "Oota — mis?") == []
    assert igr.hard_errors(Checker(), "Wait - what?", "Oota — mis?")
    # š ž „ “ … – ship in the full mode, the build makes the fallback (issue #23)
    assert igr.hard_errors(Checker(), "Wait... a 'chic' hat?", "Oota… „šikk“ müts – žest?") == []


def test_auto_data_may_not_list_protected_register_rows(tmp_path):
    assert {2723, 14337} <= igr.PROTECTED
    path = tmp_path / "auto.json"
    path.write_text(json.dumps({"auto": [{"id": 5, "replace": [["a", "b"]]}]}), encoding="utf-8")
    assert igr.load_auto(path) == {5: [("a", "b")]}
    path.write_text(json.dumps({"auto": [{"id": 2723, "replace": [["teie", "sina"]]}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="protected"):
        igr.load_auto(path)
