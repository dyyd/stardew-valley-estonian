"""Issue #1: full (š ž „ “ ” … –, with Font Smasher) and fallback (sh/zh, ASCII) text, glyph bundle, manifest.
Every asset, row and text here is invented."""

import importlib.util
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

import pytest

from cpsim import apply_patch
from sdvet import build, release
from sdvet.build import (COMMON, FONT_SMASHER, WHEN, BuildError, collect, load_glyphs, main, mode_edits, over_limit,
                         patch_edits, validate, write_pack)
from sdvet.db import Store
from sdvet.extract import extract, script_segments
from sdvet.textmode import FALLBACK, FULL, normalise

from test_build import fake_assets, png, write

HAS_FS = {"Language": "et", "HasMod": "ichortower.FontSmasher"}
NO_FS = {"Language": "et", "HasMod |contains=ichortower.FontSmasher": False}
SCRIPT = 'none/-1000 -1000/farmer 5 7 0/speak Zed "Hello there."/pause 300/speak Zed "Bye now."/end'
HATS = {"7": "Spoon Hat/A shiny spoon./true/true//Spoon Hat", "8": "Fork Hat/Pointy./false/true//Fork Hat"}


def rows3(rows):
    """(key, full, fallback) from (key, raw Estonian), normalised like the build."""
    return [(k, normalise(t, k), normalise(t, k, FALLBACK)) for k, t in rows]


def apply_mode(asset, original, edits, mode):
    """What the game sees: the common patch, then the mode's patch."""
    data = apply_patch(asset, original, edits.get(COMMON, {}))
    return apply_patch(asset, data, edits.get(mode, {}))


# --- patch layout -------------------------------------------------------------------------------------------------

def test_plain_entries_split_into_common_and_two_mode_patches():
    original = {"A": "Chocolate", "B": "Apple", "C": "Wait!"}
    edits = mode_edits("Strings/UI", original, rows3([("A", "Šokolaad „hea“"), ("B", "Õun"), ("C", "Oota…")]),
                       Counter())
    assert edits == {
        COMMON: {"Entries": {"B": "Õun"}},
        FULL: {"Entries": {"A": "Šokolaad „hea“", "C": "Oota…"}},
        FALLBACK: {"Entries": {"A": 'Shokolaad "hea"', "C": "Oota..."}},
    }
    assert apply_mode("Strings/UI", original, edits, FULL) == {"A": "Šokolaad „hea“", "B": "Õun", "C": "Oota…"}
    assert apply_mode("Strings/UI", original, edits, FALLBACK) == {"A": 'Shokolaad "hea"', "B": "Õun",
                                                                    "C": "Oota..."}


def test_row_without_special_characters_gets_a_single_entry():
    edits = mode_edits("Strings/UI", {"B": "Apple"}, rows3([("B", "Õun – punane")]), Counter())
    assert set(edits) == {FULL, FALLBACK}  # – is a full-mode character
    edits = mode_edits("Strings/UI", {"B": "Apple"}, rows3([("B", "Õun - punane")]), Counter())
    assert edits == {COMMON: {"Entries": {"B": "Õun - punane"}}}
    # patch_edits (one text per row) is the common part only
    assert patch_edits("Strings/UI", {"B": "Apple"}, [("B", "Õun")], Counter()) == {"Entries": {"B": "Õun"}}


def test_a_mode_that_matches_the_english_still_gets_its_entry():
    # the fallback spelling happens to equal the English: the fallback patch carries it anyway, so both mode patches
    # always hold the same keys
    edits = mode_edits("Strings/UI", {"C": "Hmm..."}, rows3([("C", "Hmm…")]), Counter())
    assert edits == {FULL: {"Entries": {"C": "Hmm…"}}, FALLBACK: {"Entries": {"C": "Hmm..."}}}


def test_event_script_quotes_become_single_in_both_modes(tmp_path):
    segs = script_segments(SCRIPT)
    hello = next(i for i, g in enumerate(segs) if g.text == "Hello there.")
    bye = next(i for i, g in enumerate(segs) if g.text == "Bye now.")
    rows = rows3([(f"k#q{hello}", "Tere, „sõber“… ja \"žürii\"."), (f"k#q{bye}", "Head aega.")])
    edits = mode_edits("Data/Events/Town", {"k": SCRIPT}, rows, Counter())
    full = edits[FULL]["Entries"]["k"]
    fb = edits[FALLBACK]["Entries"]["k"]
    assert "speak Zed \"Tere, 'sõber'… ja 'žürii'.\"" in full and 'speak Zed "Head aega."' in full
    assert "speak Zed \"Tere, 'sõber'... ja 'zhürii'.\"" in fb and 'speak Zed "Head aega."' in fb
    assert COMMON not in edits  # one script entry: the whole script differs between the modes
    for script in (full, fb):
        assert build.script_shape(script) == build.script_shape(SCRIPT)


def test_fields_edits_in_both_modes():
    rows = rows3([("7#f0", "Lusikamüts"), ("7#f1", "Läikiv lusikas…"), ("8#f0", "Kahvlimüts"),
                  ("8#f1", "Terav – väga.")])
    edits = mode_edits("Data/hats", HATS, rows, Counter())
    assert edits == {
        COMMON: {"Fields": {"7": {"0": "Lusikamüts"}, "8": {"0": "Kahvlimüts"}}},
        FULL: {"Fields": {"7": {"1": "Läikiv lusikas…"}, "8": {"1": "Terav – väga."}}},
        FALLBACK: {"Fields": {"7": {"1": "Läikiv lusikas..."}, "8": {"1": "Terav - väga."}}},
    }
    assert apply_mode("Data/hats", HATS, edits, FULL)["7"] == "Lusikamüts/Läikiv lusikas…/true/true//Spoon Hat"
    assert apply_mode("Data/hats", HATS, edits, FALLBACK)["8"] == "Kahvlimüts/Terav - väga./false/true//Fork Hat"


def test_record_as_whole_entry_is_split_by_mode_too():
    data = {"cap": "Cap/A cap./1", "CAP": "Big Cap/A big cap./2"}  # case twins: whole entries
    edits = mode_edits("Data/hats", data, rows3([("cap#f1", "Müts…"), ("CAP#f1", "Suur müts.")]), Counter())
    assert edits == {COMMON: {"Entries": {"CAP": "Big Cap/Suur müts./2"}},
                     FULL: {"Entries": {"cap": "Cap/Müts…/1"}}, FALLBACK: {"Entries": {"cap": "Cap/Müts.../1"}}}


# --- building -----------------------------------------------------------------------------------------------------

def glyph_bundle(root: Path) -> Path:
    """An invented glyph bundle shaped like tools/make_glyphs.py's output (#21): our own textures loaded as
    ``{{ModId}}/Glyphs/<name>``, Font Smasher's glyph data edited through ``TargetField: ["Glyphs"]``; plus an
    EditImage with its own When, which the interface allows too."""
    g = root / "glyphs"
    png(g / "font_bold.png", 64, 16)
    png(g / "sprite" / "SpriteFont1.png", 32, 32)
    (g / "notes.txt").parent.mkdir(parents=True, exist_ok=True)
    (g / "notes.txt").write_text("not shipped", encoding="utf-8")
    (g / "glyphs.json").write_text(json.dumps([
        {"LogName": "Estonian glyphs: BoldFont texture", "Action": "Load", "Target": "{{ModId}}/Glyphs/BoldFont",
         "FromFile": "font_bold.png"},
        {"Action": "EditData", "Target": "ichortower.FontSmasher/BoldFont", "TargetField": ["Glyphs"],
         "Entries": {"š": {"Dialogue": {"Texture": "{{ModId}}/Glyphs/BoldFont", "SpriteIndex": 0},
                           "Junimo": {"SpriteIndex": 307}}}},
        {"Action": "EditData", "Target": "ichortower.FontSmasher/SpriteFont1", "TargetField": ["Glyphs"],
         "Entries": {"š": {"Texture": "{{ModId}}/Glyphs/SpriteFont1", "ScaleMetrics": 100,
                           "SourceRect": {"X": 0, "Y": 0, "Width": 6, "Height": 12}}}},
        {"Action": "EditImage", "Target": "ichortower.FontSmasher/SpriteFont1", "FromFile": "sprite/SpriteFont1.png",
         "When": {"HasFlag": "x"}},
    ]), encoding="utf-8")
    return g


def make_db(tmp_path):
    content = tmp_path / "content"
    write(content, "Strings/UI", {"A": "Chocolate", "B": "Apple", "C": "Go"})
    write(content, "Data/hats", HATS)
    write(content, "Data/Events/Town", {"k": SCRIPT})
    store = Store(tmp_path / "s.db")
    extract(content, store)
    segs = script_segments(SCRIPT)
    hello = next(i for i, g in enumerate(segs) if g.text == "Hello there.")
    for asset, key, text in [("Strings/UI", "A", "Šokolaad"), ("Strings/UI", "B", "Õun"),
                             ("Strings/UI", "C", "Mine edasi – kohe…"),
                             ("Data/hats", "7#f0", "Lusikamüts"), ("Data/hats", "7#f1", "Läikiv „lusikas“."),
                             ("Data/Events/Town", f"k#q{hello}", "Tere, „žürii“!")]:
        store.replace_candidate(store.row_id(asset, key), "claude-opus-5-5", "eng", text, [])
    return store, content


def read_pack(out):
    cj = json.loads((out / "content.json").read_text(encoding="utf-8"))
    files = {}
    for ch in cj["Changes"]:
        if ch["Action"] == "Include":
            files[ch["FromFile"]] = json.loads((out / ch["FromFile"]).read_text(encoding="utf-8"))["Changes"]
    return cj["Changes"], files


def test_pack_with_glyph_bundle_ships_both_modes_and_the_glyphs(tmp_path, capsys):
    store, content = make_db(tmp_path)
    assets, images = fake_assets(tmp_path)
    glyphs = glyph_bundle(tmp_path)
    out = tmp_path / "pack"
    main(["--groups", "ui,items,events", "--out", str(out), "--db", str(tmp_path / "s.db"),
          "--content", str(content), "--assets", str(assets), "--images", str(images), "--glyphs", str(glyphs),
          "--allow-changed-images"])
    log = capsys.readouterr().out
    assert "validation OK" in log and "warning: no glyph bundle" not in log
    changes, files = read_pack(out)
    ui = files["assets/data/Strings_UI.json"]
    assert [p["When"] for p in ui] == [{"Language": "et"}, HAS_FS, NO_FS]
    assert ui[0]["Entries"] == {"B": "Õun"}
    assert ui[1]["Entries"] == {"A": "Šokolaad", "C": "Mine edasi – kohe…"}
    assert ui[2]["Entries"] == {"A": "Shokolaad", "C": "Mine edasi - kohe..."}
    hats = files["assets/data/Data_hats.json"]
    assert [p.get("Fields") for p in hats] == [{"7": {"0": "Lusikamüts"}}, {"7": {"1": "Läikiv „lusikas“."}},
                                               {"7": {"1": 'Läikiv "lusikas".'}}]
    ev = files["assets/data/Data_Events_Town.json"]
    assert [p["When"] for p in ev] == [HAS_FS, NO_FS]
    assert "'žürii'" in ev[0]["Entries"]["k"] and "'zhürii'" in ev[1]["Entries"]["k"]
    # glyphs: referenced files copied under assets/glyphs/, paths rewritten, every patch gated on Font Smasher
    glyph = [c for c in changes if build.is_glyph_patch(c)]
    assert [(g["Action"], g.get("FromFile")) for g in glyph] == [
        ("Load", "assets/glyphs/font_bold.png"), ("EditData", None), ("EditData", None),
        ("EditImage", "assets/glyphs/sprite/SpriteFont1.png")]
    assert glyph[0]["Target"] == "{{ModId}}/Glyphs/BoldFont" and glyph[1]["TargetField"] == ["Glyphs"]
    assert glyph[1]["Entries"]["š"]["Dialogue"]["Texture"] == "{{ModId}}/Glyphs/BoldFont"  # tokens left to CP
    assert glyph[3]["When"] == {"HasFlag": "x", **HAS_FS}
    assert (out / "assets/glyphs/font_bold.png").exists() and (out / "assets/glyphs/sprite/SpriteFont1.png").exists()
    assert not (out / "assets/glyphs/notes.txt").exists() and not (out / "assets/glyphs/glyphs.json").exists()
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert m["Dependencies"] == [{"UniqueID": FONT_SMASHER, "IsRequired": False}]


def test_missing_glyph_bundle_builds_a_fallback_only_pack(tmp_path, capsys):
    store, content = make_db(tmp_path)
    assets, images = fake_assets(tmp_path)
    out = tmp_path / "pack"
    args = ["--groups", "ui,items,events", "--out", str(out), "--db", str(tmp_path / "s.db"), "--content",
            str(content), "--assets", str(assets), "--images", str(images), "--glyphs", str(tmp_path / "none"),
            "--allow-changed-images"]
    main(args)
    log = capsys.readouterr().out
    assert "warning: no glyph bundle" in log and "fallback-only" in log and "validation OK" in log
    changes, files = read_pack(out)
    assert not any("HasMod" in json.dumps(c) for c in changes) and not (out / "assets" / "glyphs").exists()
    ui = files["assets/data/Strings_UI.json"]
    assert len(ui) == 1 and ui[0]["When"] == {"Language": "et"}
    assert ui[0]["Entries"] == {"A": "Shokolaad", "B": "Õun", "C": "Mine edasi - kohe..."}
    assert all(len(f) == 1 for f in files.values())
    with pytest.raises(SystemExit, match="no glyph bundle"):
        main(args + ["--require-glyphs"])


def test_full_mode_needs_the_bundle_and_the_bundle_must_be_safe(tmp_path):
    store, content = make_db(tmp_path)
    assets, _ = fake_assets(tmp_path)
    edits, _, _ = collect(store, content, {"ui"})
    with pytest.raises(BuildError, match="glyph bundle"):
        write_pack(tmp_path / "pack", edits, assets)
    with pytest.raises(BuildError, match="missing"):
        write_pack(tmp_path / "pack", edits, assets, tmp_path / "none")
    bad = tmp_path / "bad"
    bad.mkdir()
    for patches, message in [([{"Action": "Load", "Target": "x", "FromFile": "../secret.png"}], "unsafe"),
                             ([{"Action": "Load", "Target": "x", "FromFile": "gone.png"}], "not in the bundle"),
                             ([{"Action": "Include", "FromFile": "x.json"}], "action"),
                             ({"Action": "Load"}, "list")]:
        (bad / "glyphs.json").write_text(json.dumps(patches), encoding="utf-8")
        with pytest.raises(BuildError, match=message):
            load_glyphs(bad)
    assert load_glyphs(tmp_path / "none") is None
    with pytest.raises(BuildError, match="must not set"):
        build.glyph_changes([{"Action": "Load", "Target": "x", "When": {"Language": "en"}}])


def test_collect_without_full_mode_ships_only_fallback_text(tmp_path):
    store, content = make_db(tmp_path)
    edits, _, _ = collect(store, content, {"ui"}, full_mode=False)
    assert edits == {"Strings/UI": {COMMON: {"Entries": {"A": "Shokolaad", "B": "Õun", "C": "Mine edasi - kohe..."}}}}


def test_length_limit_uses_the_fallback_spelling(tmp_path):
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/UI", "Btn", "Choc", {}, grp="ui", max_len=8)
    store.replace_candidate(store.row_id("Strings/UI", "Btn"), "claude-opus-5-5", "eng", "Šokolaad", [])
    assert over_limit(store, {"ui"}) == ["Strings/UI:Btn (9/8)"]  # Šokolaad is 8, Shokolaad 9


# --- validation ---------------------------------------------------------------------------------------------------

def built(tmp_path):
    store, content = make_db(tmp_path)
    assets, images = fake_assets(tmp_path)
    edits, _, _ = collect(store, content, {"ui", "items", "events"})
    out = tmp_path / "pack"
    write_pack(out, edits, assets, glyph_bundle(tmp_path))
    return out, content, images


def edit_include(out, name, fn):
    path = out / "assets" / "data" / name
    data = json.loads(path.read_text(encoding="utf-8"))
    fn(data["Changes"])
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_built_pack_validates(tmp_path):
    out, content, images = built(tmp_path)
    errors, counts = validate(out, content, images)
    assert errors == []
    assert counts == {"Data/Events/Town": 1, "Data/hats": 2, "Strings/UI": 3}  # fallback mirrors are not counted


@pytest.mark.parametrize("name,fn,message", [
    ("Strings_UI.json", lambda ch: ch[2]["Entries"].pop("C"), "Strings/UI/C: no fallback text"),
    ("Strings_UI.json", lambda ch: ch[1]["Entries"].pop("A"), "Strings/UI/A: no full text"),
    ("Strings_UI.json", lambda ch: ch[2]["Entries"].update(A="Šokolaad"),
     "Strings/UI/A: fallback text has 'Š' (needs Font Smasher)"),
    ("Strings_UI.json", lambda ch: ch[0]["Entries"].update(B="Õun…"), "Strings/UI/B: common text has '…'"),
    ("Strings_UI.json", lambda ch: ch[0]["Entries"].update(A="Shokolaad"),
     "Strings/UI/A: in both the common and a mode patch"),
    ("Strings_UI.json", lambda ch: ch[2]["Entries"].update(A="Kommid"),
     "Strings/UI/A: full and fallback texts differ beyond the fallback spelling"),
    ("Strings_UI.json", lambda ch: ch[1].update(When={"Language": "et", "HasMod": "someone.Else"}),
     "Strings/UI: patch not conditioned"),
    ("Data_hats.json", lambda ch: ch[2]["Fields"]["7"].update({"1": "Läikiv „lusikas“."}),
     "Data/hats/7 field 1: fallback text has '“„'"),
    ("Data_hats.json", lambda ch: ch[2]["Fields"]["7"].pop("1"), "Data/hats/7 field 1: no fallback text"),
])
def test_validator_rejects_broken_modes(tmp_path, name, fn, message):
    out, content, images = built(tmp_path)
    edit_include(out, name, fn)
    errors, _ = validate(out, content, images)
    assert any(message in e for e in errors), errors


def test_english_special_characters_are_allowed_in_the_fallback(tmp_path):
    # untranslated parts of a record keep the English, even a character the fallback otherwise never has
    data = {"7": "Hat…/A hat./true"}
    edits = mode_edits("Data/hats", data, rows3([("7#f1", "Müts.")]), Counter())
    assert build.validate_modes("Data/hats", data, {COMMON: [{"Fields": edits[COMMON]["Fields"]}]}) == []
    # a whole entry is compared with the whole English value: a … the English has is not reported
    assert build.validate_modes("Data/hats", data, {COMMON: [{"Entries": {"7": "Hat…/Müts…/true"}}]}) == []
    assert build.validate_modes("Data/hats", data, {COMMON: [{"Entries": {"7": "Hat…/Müts–/true"}}]}) == [
        "Data/hats/7: common text has '–' (needs Font Smasher)"]


def test_validator_checks_glyph_files_and_needs_glyphs_for_full_text(tmp_path):
    out, content, images = built(tmp_path)
    (out / "assets/glyphs/font_bold.png").unlink()
    errors, _ = validate(out, content, images)
    assert any("glyph patch Load {{ModId}}/Glyphs/BoldFont: missing assets/glyphs/font_bold.png" in e for e in errors)
    cj = json.loads((out / "content.json").read_text(encoding="utf-8"))
    cj["Changes"] = [c for c in cj["Changes"] if not build.is_glyph_patch(c)]
    (out / "content.json").write_text(json.dumps(cj), encoding="utf-8")
    errors, _ = validate(out, content, images)
    assert "Strings/UI: full-mode text but the pack has no glyph patches" in errors


# --- manifest and release zip ---------------------------------------------------------------------------------------

def test_font_smasher_is_an_optional_dependency():
    for m in (build.manifest(), release.release_manifest("0.1.0")):
        assert m["Dependencies"] == [{"UniqueID": "ichortower.FontSmasher", "IsRequired": False}]
    good = release.release_manifest("0.1.0")
    assert release._manifest_errors(good, "0.1.0") == []
    assert any("lack the optional" in e for e in release._manifest_errors({**good, "Dependencies": []}, None))
    required = {**good, "Dependencies": [{"UniqueID": FONT_SMASHER, "IsRequired": True}]}
    assert any("IsRequired false" in e for e in release._manifest_errors(required, None))
    assert any("IsRequired false" in e for e in release._manifest_errors(
        {**good, "Dependencies": [{"UniqueID": FONT_SMASHER}]}, None))  # SMAPI's default is required


def zip_of(pack, tmp_path):
    (pack / "LICENSE.md").write_text("# Licence\n", encoding="utf-8")
    (pack / "manifest.json").write_text(json.dumps(release.release_manifest("0.1.0")), encoding="utf-8")
    dest = tmp_path / "out.zip"
    release.write_zip(pack, dest)
    return dest.read_bytes()


def test_release_zip_with_both_modes_and_glyphs_validates(tmp_path):
    out, _, _ = built(tmp_path)
    data = zip_of(out, tmp_path)
    assert release.validate_zip(data, "0.1.0") == []
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert "[CP] Eesti keel/assets/glyphs/font_bold.png" in names


@pytest.mark.parametrize("fn,message", [
    (lambda ch: ch[2]["Entries"].update(A="Šokolaad"), "Strings/UI/A: 'Š' in text shown without Font Smasher"),
    (lambda ch: ch[0]["Entries"].update(B="Õun „x“"), "Strings/UI/B: '„' in text shown without Font Smasher"),
    (lambda ch: ch[2]["Entries"].pop("C"), "Strings/UI: full and fallback patches differ in 1 keys"),
    (lambda ch: ch[1].update(When={"Language": "et"}) or ch[0]["Entries"].update(A="x"), None),
    (lambda ch: ch[1].pop("When"), "EditData Strings/UI: not conditioned on Language et"),
])
def test_release_zip_rejects_broken_modes(tmp_path, fn, message):
    out, _, _ = built(tmp_path)
    edit_include(out, "Strings_UI.json", fn)
    errors = release.validate_zip(zip_of(out, tmp_path), "0.1.0")
    if message is None:  # a full patch turned common: the fallback one has no full twin any more
        assert any("full and fallback patches differ" in e for e in errors), errors
    else:
        assert any(message in e for e in errors), errors


def test_release_zip_needs_the_dependency_for_font_smasher_patches_and_glyph_files(tmp_path):
    out, _, _ = built(tmp_path)
    data = zip_of(out, tmp_path)
    m = release.release_manifest("0.1.0")
    del m["Dependencies"]
    (out / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    dest = tmp_path / "nodep.zip"
    release.write_zip(out, dest)
    errors = release.validate_zip(dest.read_bytes(), "0.1.0")
    assert any("Font Smasher patches but no ichortower.FontSmasher dependency" in e for e in errors)
    # a glyph PNG missing from the zip
    zf = zipfile.ZipFile(io.BytesIO(data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z2:
        for info in zf.infolist():
            if not info.filename.endswith("font_bold.png"):
                z2.writestr(info, zf.read(info))
    assert any("FromFile assets/glyphs/font_bold.png is not in the zip" in e
               for e in release.validate_zip(buf.getvalue(), "0.1.0"))


# --- font audit --------------------------------------------------------------------------------------------------

def test_font_audit_checks_each_mode_against_its_fonts():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("font_audit", root / "tools" / "font_audit.py")
    fa = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fa)
    vanilla = {f: {chr(c) for c in range(32, 0x100)} for f in (*fa.SPRITEFONTS, *fa.SPRITETEXT)}
    shipped = [({"asset": "Strings/UI", "key": "A", "en": "Choc"}, "Šokolaad – „hea“…")]
    full, fb = fa.mode_rows(shipped, FULL), fa.mode_rows(shipped, FALLBACK)
    assert fb[0][3] == 'Shokolaad - "hea"...'
    assert fa.audit(fb, fa.with_glyphs(vanilla, False)) == ([], [])
    assert fa.audit(full, fa.with_glyphs(vanilla, True)) == ([], [])
    errors, _ = fa.audit(full, fa.with_glyphs(vanilla, False))
    assert errors and set(errors[0][3]["SpriteFont1"]) == set("Š–„“…")
    assert WHEN[FULL] == HAS_FS and WHEN[FALLBACK] == NO_FS
