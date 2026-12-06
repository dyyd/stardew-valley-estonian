import json

import pytest

from sdvet import glossary
from sdvet.batches import validate
from sdvet.db import Store
from sdvet.mask import mask
from sdvet.passes import claude_batches as cb

ENGINE = "claude-sonnet-5-5"


def seed(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "greet", en="Hi {0}, welcome!",
                    sources={"de": "Hallo {0}!", "ru": "Привет {0}!", "fr": "Salut {0} !"}, grp="ui")
    s.upsert_string("Strings/UI", "bye", en="Bye @.$h", sources={"de": "Tschüss @.$h"}, grp="ui")
    s.upsert_string("Strings/Objects", "Pebble_Name", en="Glimmer Pebble", sources={"de": "Glitzerkiesel"}, grp="items")
    s.upsert_string("Strings/Objects", "Pebble_Description", en="A Glimmer Pebble from the mine.", sources={}, grp="items")
    s.upsert_string("Characters/Dialogue/Someone", "1", en="Hey @.", sources={}, grp="dialogue")
    rid = s.row_id("Strings/UI", "greet")
    s.add_candidate(rid, "tartunlp", "eng", "Tere {0}, tere tulemast!", [])
    s.add_candidate(rid, "tartunlp", "ger", "Tere {0}!", ["codes_differ"])  # not clean: left out
    s.add_candidate(rid, "tartunlp", "rus", "Tere {0}le!", ["inflected:1"])  # not clean: left out
    s.add_candidate(rid, "translategemma", "eng", "Tere, {0}, tere tulemast!", [])
    s.add_candidate(rid, "claude-old", "multi", "ignored", [])  # other engines are not drafts
    s.add_candidate(s.row_id("Strings/Objects", "Pebble_Name"), "tartunlp", "eng", "Läikekivi", [])
    return s


def rows_of(directory, n=1):
    return json.loads((directory / f"{n:04d}.json").read_text(encoding="utf-8"))


def write_out(directory, n, rows, batch=None):
    b = rows_of(directory, n)["batch"] if batch is None else batch
    (directory / f"{n:04d}.out.json").write_text(json.dumps({"batch": b, "rows": rows}), encoding="utf-8")


# --- align / validate -----------------------------------------------------------------------------------------
def test_align_gives_foreign_codes_the_english_ids():
    _, en_tokens = mask("Take {0} to @ now")  # {0} = 1, @ = 2
    assert cb.align("Nimm @ zu {0}", en_tokens) == 'Nimm <x id="2"/> zu <x id="1"/>'
    # a code English lacks gets a fresh id; repeated codes line up in order
    _, en_tokens = mask("a#b#c")
    assert cb.align("x#y#z^", en_tokens) == 'x<x id="1"/>y<x id="2"/>z<x id="3"/>'


def test_validate_uses_real_token_kinds_from_codes():
    batch = {"batch": "b", "rows": [
        {"id": 1, "en": 'Hi<x id="1"/> <x id="2"/>', "codes": {"1": "#", "2": "@"}},
    ]}
    ok = {"batch": "b", "rows": [{"id": 1, "et": 'Tere<x id="1"/>ga <x id="2"/>'}]}
    # a letter after a structural code is fine ...
    assert validate(batch, ok) == {1: []}
    # ... after an insert it is flagged
    bad = {"batch": "b", "rows": [{"id": 1, "et": 'Tere<x id="1"/> <x id="2"/>le'}]}
    assert validate(batch, bad) == {1: ["inflected:2"]}
    # explicit tokens (from the DB) take precedence
    _, toks = mask("Hi# @")
    assert validate(batch, ok, {1: toks}) == {1: []}


def test_validate_flags_duplicates_and_bad_types():
    batch = {"batch": "b", "rows": [{"id": 1, "en": "Hi"}, {"id": 2, "en": "Yes"}]}
    out = {"batch": "b", "rows": [{"id": 1, "et": "Tere"}, {"id": 1, "et": "Tere!"}, {"id": 2, "et": 5}]}
    assert validate(batch, out) == {1: ["duplicate_output"], 2: ["bad_output"]}


# --- make -----------------------------------------------------------------------------------------------------
def test_make_writes_batches_style_and_readme(tmp_path):
    s = seed(tmp_path)
    out = tmp_path / "pilot"
    res = cb.make(s, ["ui", "items"], size=3, out_dir=out, style=cb.STYLE_GUIDE)
    assert (res["rows"], res["batches"]) == (4, 2)
    assert (out / "style.md").read_text(encoding="utf-8") == cb.STYLE_GUIDE.read_text(encoding="utf-8")
    readme = (out / "README.md").read_text(encoding="utf-8")
    assert "NNNN.out.json" in readme and "sina" in readme and "exactly once" in readme
    b1, b2 = rows_of(out, 1), rows_of(out, 2)
    assert b1["batch"] == "pilot/0001" and b2["batch"] == "pilot/0002"
    # one asset after another, file order kept; dialogue group not included
    assert [r["key"] for r in b1["rows"] + b2["rows"]] == ["greet", "bye", "Pebble_Name", "Pebble_Description"]
    assert [r["prev"] for r in b1["rows"] + b2["rows"]] == [None, "greet", None, "Pebble_Name"]


def test_row_fields_are_masked_and_drafts_clean_and_aligned(tmp_path):
    s = seed(tmp_path)
    cb.make(s, ["ui"], size=10, out_dir=tmp_path / "b", style=cb.STYLE_GUIDE)
    greet, bye = rows_of(tmp_path / "b")["rows"]
    assert greet["en"] == 'Hi <x id="1"/>, welcome!' and greet["group"] == "ui"
    assert greet["asset"] == "Strings/UI" and greet["codes"] == {"1": "{0}"}
    assert (greet["de"], greet["ru"], greet["fr"]) == ('Hallo <x id="1"/>!', 'Привет <x id="1"/>!', 'Salut <x id="1"/> !')
    assert greet["drafts"] == {"tartunlp-eng": 'Tere <x id="1"/>, tere tulemast!',
                               "translategemma-en": 'Tere, <x id="1"/>, tere tulemast!'}
    # no French / drafts available: keys absent or empty
    assert "fr" not in bye and "ru" not in bye and bye["de"] == 'Tschüss <x id="1"/>.<x id="2"/>'
    assert bye["drafts"] == {} and bye["codes"] == {"1": "@", "2": "$h"}


def test_drafts_are_realigned_to_the_english_placeholder_order(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "k", en="Give {0} to @", sources={}, grp="ui")
    s.add_candidate(s.row_id("Strings/UI", "k"), "tartunlp", "eng", "Anna @ kellele {0}", [])  # reordered
    cb.make(s, ["ui"], size=5, out_dir=tmp_path / "b", style=cb.STYLE_GUIDE)
    (row,) = rows_of(tmp_path / "b")["rows"]
    assert row["en"] == 'Give <x id="1"/> to <x id="2"/>'
    assert row["drafts"] == {"tartunlp-eng": 'Anna <x id="2"/> kellele <x id="1"/>'}


def test_glossary_hits_use_longest_match_and_skip_the_term_row_itself(tmp_path):
    s = seed(tmp_path)
    s.upsert_string("Strings/Objects", "Rubber_Name", en="Rubber Boots", sources={}, grp="items")
    s.upsert_string("Strings/Objects", "Boots_Name", en="Boots", sources={}, grp="items")
    s.upsert_string("Strings/UI", "wear", en="Wear your rubber boots, not Boots.", sources={}, grp="ui")
    s.add_candidate(s.row_id("Strings/Objects", "Rubber_Name"), "tartunlp", "eng", "Kummisaapad", [])
    glossary.build(s)
    cb.make(s, ["ui", "items"], size=50, out_dir=tmp_path / "b", style=cb.STYLE_GUIDE)
    rows = {r["key"]: r for r in rows_of(tmp_path / "b")["rows"]}
    assert [g["en"] for g in rows["wear"]["glossary"]] == ["Rubber Boots", "Boots"]
    assert rows["wear"]["glossary"][0]["et_candidates"] == ["Kummisaapad"]
    assert rows["Pebble_Description"]["glossary"] == [{"en": "Glimmer Pebble", "et_candidates": ["Läikekivi"]}]
    assert rows["Pebble_Name"]["glossary"] == []  # its own term
    assert rows["Rubber_Name"]["glossary"] == []  # "Rubber Boots" is the longest match and is its own term


def test_missing_glossary_table_is_fine(tmp_path):
    s = seed(tmp_path)
    cb.make(s, ["ui"], size=5, out_dir=tmp_path / "b", style=cb.STYLE_GUIDE)
    assert all(r["glossary"] == [] for r in rows_of(tmp_path / "b")["rows"])


def test_sample_is_fixed_by_seed_and_keeps_file_order(tmp_path):
    s = Store(tmp_path / "s.db")
    for i in range(30):
        s.upsert_string("Strings/UI", f"k{i:02d}", en=f"Line {i}", sources={}, grp="ui")
    keys = []
    for name, seed_ in (("a", 5), ("b", 5), ("c", 6)):
        cb.make(s, ["ui"], size=4, out_dir=tmp_path / name, sample=8, seed=seed_, style=cb.STYLE_GUIDE)
        keys.append([r["key"] for n in (1, 2) for r in rows_of(tmp_path / name, n)["rows"]])
    assert keys[0] == keys[1] != keys[2]
    assert len(keys[0]) == 8 and keys[0] == sorted(keys[0])
    # prev still points at the previous row of the asset, not at the previous sampled row
    row = rows_of(tmp_path / "a")["rows"][1]
    assert row["prev"] == f"k{int(row['key'][1:]) - 1:02d}"


def test_make_skips_event_scripts_and_done_rows_and_refuses_to_overwrite(tmp_path):
    s = seed(tmp_path)
    s.upsert_string("Strings/UI", "script", en="a/b/c/d/e/f/g speak X \"Hi\"/end", sources={}, grp="ui")
    s.add_candidate(s.row_id("Strings/UI", "bye"), ENGINE, "multi", "Nägemist", [])
    res = cb.make(s, ["ui"], size=10, out_dir=tmp_path / "b", skip_engine=ENGINE, style=cb.STYLE_GUIDE)
    assert (res["rows"], res["skipped_script"], res["skipped_done"]) == (1, 1, 1)
    assert [r["key"] for r in rows_of(tmp_path / "b")["rows"]] == ["greet"]
    with pytest.raises(FileExistsError):
        cb.make(s, ["ui"], size=10, out_dir=tmp_path / "b", style=cb.STYLE_GUIDE)
    cb.make(s, ["ui"], size=10, out_dir=tmp_path / "b", style=cb.STYLE_GUIDE, force=True)


# --- import / status ------------------------------------------------------------------------------------------
def make_pilot(s, tmp_path):
    out = tmp_path / "pilot"
    cb.make(s, ["ui", "items"], size=3, out_dir=out, style=cb.STYLE_GUIDE)
    return out


def ids(directory, n):
    return {r["key"]: r["id"] for r in rows_of(directory, n)["rows"]}


def test_import_stores_unmasked_candidates_with_problems(tmp_path):
    s = seed(tmp_path)
    out = make_pilot(s, tmp_path)
    i = ids(out, 1)
    write_out(out, 1, [
        {"id": i["greet"], "et": 'Tere, <x id="1"/>, tere tulemast!', "note": "ok?"},
        {"id": i["bye"], "et": 'Nägemist, <x id="1"/>le.'},  # $h missing, @ inflected
        {"id": i["Pebble_Name"], "et": "Läikekivi"},
    ])
    res = cb.import_dir(s, out, ENGINE)
    assert (res["batches"], res["imported_files"], res["without_out"]) == (2, 1, 1)
    assert (res["rows_stored"], res["clean_rows"], res["rows_with_problems"]) == (3, 2, 1)
    assert res["problems"] == {"missing": 1, "inflected": 1}
    assert res["notes"] == [("Strings/UI|greet", 'Tere, {0}, tere tulemast!', "ok?")]
    (c,) = [c for c in s.candidates(i["greet"]) if c["engine"] == ENGINE]
    assert (c["source"], c["text"], c["problems"]) == ("multi", "Tere, {0}, tere tulemast!", [])
    (c,) = [c for c in s.candidates(i["bye"]) if c["engine"] == ENGINE]
    assert c["text"] == "Nägemist, @le." and sorted(c["problems"]) == ["inflected:1", "missing:2"]


def test_import_checks_kinds_from_the_database_not_the_batch_file(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "k", en="Hi#@", sources={}, grp="ui")
    cb.make(s, ["ui"], size=5, out_dir=tmp_path / "b", style=cb.STYLE_GUIDE)
    batch = rows_of(tmp_path / "b")
    batch["rows"][0].pop("codes")  # batch file without codes: everything counts as an insert
    (tmp_path / "b" / "0001.json").write_text(json.dumps(batch), encoding="utf-8")
    write_out(tmp_path / "b", 1, [{"id": batch["rows"][0]["id"], "et": 'Tere<x id="1"/>ga<x id="2"/>'}])
    res = cb.import_dir(s, tmp_path / "b", ENGINE)
    assert res["clean_rows"] == 1  # '#' is structural in the DB's tokens: a letter may follow it


def test_import_is_idempotent_and_replaces_changed_text(tmp_path):
    s = seed(tmp_path)
    out = make_pilot(s, tmp_path)
    rid = ids(out, 1)["greet"]
    write_out(out, 1, [{"id": rid, "et": 'Tere <x id="1"/>!'}])
    cb.import_dir(s, out, ENGINE)
    cid = [c["id"] for c in s.candidates(rid) if c["engine"] == ENGINE][0]
    s.set_score(rid, "agreement", 0.7, candidate_id=cid)
    cb.import_dir(s, out, ENGINE)
    mine = [c for c in s.candidates(rid) if c["engine"] == ENGINE]
    assert len(mine) == 1 and mine[0]["id"] == cid
    assert s.row(rid)["candidates"][-1]["scores"] == {"agreement": 0.7}  # unchanged text keeps its scores
    # a corrected out file replaces the candidate, and drops the stale score
    write_out(out, 1, [{"id": rid, "et": 'Tervist, <x id="1"/>!'}])
    cb.import_dir(s, out, ENGINE)
    mine = [c for c in s.candidates(rid) if c["engine"] == ENGINE]
    assert [c["text"] for c in mine] == ["Tervist, {0}!"]
    assert s._scores(rid, cid) == {}
    # other engines' candidates are untouched
    assert len([c for c in s.candidates(rid) if c["engine"] != ENGINE]) == 5


def test_import_skips_missing_rows_stale_rows_and_wrong_batches(tmp_path):
    s = seed(tmp_path)
    out = make_pilot(s, tmp_path)
    i = ids(out, 1)
    write_out(out, 1, [{"id": i["greet"], "et": 'Tere <x id="1"/>!'}, {"id": 999999, "et": "x"}])
    s.upsert_string("Strings/UI", "bye", en="Goodbye @.$h", sources={}, grp="ui")  # English changed after make
    write_out(out, 2, [{"id": ids(out, 2)["Pebble_Description"], "et": "Kivi"}], batch="other/0002")
    res = cb.import_dir(s, out, ENGINE)
    assert (res["rows_stored"], res["no_output_rows"], res["stale_rows"], res["unknown_rows"]) == (1, 1, 1, 1)
    assert res["wrong_batch_files"] == 1 and res["imported_files"] == 1
    assert [c for c in s.candidates(i["Pebble_Name"]) if c["engine"] == ENGINE] == []


def test_import_survives_unreadable_out_files(tmp_path):
    s = seed(tmp_path)
    out = make_pilot(s, tmp_path)
    (out / "0001.out.json").write_text("{not json", encoding="utf-8")
    res = cb.import_dir(s, out, ENGINE)
    assert res["bad_out_files"] == 1 and res["rows_stored"] == 0


def test_status_counts_batches_and_problems(tmp_path):
    s = seed(tmp_path)
    out = make_pilot(s, tmp_path)
    assert cb.status_dir(out)["without_out"] == 2
    i = ids(out, 1)
    write_out(out, 1, [{"id": i["greet"], "et": 'Tere <x id="1"/>!'}, {"id": i["bye"], "et": "Nägemist."}])
    res = cb.status_dir(out)
    assert (res["batches"], res["rows"], res["with_out"], res["without_out"]) == (2, 4, 1, 1)
    assert (res["rows_clean"], res["rows_with_problems"]) == (1, 2)  # Pebble_Name has no output
    assert res["problems"] == {"missing": 2, "no_output": 1}


def test_cli_make_import_status(tmp_path, capsys):
    s = seed(tmp_path)
    db = str(tmp_path / "s.db")
    out = tmp_path / "cli"
    cb.main(["make", "--db", db, "--groups", "ui,items", "--size", "40", "--out", str(out), "--sample", "3", "--seed", "1"])
    assert "3 rows -> 1 batches" in capsys.readouterr().out
    rows = rows_of(out)["rows"]
    write_out(out, 1, [{"id": r["id"], "et": "Eesti " + r["en"]} for r in rows])
    cb.main(["status", "--dir", str(out)])
    assert "1 with out file, 0 without" in capsys.readouterr().out
    cb.main(["import", "--db", db, "--dir", str(out), "--engine", ENGINE])
    assert "1/1 batches imported" in capsys.readouterr().out
    for r in rows:
        assert any(c["engine"] == ENGINE for c in s.candidates(r["id"]))
    with pytest.raises(SystemExit):
        cb.main(["make", "--db", db, "--groups", "ui", "--out", str(out)])  # would overwrite
