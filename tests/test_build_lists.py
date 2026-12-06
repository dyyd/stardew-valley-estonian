"""Strings/credits is a JSON list of strings: the build patches it with Entries keyed the way Content Patcher keys a
list of strings (the string itself, or "#N"). Synthetic credits only."""

import json
from collections import Counter

from cpsim import apply_list_patch

from sdvet.build import (
    COMMON,
    FALLBACK,
    FULL,
    collect,
    list_keys,
    list_mode_edits,
    list_view,
    validate,
)
from sdvet.db import Store
from sdvet.extract import extract

CREDITS = [
    "[image] LooseSprites\\logo 0 0 1 1 3",
    "",
    "[3]Gardening:",
    "Ann Example",
    "",
    "[3]Chocolate tasting:",
    "Bo Sample (Finnish)",
    "Ann Example",
    "",
    "[link] https://example.invalid Home Page",
    "[1]Bye now <",
]
ET = {
    "2": "[3] Aiandus:",               # glued back to the tag
    "3": "Ann Example",                # a name: identical, not shipped
    "5": "[3]Šokolaadi maitsmine:",    # š: full and fallback texts differ
    "6": "Bo Sample (soome keel)",
    "9": "[link] https://example.invalid Koduleht",
    "10": "[1]Nägemist <",
}


def make(tmp_path, credits=CREDITS, et=ET):
    content = tmp_path / "content"
    (content / "Strings").mkdir(parents=True)
    (content / "Strings" / "credits.json").write_text(json.dumps(credits, ensure_ascii=False), encoding="utf-8")
    store = Store(tmp_path / "s.db")
    extract(content, store)
    for k, t in et.items():
        store.replace_candidate(store.row_id("Strings/credits", k), "claude-opus-5-5", "eng", t, [])
    return store, content


def apply_modes(original, edits, mode):
    out = apply_list_patch(original, edits.get(COMMON, {}))
    return apply_list_patch(out, edits.get(mode, {}))


def test_list_keys_use_the_string_unless_cp_could_not_find_it_by_value():
    data = ["", "Head:", "Name", "", "Name", "#3", "Other:"]
    assert list_keys(data) == ["#0", "Head:", "#2", "#3", "#4", "#5", "Other:"]
    assert list_keys(data, {"Other:"}) == ["#0", "Head:", "#2", "#3", "#4", "#5", "#6"]
    assert list_view(data)["Head:"] == "Head:" and list_view(data)["#2"] == "Name" and "Name" not in list_view(data)


def test_credits_become_entries_keyed_by_the_english_line(tmp_path):
    store, content = make(tmp_path)
    edits, skipped, _ = collect(store, content, {"ui"})
    assert edits["Strings/credits"] == {
        COMMON: {"Entries": {"[3]Gardening:": "[3]Aiandus:", "Bo Sample (Finnish)": "Bo Sample (soome keel)",
                             "[link] https://example.invalid Home Page": "[link] https://example.invalid Koduleht",
                             "[1]Bye now <": "[1]Nägemist <"}},
        FULL: {"Entries": {"[3]Chocolate tasting:": "[3]Šokolaadi maitsmine:"}},
        FALLBACK: {"Entries": {"[3]Chocolate tasting:": "[3]Shokolaadi maitsmine:"}},
    }
    assert skipped["credits name"] == 1 and not any("list asset" in k for k in skipped)
    full = apply_modes(CREDITS, edits["Strings/credits"], FULL)
    assert len(full) == len(CREDITS) and full[3] == full[7] == "Ann Example" and full[0] == CREDITS[0]
    assert full[5] == "[3]Šokolaadi maitsmine:" and full[6] == "Bo Sample (soome keel)"
    assert apply_modes(CREDITS, edits["Strings/credits"], FALLBACK)[5] == "[3]Shokolaadi maitsmine:"


def test_names_links_and_sprites_are_never_changed(tmp_path):
    et = {"0": "[image] LooseSprites\\logo 0 0 1 1 4", "6": "Bo Näidis (soome keel)",
          "9": "[link] https://muu.invalid Koduleht"}
    store, content = make(tmp_path, et=et)
    edits, skipped, _ = collect(store, content, {"ui"})
    assert "Strings/credits" not in edits
    assert skipped == Counter({"credits sprite command": 1, "credits name changed": 1, "credits link changed": 1,
                               "no candidate": 5})


def test_a_duplicate_or_shadowed_line_is_named_by_position():
    original = ["[3]A:", "Same", "Same", "[3]B:"]
    rows = [("1", "Same", "Sama", "Sama"), ("0", "[3]A:", "[3]B:", "[3]B:"), ("3", "[3]B:", "[3]C:", "[3]C:")]
    edits = list_mode_edits("Strings/credits", original, rows, Counter())
    assert edits == {COMMON: {"Entries": {"#1": "Sama", "[3]A:": "[3]B:", "#3": "[3]C:"}}}
    assert apply_list_patch(original, edits[COMMON]) == ["[3]B:", "Sama", "Same", "[3]C:"]


def test_a_line_that_moved_since_extraction_is_skipped():
    skipped = Counter()
    assert list_mode_edits("Strings/credits", ["New:", "[3]A:"], [("0", "[3]A:", "[3]X:", "[3]X:")], skipped) == {}
    assert skipped == Counter({"Strings/credits line moved": 1})


def pack(tmp_path, entries):
    content, out = tmp_path / "content", tmp_path / "pack"
    (content / "Strings").mkdir(parents=True)
    (content / "Strings" / "credits.json").write_text(json.dumps(CREDITS), encoding="utf-8")
    (out / "assets" / "data").mkdir(parents=True)
    (out / "content.json").write_text(json.dumps({"Format": "2.9.0", "Changes": [
        {"Action": "Include", "FromFile": "assets/data/x.json"}]}), encoding="utf-8")
    (out / "assets" / "data" / "x.json").write_text(json.dumps({"Changes": [
        {"Action": "EditData", "Target": "Strings/credits", "When": {"Language": "et"}, "Entries": entries}]}),
        encoding="utf-8")
    return out, content


def test_validate_accepts_list_entries_by_string_or_position(tmp_path):
    errors, counts = validate(*pack(tmp_path, {"[3]Gardening:": "[3]Aiandus:", "#1": "", "#7": "Ann Example"}))
    assert errors == [] and counts == {"Strings/credits": 3}


def test_validate_rejects_bad_list_entries(tmp_path):
    errors, _ = validate(*pack(tmp_path, {
        "Ann Example": "x", "#99": "x", "[3]Gardening:": "Aiandus:", CREDITS[0]: "[image] x",
        CREDITS[9]: "[link] https://muu.invalid Koduleht", "Bo Sample (Finnish)": "[3]Chocolate tasting:",
        "[3]Chocolate tasting:": "[3]Maitsmine:"}))
    assert sorted(errors) == sorted([
        "Strings/credits/Ann Example: key not in English asset",
        "Strings/credits/#99: key not in English asset",
        "Strings/credits/[3]Gardening:: markup changed",
        f"Strings/credits/{CREDITS[0]}: sprite command edited",
        f"Strings/credits/{CREDITS[9]}: markup changed",
        "Strings/credits/[3]Chocolate tasting:: a translated line equals this key",
    ])
