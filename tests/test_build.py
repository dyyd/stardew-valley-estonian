import json
import re
import struct
from collections import Counter

import pytest

from sdvet.build import (BUTTON_ASSET, BuildError, assemble, collect, english_name_kept, fix_credits, main,
                         normalise, png_size, rebuild_record, rebuild_script, segment_spans, validate, write_pack)
from sdvet.db import Store
from sdvet.extract import extract, script_segments

SCRIPT = ('none/-1000 -1000/farmer 5 7 0 Abigail 4 4 2/skippable/speak Abigail "Hi, @! Say \\"cheese\\"."'
          '/pause 400/question fork0 "Want some?#Yes#No"/quickQuestion Do it?#Yes#No(break)speak Abigail "Ok."'
          '\\speak Abigail "Fine."/message "A note/with slash"/end dialogue Abigail "Bye!"')


def write(root, asset, data):
    path = root / f"{asset}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


# --- round trips with English text ------------------------------------------------

def test_record_round_trip_with_english_fields_is_identical():
    rec = "Test Shoes/Plain and comfy./50/1/0/0/Test Shoes"
    parts = rec.split("/")
    assert rebuild_record(rec, {1: parts[1], 6: parts[6]}) == rec
    assert rebuild_record("a^b^^c", {1: "b", 3: "c"}, "^") == "a^b^^c"


def test_record_replaces_only_translated_fields():
    rec = "Test Shoes/Plain and comfy./50/1/0/0/Test Shoes"
    assert rebuild_record(rec, {1: "Lihtne", 6: "Kingad"}) == "Test Shoes/Lihtne/50/1/0/0/Kingad"
    with pytest.raises(BuildError):
        rebuild_record(rec, {1: "a/b"})


def test_script_spans_match_extractor_and_round_trip():
    segs = script_segments(SCRIPT)
    assert [SCRIPT[s:e] for s, e, _ in segment_spans(SCRIPT)] == [g.text for g in segs]
    assert rebuild_script(SCRIPT, {n: g.text for n, g in enumerate(segs)}) == SCRIPT
    assert rebuild_script(SCRIPT, {}) == SCRIPT


def test_script_replaces_only_chosen_segment():
    segs = script_segments(SCRIPT)
    n = next(i for i, g in enumerate(segs) if g.text == "Ok.")
    out = rebuild_script(SCRIPT, {n: "Olgu."})
    assert out == SCRIPT.replace('"Ok."', '"Olgu."')
    with pytest.raises(BuildError):
        rebuild_script(SCRIPT, {n: 'Ütle "juust"'})


def test_event_segment_straight_double_quotes_become_single_but_escaped_ones_stay():
    assert normalise('Kitsed ütlevad "aitäh".', "1/f Abigail 250#q5") == "Kitsed ütlevad 'aitäh'."
    assert normalise('Ütle \\"juust\\".', "1/f Abigail 250#q5") == 'Ütle \\"juust\\".'
    assert normalise('Pood "Pierre\'i".', "Robin") == 'Pood "Pierre\'i".'


def test_one_unsafe_segment_skips_only_itself():
    segs = script_segments(SCRIPT)
    ok = next(i for i, g in enumerate(segs) if g.text == "Ok.")
    bad = next(i for i, g in enumerate(segs) if g.text == "Fine.")
    skipped = Counter()
    out = assemble("Data/Events/Town", {"k": SCRIPT}, [(f"k#q{ok}", "Olgu."), (f"k#q{bad}", 'Hea "küll"')], skipped)
    assert out == {"k": SCRIPT.replace('"Ok."', '"Olgu."')}
    assert skipped == Counter({"script segment unsafe": 1})


def test_full_pipeline_with_english_text_round_trips(tmp_path):
    """Extract real-shaped assets, 'translate' every row with its own English text: rebuilt == original."""
    content = tmp_path / "content"
    assets = {
        "Data/Boots": {"504": "Sneakers/A little flimsy.../50/1/0/0/Sneakers"},
        "Data/Achievements": {"0": "Greenhorn^Earn 15,000g^true^-1^-1"},
        "Data/Events/Town": {"1/f Abigail 250": SCRIPT},
        "Strings/UI": {"Ok": "Okay!"},
    }
    for a, d in assets.items():
        write(content, a, d)
    store = Store(tmp_path / "s.db")
    extract(content, store)
    for asset, data in assets.items():
        rows = [(r["key"], r["en"]) for r in store.db.execute("SELECT key, en FROM strings WHERE asset=?", (asset,))]
        assert rows, asset
        skipped = Counter()
        # any byte that differs from the original would surface as a patched entry
        assert assemble(asset, data, rows, skipped) == {}, asset
        assert not skipped, asset
    # and a translated row changes exactly its own text
    rows = [(r["key"], r["en"]) for r in store.db.execute("SELECT key, en FROM strings WHERE asset='Data/Achievements'")]
    got = assemble("Data/Achievements", assets["Data/Achievements"], [(rows[0][0], "Roheline")], Counter())
    assert got == {"0": assets["Data/Achievements"]["0"].replace(rows[0][1], "Roheline")}


# --- object values are never overwritten ----------------------------------------------

def test_object_valued_entries_are_never_replaced_with_strings():
    original = {"128": {"Name": "Pufferfish", "DisplayName": "[LocalizedText Strings\\Objects:Pufferfish_Name]"},
                "Hello": "Hello"}
    skipped = Counter()
    got = assemble("Data/Objects", original, [("128", "Kerakala"), ("128#f0", "x"), ("Hello", "Tere")], skipped)
    assert got == {"Hello": "Tere"}
    assert skipped["original value is not a string"] == 2


def test_validate_flags_non_string_and_missing_keys(tmp_path):
    content, out = tmp_path / "content", tmp_path / "pack"
    write(content, "Data/Objects", {"128": {"Name": "Pufferfish"}})
    (out / "assets" / "data").mkdir(parents=True)
    (out / "content.json").write_text(json.dumps({"Format": "2.9.0", "Changes": [
        {"Action": "Include", "FromFile": "assets/data/x.json"}]}), encoding="utf-8")
    (out / "assets" / "data" / "x.json").write_text(json.dumps({"Changes": [
        {"Action": "EditData", "Target": "Data/Objects", "When": {"Language": "et"},
         "Entries": {"128": "Kerakala", "999": "<x id=\"1\"/>"}}]}), encoding="utf-8")
    errors, counts = validate(out, content)
    assert counts == {"Data/Objects": 2}
    assert any("non-string" in e for e in errors)
    assert any("not in English asset" in e for e in errors)
    assert any("placeholder" in e for e in errors)


def test_validate_flags_event_scripts_whose_structure_changed(tmp_path):
    content, out = tmp_path / "content", tmp_path / "pack"
    write(content, "Data/Events/Town", {"a": SCRIPT, "b": SCRIPT})
    good = SCRIPT.replace('"Ok."', '"Olgu."')
    broken = SCRIPT.replace('"Ok."', '"Olgu." /pause 10')
    (out / "assets" / "data").mkdir(parents=True)
    (out / "content.json").write_text(json.dumps({"Format": "2.9.0", "Changes": [
        {"Action": "Include", "FromFile": "assets/data/x.json"}]}), encoding="utf-8")
    (out / "assets" / "data" / "x.json").write_text(json.dumps({"Changes": [
        {"Action": "EditData", "Target": "Data/Events/Town", "When": {"Language": "et"},
         "Entries": {"a": good, "b": broken}}]}), encoding="utf-8")
    errors, _ = validate(out, content)
    assert errors == ["Data/Events/Town/b: event script structure changed"]


# --- choosing text and the pack ------------------------------------------------------

def test_credits_header_keeps_tag_glued():
    assert fix_credits("[3]Translations:", "[3] Tõlked:") == "[3]Tõlked:"
    assert fix_credits("Matt Griffin", "Matt Griffin") == "Matt Griffin"


def test_build_pack_picks_reviewed_then_clean_candidate(tmp_path, capsys):
    content = tmp_path / "content"
    write(content, "Strings/UI", {"A": "Apple", "B": "Banana", "C": "Cherry", "D": "Date"})
    write(content, "Data/Boots", {"504": "Sneakers/Flimsy./50/1/0/0/Sneakers"})
    write(content, "Strings/credits", {"0": "[image] LooseSprites\\logo 0 0 1 1 3", "1": "[3]Code:", "2": "Eric"})
    store = Store(tmp_path / "s.db")
    extract(content, store)
    rid = lambda a, k: store.row_id(a, k)
    store.replace_candidate(rid("Strings/UI", "A"), "claude-opus-5-5", "eng", "Õun", [])
    store.add_review(rid("Strings/UI", "A"), "edit", "Õunake")
    store.replace_candidate(rid("Strings/UI", "B"), "claude-opus-5-5", "eng", "Banaan", [])
    store.replace_candidate(rid("Strings/UI", "C"), "claude-opus-5-5", "eng", "Kirss", ["length"])
    store.replace_candidate(rid("Strings/UI", "D"), "tartunlp", "eng", "Dattel", [])
    store.replace_candidate(rid("Data/Boots", "504#f1"), "claude-opus-5-5", "eng", "Õhuke.", [])
    store.replace_candidate(rid("Data/Boots", "504#f6"), "claude-opus-5-5", "eng", "Tossud", [])
    for k, t in {"0": "[image] LooseSprites\\logo 0 0 1 1 3", "1": "[3] Kood:", "2": "Eric"}.items():
        store.replace_candidate(rid("Strings/credits", k), "claude-opus-5-5", "eng", t, [])
    edits, skipped, sources = collect(store, content, {"ui", "items"})
    assert edits == {
        "Data/Boots": {"504": "Sneakers/Õhuke./50/1/0/0/Tossud"},
        "Strings/UI": {"A": "Õunake", "B": "Banaan"},
        "Strings/credits": {"1": "[3]Kood:"},
    }
    assert skipped == Counter({"candidate has problems": 1, "no candidate": 2, "credits sprite command": 1,
                               "credits name": 1})
    out = tmp_path / "pack"
    assets, images = fake_assets(tmp_path)
    main(["--groups", "ui,items", "--out", str(out), "--db", str(tmp_path / "s.db"), "--content", str(content),
          "--assets", str(assets), "--images", str(images)])
    assert "validation OK" in capsys.readouterr().out
    cj = json.loads((out / "content.json").read_text(encoding="utf-8"))
    assert cj["Format"] == "2.9.0"
    assert cj["Changes"][0]["Target"] == "Data/AdditionalLanguages"
    assert (out / "assets" / "LanguageButton.png").exists()
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert m["UniqueID"] == "sdvet.EestiKeel" and m["Version"] == "0.1.0-dev"


# --- textures ----------------------------------------------------------------------------

def png(path, w, h):
    """Minimal valid-header PNG of the given size (only the header is read by the build)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + struct.pack(">II", w, h) + b"\x08\x06\x00\x00\x00")


def fake_assets(tmp_path):
    assets = tmp_path / "pack_assets"
    png(assets / "LanguageButton.png", 174, 78)
    png(assets / "TitleButtons.png", 400, 655)
    png(assets / "Sign.png", 22, 11)
    (assets / "textures.json").write_text(json.dumps([
        {"file": "LanguageButton.png", "target": None, "action": "Load", "area": None, "size": [174, 78]},
        {"file": "TitleButtons.png", "target": "Minigames/TitleButtons", "action": "Load", "area": None,
         "size": [400, 655]},
        {"file": "Sign.png", "target": "Minigames/Intro", "action": "EditImage", "area": [72, 205, 22, 11],
         "size": [22, 11]},
    ]), encoding="utf-8")
    images = tmp_path / "images"
    png(images / "Minigames" / "TitleButtons.png", 400, 655)
    png(images / "Minigames" / "Intro.png", 240, 357)
    return assets, images


def built_pack(tmp_path):
    assets, images = fake_assets(tmp_path)
    content = tmp_path / "content"
    write(content, "Strings/UI", {"A": "Apple"})
    out = tmp_path / "pack"
    write_pack(out, {}, assets)
    return out, content, images, json.loads((out / "content.json").read_text(encoding="utf-8"))["Changes"]


def test_custom_language_button_is_shipped_loaded_and_referenced(tmp_path):
    out, content, images, changes = built_pack(tmp_path)
    lang = next(c for c in changes if c["Target"] == "Data/AdditionalLanguages")
    entry = lang["Entries"]["sdvet.EestiKeel_et"]
    assert entry["ButtonTexture"] == BUTTON_ASSET == "Mods/sdvet.EestiKeel/LanguageButton"
    load = [c for c in changes if c["Action"] == "Load" and c["Target"] == BUTTON_ASSET]
    assert len(load) == 1 and "When" not in load[0]  # the menu shows it before the language is switched
    assert (out / load[0]["FromFile"]).exists() and png_size(out / load[0]["FromFile"]) == (174, 78)
    assert validate(out, content, images) == ([], {})


def test_custom_language_sets_every_format_the_hud_needs(tmp_path):
    # Null TimeFormat / ClockTimeFormat / ClockDateFormat crash DayTimeMoneyBox.draw on the first in-game frame.
    _, _, _, changes = built_pack(tmp_path)
    entry = next(c for c in changes if c["Target"] == "Data/AdditionalLanguages")["Entries"]["sdvet.EestiKeel_et"]
    assert entry["Id"] == "sdvet.EestiKeel_et" and entry["LanguageCode"] == "et" and entry["UseLatinFont"] is True
    assert entry["TimeFormat"] == entry["ClockTimeFormat"] == "[HOURS_24_00]:[MINUTES]"
    assert entry["ClockDateFormat"] == "[DAY_OF_WEEK] [DAY_OF_MONTH]."
    assert entry["NumberComma"] == " "
    assert entry["UseGenderedCharacterTranslations"] is False
    tokens = {"[HOURS_12]", "[HOURS_12_0]", "[HOURS_24]", "[HOURS_24_00]", "[MINUTES]", "[AM_PM]",
              "[DAY_OF_WEEK]", "[DAY_OF_MONTH]"}  # the only ones in Stardew Valley.dll 1.6.15
    for field in ("TimeFormat", "ClockTimeFormat", "ClockDateFormat"):
        assert set(re.findall(r"\[[A-Z0-9_]+\]", entry[field])) <= tokens
    known = {"Id", "LanguageCode", "ButtonTexture", "UseLatinFont", "FontFile", "FontPixelZoom", "FontApplyYOffset",
             "SmallFontLineSpacing", "UseGenderedCharacterTranslations", "NumberComma", "TimeFormat",
             "ClockTimeFormat", "ClockDateFormat", "CustomFields"}  # StardewValley.GameData.ModLanguage
    assert set(entry) <= known


def test_title_buttons_and_image_patches_apply_only_in_estonian(tmp_path):
    out, content, images, changes = built_pack(tmp_path)
    title = [c for c in changes if c["Target"] == "Minigames/TitleButtons"]
    assert len(title) == 1 and title[0]["Action"] == "Load" and title[0]["When"] == {"Language": "et"}
    sign = next(c for c in changes if c["Target"] == "Minigames/Intro")
    assert sign["Action"] == "EditImage" and sign["When"] == {"Language": "et"}
    assert sign["ToArea"] == {"X": 72, "Y": 205, "Width": 22, "Height": 11} and sign["PatchMode"] == "Replace"
    assert all(c.get("When") == {"Language": "et"} for c in changes
               if c["Action"] in ("Load", "EditImage") and c["Target"] != BUTTON_ASSET)


def test_validate_images_checks_vanilla_sizes_and_references(tmp_path):
    out, content, images, changes = built_pack(tmp_path)
    png(out / "assets" / "TitleButtons.png", 400, 600)          # wrong size
    png(images / "Minigames" / "Intro.png", 80, 210)              # ToArea now sticks out
    (out / "assets" / "LanguageButton.png").unlink()
    errors, _ = validate(out, content, images)
    assert any("TitleButtons.png" in e and "differs from vanilla" in e for e in errors)
    assert any("outside vanilla" in e for e in errors)
    assert any("missing assets/LanguageButton.png" in e for e in errors)


def test_build_needs_texture_manifest(tmp_path):
    with pytest.raises(BuildError):
        write_pack(tmp_path / "pack", {}, tmp_path / "nothing")


def test_english_name_kept_in_name_description_rows():
    en = "Hilltop Test Farm_A made-up tooltip."
    assert english_name_kept(en, "Hilltop Test Farm_Väljamõeldud vihje.")
    assert not english_name_kept(en, "Mäefarm_Väljamõeldud vihje.")
    assert not english_name_kept("Farm_Ranching", "Farm_Ranching")
