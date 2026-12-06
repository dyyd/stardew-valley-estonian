"""sdvet.textmode: the full and fallback spelling of a shipped text (issue #1). Invented text only."""

from sdvet.build import shipped_rows
from sdvet.db import Store
from sdvet.textmode import (ESTONIAN_ONLY, FALLBACK, FALLBACK_FORBIDDEN, FALLBACK_MAP, FULL, FULL_CHARS,
                            allowed_chars, fallback, normalise)


def test_full_mode_keeps_estonian_letters_and_punctuation():
    text = "Šokolaad ja žele „{0}“ või “tere”… 09:00–17:00"
    assert normalise(text) == normalise(text, mode=FULL) == text


def test_fallback_mode_spells_the_vanilla_way():
    assert normalise("Šokolaad, žele, ŠŽ", mode=FALLBACK) == "Shokolaad, zhele, ShZh"
    assert normalise("Avatud 09:00–17:00", mode=FALLBACK) == "Avatud 09:00-17:00"
    assert normalise("Leidsid raamatu „{0}“.", mode=FALLBACK) == 'Leidsid raamatu "{0}".'
    assert normalise("“Tere” ja «hei»", mode=FALLBACK) == '"Tere" ja "hei"'
    assert normalise("Xbox One’i ‘a’ ‚b'", mode=FALLBACK) == "Xbox One'i 'a' 'b'"
    assert normalise("Oot…", mode=FALLBACK) == "Oot..."
    assert normalise("a—b ‒ c − d", mode=FALLBACK) == "a-b - c - d"


def test_both_modes_replace_spaces_and_what_no_font_has():
    for mode in (FULL, FALLBACK):
        assert normalise("1 000 g x y", mode=mode) == "1 000 g x y"
        assert normalise("«a» ’b ‒ c", mode=mode) == '"a" \'b - c'


def test_em_dash_is_the_en_dash_in_full_mode():
    assert normalise("a — b—c", mode=FULL) == "a – b–c"
    assert normalise("a — b—c", mode=FALLBACK) == "a - b-c"
    assert fallback(normalise("a — b")) == normalise("a — b", mode=FALLBACK)


def test_estonian_letters_and_plain_text_are_untouched():
    text = "Õun, äädikas, öö, üks; ÕÄÖÜ. \"Tere\" - 'sina'... #$b# {0} @"
    assert normalise(text) == normalise(text, mode=FALLBACK) == text


def test_fallback_removes_every_special_character():
    out = normalise("".join(FALLBACK_MAP), mode=FALLBACK)
    assert not set(out) & FALLBACK_FORBIDDEN
    assert fallback("".join(FALLBACK_MAP)) == out
    assert set(FULL_CHARS) <= FALLBACK_FORBIDDEN and ESTONIAN_ONLY <= set(FULL_CHARS)


def test_fallback_of_full_equals_fallback_mode():
    for key in ("", "ev#q3", "1#f2"):
        text = "Ta ütles „šokk“ ja \"žanr\"… – «x» ’y’"
        assert fallback(normalise(text, key)) == normalise(text, key, FALLBACK)


def test_event_segment_gets_single_quotes_in_both_modes():
    assert normalise("Ta ütles „tere“…", "someEvent#q3") == "Ta ütles 'tere'…"
    assert normalise("Ta ütles „tere“…", "someEvent#q3", FALLBACK) == "Ta ütles 'tere'..."
    assert normalise('Ütle "šokk" \\"x\\"', "e#q1") == "Ütle 'šokk' \\\"x\\\""
    assert normalise("Ta ütles „tere“", "1#f2") == "Ta ütles „tere“"
    assert normalise("Ta ütles „tere“", "1#f2", FALLBACK) == 'Ta ütles "tere"'


def test_allowed_chars_only_with_glyphs():
    assert allowed_chars(True) == set("šžŠŽ„“”…–")
    assert allowed_chars(False) == set()


def test_shipped_rows_ship_the_full_text(tmp_path):
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/UI", "Hours", "Open 9:00AM To 5:00PM", {}, grp="ui")
    store.upsert_string("Strings/UI", "Book", "Found '{0}'.", {}, grp="ui")
    store.upsert_string("Strings/Locations", "Sign", "A sign…", {}, grp="maps")
    hours, book, sign = (store.row_id("Strings/UI", "Hours"), store.row_id("Strings/UI", "Book"),
                         store.row_id("Strings/Locations", "Sign"))
    store.add_candidate(hours, "claude-opus-5-5", "multi", "Avatud 09:00—17:00", [])
    store.add_candidate(book, "claude-opus-5-5", "multi", "Leidsid „{0}“.", [])
    store.add_review(book, "edit", "Leidsid raamatu „{0}“… ", reviewer="owner-feedback")
    store.add_candidate(sign, "claude-opus-5-5", "multi", "Silt…", [])
    got = {r["key"]: text for r, text in shipped_rows(store, {"ui"})}
    assert got == {"Hours": "Avatud 09:00–17:00", "Book": "Leidsid raamatu „{0}“… "}
    assert fallback(got["Book"]) == 'Leidsid raamatu "{0}"... '
