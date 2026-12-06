"""tools/image_sheet.py: the owner's comparison sheet built from an invented inventory (no game files)."""

import importlib.util
import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sheet = _load("image_sheet")


def region(asset, rect, langs=("de-DE",)):
    rid = f"{asset}@{','.join(map(str, rect))}"
    stem = f"{asset.replace('/', '_')}__{'_'.join(map(str, rect))}"
    return {"id": rid, "asset": asset, "rect": list(rect), "languages": list(langs),
            "crops": {"en": f"{stem}.en.png", **{lang: f"{stem}.{lang}.png" for lang in langs}}}


def entry(**kw):
    base = {"kind": "text", "phase": "A", "what": "w", "en": "NEW", "de": "NEU", "pt": "NOVO", "fr": "NOUV.",
            "es": "NUEVO", "et": "UUS", "fit": "fits", "alternatives": None, "note": None}
    base.update(kw)
    return base


def test_letters_counts_the_fallback_spelling():
    assert sheet.letters("Šokolaad") == 9   # Š -> Sh
    assert sheet.letters("A B!") == 3       # spaces don't count
    assert sheet.letters("Oota…") == 7      # … -> ...


def test_fit_note_compares_with_english_and_the_longest_latin_variant():
    e = entry(en="HATS", de="Hüte", pt="Chapéus", fr="CHAPEAUX", es="SOMBREROS", et="KÜBARAD")
    assert sheet.fit_numbers(e) == {"en": 4, "latin_max": 9, "et": 7}
    assert sheet.auto_fit(e) == "fits"
    assert sheet.auto_fit(entry(en="SUCCESS", de="ERFOLG", pt="SUCESSO", fr="SUCCÈS", es="ÉXITO", et="ÕNNESTUS")) == "longer"


def test_rows_group_identical_entries_and_sort_by_phase():
    inv = {"regions": [region("LooseSprites/Cursors", (1, 1, 5, 5)), region("Maps/spring_town", (2, 2, 4, 4)),
                       region("Maps/summer_town", (2, 2, 4, 4)), region("Maps/Festivals", (9, 9, 2, 2))]}
    sign = entry(phase="C", en="FISH", et="KALA")
    tx = {"LooseSprites/Cursors@1,1,5,5": entry(),
          "Maps/spring_town@2,2,4,4": sign, "Maps/summer_town@2,2,4,4": dict(sign),
          "Maps/Festivals@9,9,2,2": entry(kind="decorative", phase="C", en=None, et=None)}
    rows = sheet.build_rows(inv, tx)
    assert [(r["phase"], len(r["regions"])) for r in rows] == [("A", 1), ("C", 2), ("C", 1)]
    assert rows[1]["regions"][0]["asset"] == "Maps/spring_town"
    assert rows[2]["entry"]["kind"] == "decorative"


def test_write_sheet_copies_crops_and_marks_owner_choices(tmp_path):
    images = tmp_path / "images"
    (images / "crops").mkdir(parents=True)
    r = region("LooseSprites/Cursors", (1, 1, 5, 5))
    for name in r["crops"].values():
        Image.new("RGBA", (8, 8), (1, 2, 3, 255)).save(images / "crops" / name)
    inv = {"regions": [r]}
    tx = {r["id"]: entry(en="SUCCESS", et="ÕNNESTUS", fit="owner", alternatives=["ÕNNESTUS", "TUBLI!"],
                         note="<tight>")}
    out = tmp_path / "export"
    stats = sheet.write_sheet(inv, tx, images, out)
    html = (out / "index.html").read_text(encoding="utf-8")
    assert stats == {"rows": 1, "owner": 1, "decided": 0, "phases": {"A": 1}}
    assert "needs owner choice" in html and "TUBLI!" in html
    assert "&lt;tight&gt;" in html  # notes are escaped
    assert (out / "crops" / r["crops"]["en"]).exists()
    assert f'src="crops/{r["crops"]["de-DE"]}"' in html


def test_owner_decisions_mark_rows_by_region_id_or_label(tmp_path):
    images = tmp_path / "images"
    (images / "crops").mkdir(parents=True)
    a, b, c = (region("LooseSprites/Cursors", (i, 1, 5, 5)) for i in (1, 2, 3))
    inv = {"regions": [a, b, c]}
    tx = {a["id"]: entry(what="help-wanted: heading", en="Help Wanted", et="Abi vajatakse"),
          b["id"]: entry(what="max: fishing MAX", en="MAX", et="MAKS", fit="owner", alternatives=["MAKS", "MAX"]),
          c["id"]: entry(what="rr: crossing", en="RR", et="RR", fit="owner", alternatives=["RR", "<RW>"])}
    decisions = {"help-wanted": {"text": "OTSITAKSE ABILIST", "action": "translate"},
                 b["id"]: {"text": None, "action": "keep", "note": "no patch"}}
    out = tmp_path / "export"
    stats = sheet.write_sheet(inv, tx, images, out, decisions)
    html = (out / "index.html").read_text(encoding="utf-8")
    assert stats["decided"] == 2 and stats["owner"] == 1  # RR still waits for a choice
    assert html.count("owner decided") == 2 and "OTSITAKSE ABILIST" in html
    assert "keep as is (no patch)" in html and "&lt;RW&gt;" in html
    assert sheet.decision_for(sheet.build_rows(inv, tx)[0], decisions)["text"] == "OTSITAKSE ABILIST"
