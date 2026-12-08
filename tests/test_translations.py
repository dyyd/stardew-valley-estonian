"""Committed translations (issue #64): export, validation, import into a fresh database, stale rows, the DB dump and
restore, and the game update check. Synthetic game files only."""

import json
import sqlite3

import pytest

from sdvet import build, dbdump, export_translations, translations, update_check
from sdvet.db import Store
from sdvet.extract import extract
from sdvet.review.api import Review
from test_build import fake_assets, write

SCRIPT = 'none/-1000 -1000/farmer 5 7 0/speak Abigail "Hello there, friend."/end dialogue Abigail "Bye now!"'


def game(root, ui_extra=None):
    write(root, "Strings/UI", {"A": "Apple", "B": "Banana", "C": "Cherry", "D": "Date", "E": "Elder", **(ui_extra or {})})
    write(root, "Strings/UI.de-DE", {"A": "Apfel", "B": "Banane", "C": "Kirsche", "D": "Dattel", "E": "Holunder"})
    write(root, "Data/Boots", {"504": "Sneakers/Flimsy shoes for runners./50/1/0/0/Sneakers"})
    write(root, "Data/Boots.de-DE", {"504": "Turnschuhe/Leichte Schuhe zum Laufen./50/1/0/0/Turnschuhe"})
    write(root, "Data/Events/Town", {"100/f Abigail 500": SCRIPT})


def translated(tmp_path):
    """A game, a database with every kind of decision, and the pack built from it."""
    content = tmp_path / "content"
    game(content)
    store = Store(tmp_path / "live.db")
    extract(content, store)
    rid = lambda a, k: store.row_id(a, k)  # noqa: E731
    cand = lambda a, k, t, p=(): store.replace_candidate(rid(a, k), build.ENGINE, "multi", t, list(p))  # noqa: E731
    cand("Strings/UI", "A", "Õun")
    store.add_review(rid("Strings/UI", "A"), "edit", "Õunake", reviewer="owner-review")
    store.add_review(rid("Strings/UI", "A"), "edit", "Masina õun", reviewer="grok-review-auto")  # person wins
    cand("Strings/UI", "B", "Banaan")
    store.add_review(rid("Strings/UI", "B"), "flag", "kontrolli", reviewer="owner-review")  # flag: still ships
    cand("Strings/UI", "C", "Kirss", ["length"])  # not shipped: problems
    store.replace_candidate(rid("Strings/UI", "D"), "tartunlp", "eng", "Dattel", [])  # not shipped: other engine
    cand("Strings/UI", "E", "Elder")  # identical to the English: not shipped
    store.replace_candidate(rid("Strings/UI", "E"), "tartunlp", "eng", "Elder", [])
    cand("Data/Boots", "504#f1", "Kerged jooksukingad.")
    cand("Data/Boots", "504#f6", "Tossud")
    store.add_review(rid("Data/Boots", "504#f6"), "accept", "Tossud", reviewer="owner-feedback")
    cand("Data/Events/Town", "100\\/f Abigail 500#q0", "Tere, sõber.")
    store.add_review(rid("Data/Events/Town", "100\\/f Abigail 500#q1"), "edit", "Head aega!", reviewer=None)
    store.set_score(rid("Strings/UI", "B"), "cometkiwi", 0.8)
    return content, store


def build_pack(tmp_path, db, content, name):
    assets, images = fake_assets(tmp_path)
    out = tmp_path / name
    build.main(["--groups", "ui,items,events", "--out", str(out), "--db", str(db), "--content", str(content),
                "--assets", str(assets), "--images", str(images), "--glyphs", str(tmp_path / "no-glyphs")])
    return {p.relative_to(out).as_posix(): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


def test_export_rows_sources_and_hashes(tmp_path):
    content, store = translated(tmp_path)
    data = translations.collect(store)
    ui = data["Strings/UI"]
    assert ui["rows"] == {
        "A": {"et": "Õunake", "source": "owner-review", "en_hash": store.row(store.row_id("Strings/UI", "A"))["en_hash"]},
        "B": {"et": "Banaan", "source": "claude-opus-5-5", "en_hash": ui["rows"]["B"]["en_hash"]},
    }
    assert set(ui["untranslated"]) == {"C", "D", "E"}
    assert data["Data/Boots"]["rows"]["504#f6"]["source"] == "owner-feedback"
    assert data["Data/Events/Town"]["rows"]["100\\/f Abigail 500#q1"]["source"] == "owner-review"  # NULL = a person
    # nothing of the game's text: no English line, no German line anywhere in the files
    translations.write(tmp_path / "export", data)
    blob = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "export").rglob("*.json"))
    for line in ("Apple", "Banana", "Cherry", "Apfel", "Flimsy shoes", "Leichte Schuhe", "Hello there", "Bye now"):
        assert line not in blob
    assert translations.validate(tmp_path / "export") == []


def test_natural_order_and_canonical_files(tmp_path):
    rows = {f"k#q{i}": {"et": "x", "source": "claude-opus-5-5", "en_hash": "0" * 16} for i in (10, 2, 1)}
    d = translations.file_data("Strings/X", rows, {})
    assert list(d["rows"]) == ["k#q1", "k#q2", "k#q10"]
    out = tmp_path / "e"
    assert translations.write(out, {"Strings/X": d}) == (1, 0)
    assert translations.write(out, {"Strings/X": d}) == (0, 0)  # unchanged: not rewritten
    assert translations.write(out, {}) == (0, 1)  # asset gone: file removed
    assert not (out / "text").exists() or not any((out / "text").rglob("*.json"))


@pytest.mark.parametrize("mutate, expect", [
    (lambda d: d["rows"]["A"].update(en="Apple"), "fields must be exactly"),
    (lambda d: d["rows"]["A"].update(en_hash="xyz"), "en_hash must be 16 hex digits"),
    (lambda d: d["rows"]["A"].update(source="Owner Review"), "bad source"),
    (lambda d: d["rows"]["A"].update(et="<x id=\"1\"/>"), "placeholder"),
    (lambda d: d.update(english={}), "top-level fields"),
    (lambda d: d["untranslated"].update(A="0" * 16), "both in rows and untranslated"),
    (lambda d: d.update(asset="Strings/Other"), "does not match the file path"),
])
def test_validate_rejects_extra_fields_and_bad_values(tmp_path, mutate, expect):
    out = tmp_path / "e"
    d = translations.file_data("Strings/UI", {"A": {"et": "Õun", "source": "owner-review", "en_hash": "a" * 16}}, {})
    translations.write(out, {"Strings/UI": d})
    assert translations.validate(out) == []
    mutate(d)
    (out / "text" / "Strings" / "UI.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    errs = translations.validate(out)
    assert errs and any(expect in e for e in errs), errs


def test_validate_rejects_unsorted_and_unexpected_files(tmp_path):
    out = tmp_path / "e"
    rows = {k: {"et": "x", "source": "owner-review", "en_hash": "a" * 16} for k in ("B", "A")}
    path = out / "text" / "Strings" / "UI.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"asset": "Strings/UI", "rows": rows, "untranslated": {}}, indent=2) + "\n")
    assert any("canonical" in e for e in translations.validate(out))
    (out / "notes.txt").write_text("x")
    assert any("unexpected file" in e for e in translations.validate(out))


def test_check_cli(tmp_path, capsys):
    out = tmp_path / "e"
    d = translations.file_data("Strings/UI", {"A": {"et": "Õun", "source": "owner-review", "en_hash": "a" * 16}}, {})
    translations.write(out, {"Strings/UI": d})
    export_translations.main(["--check", "--out", str(out)])
    assert "export OK: 1 asset files" in capsys.readouterr().out


def test_committed_export_is_well_formed():
    """The export in the repo (CI: no database or game files needed)."""
    if not (translations.EXPORT_DIR / translations.TEXT).exists():
        pytest.skip("no committed export")
    assert translations.validate(translations.EXPORT_DIR) == []


def test_fresh_extract_plus_import_builds_the_same_pack(tmp_path):
    content, store = translated(tmp_path)
    pack_a = build_pack(tmp_path, tmp_path / "live.db", content, "packA")
    translations.write(tmp_path / "export", translations.collect(store))
    fresh = Store(tmp_path / "fresh.db")
    extract(content, fresh)
    rep = translations.import_export(fresh, translations.load(tmp_path / "export"))
    assert rep.stale == [] and rep.missing == [] and rep.new == []
    assert rep.imported == {"claude-opus-5-5": 3, "owner-review": 2, "owner-feedback": 1}
    pack_b = build_pack(tmp_path, tmp_path / "fresh.db", content, "packB")
    assert pack_a == pack_b
    again = translations.import_export(fresh, translations.load(tmp_path / "export"))
    assert sum(again.imported.values()) == 0 and again.unchanged == 6  # idempotent


def test_changed_english_imports_as_stale_and_is_not_shipped(tmp_path):
    content, store = translated(tmp_path)
    translations.write(tmp_path / "export", translations.collect(store))
    new_game = tmp_path / "new"
    game(new_game, {"F": "Fig"})
    data = json.loads((new_game / "Strings" / "UI.json").read_text(encoding="utf-8"))
    data["B"] = "Bananas"  # the English of a shipped row changed
    del data["A"]  # a shipped row went away
    write(new_game, "Strings/UI", data)
    fresh = Store(tmp_path / "fresh.db")
    extract(new_game, fresh)
    rep = translations.import_export(fresh, translations.load(tmp_path / "export"))
    assert rep.stale == [("Strings/UI", "B", "claude-opus-5-5")]
    assert rep.missing == [("Strings/UI", "A")]
    assert rep.new == [("Strings/UI", "F")]
    sid = fresh.row_id("Strings/UI", "B")
    assert build.choose(fresh, sid) == (None, "no candidate")  # never shipped silently
    assert fresh.candidates(sid)[0]["engine"] == translations.STALE_ENGINE  # nor dropped
    review = Review(fresh)
    assert [r["key"] for r in review.list(stale=1)["rows"]] == ["B"]
    assert review.list(stale=1)["rows"][0]["stale"]
    assert "`Strings/UI` `B` (was claude-opus-5-5)" in rep.markdown()
    fresh.add_review(sid, "edit", "Banaanid", reviewer="owner-review")  # a person settles it
    assert review.list(stale=1)["rows"] == []


def test_image_decisions_keep_only_the_estonian():
    dec = {"_doc": "...", "decisions": {
        "LooseSprites/Billboard@82,31,173,27": {"label": "Help Wanted", "text": "Otsitakse abilist",
                                                "action": "translate", "note": "quotes Help Wanted", "decided": "2026-12-06"},
        "LooseSprites/Cursors@1,2,3,4": {"label": "NEW", "text": None, "action": "keep", "decided": "2026-12-06"},
        "Some row label": {"text": "x", "action": "translate"},
    }}
    out = translations.image_data(dec)
    assert out == {"areas": {
        "LooseSprites/Billboard@82,31,173,27": {"action": "translate", "et": "Otsitakse abilist",
                                                "source": "owner-decision", "decided": "2026-12-06"},
        "LooseSprites/Cursors@1,2,3,4": {"action": "keep", "source": "owner-decision", "decided": "2026-12-06"},
    }}
    assert "Help Wanted" not in json.dumps(out)


# --- DB dump and restore ---------------------------------------------------------------------------------------


def test_dump_strips_game_text_and_restore_rebuilds_the_database(tmp_path):
    content, store = translated(tmp_path)
    sid_d = store.row_id("Strings/UI", "D")
    sid_ev = store.row_id("Data/Events/Town", "100\\/f Abigail 500#q0")
    # a draft that is the German line, and one that echoes the English sentence
    store.replace_candidate(sid_d, "translategemma", "ger", "Dattel", [])
    store.replace_candidate(sid_ev, "translategemma", "eng", "Hello there, friend. (Tere, sõber.)", [])
    store.db.executescript("""
        CREATE TABLE IF NOT EXISTS glossary (id INTEGER PRIMARY KEY, term_en TEXT NOT NULL, asset TEXT NOT NULL,
            key TEXT NOT NULL, de TEXT, ru TEXT, et_candidates TEXT NOT NULL DEFAULT '[]', et_final TEXT,
            status TEXT NOT NULL DEFAULT 'candidate', UNIQUE (asset, key));
        INSERT INTO glossary (term_en, asset, key, de, et_candidates, et_final)
            VALUES ('Date', 'Strings/UI', 'D', 'Dattel', '[{"text": "Dattel", "sources": ["ger"]}]', 'Datlid');
        INSERT INTO image_feedback (area, action, text, choice, meta, reviewer, resolution)
            VALUES ('Maps/Lake@1,2,3,4', 'changes', 'the GLOOMY POND sign', '{"label": "SOMBER TIIK"}',
                    '{"note": "GLOOMY"}', 'owner-review', 'GLOOMY fixed');
    """)
    store.db.commit()
    dump = tmp_path / "dump"
    manifest = dbdump.dump(tmp_path / "live.db", dump)
    assert set(manifest["stripped"]) == {"strings.en", "strings.sources", "strings.speaker", "glossary.term_en",
                                         "glossary.de", "glossary.ru", "image_feedback.text", "image_feedback.choice",
                                         "image_feedback.meta", "image_feedback.resolution"}
    blob = "".join(p.read_text(encoding="utf-8") for p in dump.rglob("*.jsonl"))
    assert "Maps/Lake@1,2,3,4" in blob  # who did what where stays
    for line in ("Apple", "Banana", "Apfel", "Flimsy shoes", "Hello there", "Bye now", "Dattel", "Sneakers", "GLOOMY",
                 "SOMBER"):
        assert line not in blob, line
    cand = [json.loads(x) for x in (dump / "tables" / "candidates.jsonl").read_text(encoding="utf-8").splitlines()]
    echo = next(c for c in cand if c["string_id"] == sid_ev and c["engine"] == "translategemma")
    assert echo["text"] == [{"ref": "en"}, " (Tere, sõber.)"]
    # restore with a fresh extraction of the same game: every table comes back exactly
    fresh = tmp_path / "fresh.db"
    extract(content, Store(fresh))
    stats = dbdump.restore(dump, fresh, tmp_path / "restored.db")
    assert stats["unresolved references"] == 0 and stats["English changed"] == 0
    a, b = sqlite3.connect(tmp_path / "live.db"), sqlite3.connect(tmp_path / "restored.db")
    for t in ("strings", "candidates", "scores", "reviews", "glossary"):
        assert sorted(a.execute(f"SELECT * FROM {t}")) == sorted(b.execute(f"SELECT * FROM {t}")), t
    # deterministic: a second dump is byte-identical
    dbdump.dump(tmp_path / "live.db", tmp_path / "dump2")
    for p in dump.rglob("*"):
        if p.is_file():
            assert p.read_bytes() == (tmp_path / "dump2" / p.relative_to(dump)).read_bytes()


def test_dump_refuses_unknown_columns(tmp_path):
    store = Store(tmp_path / "s.db")
    store.db.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, english TEXT)")
    store.db.commit()
    with pytest.raises(SystemExit, match="notes.english"):
        dbdump.dump(tmp_path / "s.db", tmp_path / "dump")


def test_to_ref_round_trip():
    lines = {"en": "A long enough English sentence.", "de": "Kurz"}
    for text in ("Kurz", "x A long enough English sentence. y", "nothing here", "Kurz und gut"):
        assert dbdump.from_ref(dbdump.to_ref(text, lines), lines) == text
    assert dbdump.to_ref("Kurz und gut", lines) == "Kurz und gut"  # short lines only as a whole value


# --- update check ----------------------------------------------------------------------------------------------


def test_update_check_reports_text_and_image_changes(tmp_path):
    from PIL import Image

    content, store = translated(tmp_path)
    sheet = Image.new("RGBA", (64, 32), (10, 20, 30, 255))
    (content / "LooseSprites").mkdir(parents=True)
    sheet.save(content / "LooseSprites" / "Cursors.png")
    sheet.save(content / "LooseSprites" / "Cursors.de-DE.png")
    export = tmp_path / "export"
    images = {"areas": {"LooseSprites/Cursors@0,0,8,8": {"action": "translate", "et": "T", "source": "owner-decision"}}}
    translations.write(export, translations.collect(store), images)
    textures = [{"action": "EditImage", "target": "LooseSprites/Cursors", "area": [16, 0, 8, 8]}]
    update_check.write_hashes(export, update_check.source_hashes(content, images, textures))
    hashes = json.loads((export / update_check.HASHES_FILE).read_text(encoding="utf-8"))
    assert set(hashes["areas"]) == {"LooseSprites/Cursors@0,0,8,8", "LooseSprites/Cursors@16,0,8,8"}
    assert set(hashes["images"]) == {"LooseSprites/Cursors", "LooseSprites/Cursors.de-DE"}
    assert hashes["assets"]["Strings/UI"] == 5

    def check(root):
        old = json.loads((export / update_check.HASHES_FILE).read_text(encoding="utf-8"))
        text = update_check.compare_text(translations.load(export), update_check.extracted_hashes(root), old["assets"])
        tex = [{"action": "EditImage", "target": update_check.parse_area(x)[0], "area": update_check.parse_area(x)[1]}
               for x in old["areas"]]
        return text, update_check.compare_hashes(old, update_check.source_hashes(root, images, tex))

    assert check(content) == ({}, {})
    new = tmp_path / "new"
    game(new, {"F": "Fig"})
    ui = json.loads((new / "Strings" / "UI.json").read_text(encoding="utf-8"))
    ui["B"], ui["C"] = "Bananas", "Cherries"
    del ui["A"]
    write(new, "Strings/UI", ui)
    write(new, "Strings/1_7_Strings", {"X": "Brand new"})
    sheet.putpixel((17, 1), (0, 0, 0, 255))
    (new / "LooseSprites").mkdir()
    sheet.save(new / "LooseSprites" / "Cursors.png")
    text, img = check(new)
    assert text == {"shipped line removed": ["Strings/UI:A"],
                    "shipped line changed (imports as stale)": ["Strings/UI:B"],
                    "untranslated line changed": ["Strings/UI:C"],
                    "new line": ["Strings/UI:F"],
                    "new asset": ["Strings/1_7_Strings (1 rows)"]}
    assert img == {"image area changed": ["LooseSprites/Cursors@16,0,8,8"], "sheet pixels changed": ["LooseSprites/Cursors"],
                   "sheet missing": ["LooseSprites/Cursors.de-DE"]}
    assert "shipped line changed" in update_check.report({"Text": text})
