"""Build-time normalisation of typographic punctuation the game fonts cannot draw."""

from sdvet.build import NORMALISE, normalise, shipped_rows
from sdvet.db import Store


def test_dashes_quotes_ellipsis_and_spaces_become_ascii():
    assert normalise("Avatud 09:00–17:00") == "Avatud 09:00-17:00"
    assert normalise("Üks samm — kaks sammu.") == "Üks samm - kaks sammu."
    assert normalise("Leidsid raamatu „{0}“.") == 'Leidsid raamatu "{0}".'
    assert normalise("“Tšau” ja «hei»") == '"Tšau" ja "hei"'
    assert normalise("Xbox One’i") == "Xbox One'i"
    assert normalise("Oot…") == "Oot..."
    assert normalise("1 000 g") == "1 000 g"


def test_estonian_letters_and_plain_text_are_untouched():
    text = "Õun, äädikas, öö, üks; ÕÄÖÜ. \"Tere\" - 'sina'... #$b# {0} @"
    assert normalise(text) == text


def test_every_mapped_character_is_replaced():
    out = normalise("".join(NORMALISE))
    assert not set(out) & set(NORMALISE)


def test_event_segment_gets_single_quotes_not_a_closing_double_quote():
    assert normalise("Ta ütles „tere“…", "someEvent#q3") == "Ta ütles 'tere'..."
    assert normalise("Ta ütles „tere“", "1#f2") == 'Ta ütles "tere"'


def test_shipped_rows_normalises_reviewed_and_candidate_text(tmp_path):
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/UI", "Hours", "Open 9:00AM To 5:00PM", {}, grp="ui")
    store.upsert_string("Strings/UI", "Book", "Found '{0}'.", {}, grp="ui")
    store.upsert_string("Strings/Locations", "Sign", "A sign…", {}, grp="maps")
    hours, book, sign = (store.row_id("Strings/UI", "Hours"), store.row_id("Strings/UI", "Book"),
                         store.row_id("Strings/Locations", "Sign"))
    store.add_candidate(hours, "claude-opus-5-5", "multi", "Avatud 09:00–17:00", [])
    store.add_candidate(book, "claude-opus-5-5", "multi", "Leidsid „{0}“.", [])
    store.add_review(book, "edit", "Leidsid raamatu „{0}“…", reviewer="owner-feedback")
    store.add_candidate(sign, "claude-opus-5-5", "multi", "Silt…", [])
    got = {r["key"]: text for r, text in shipped_rows(store, {"ui"})}
    assert got == {"Hours": "Avatud 09:00-17:00", "Book": 'Leidsid raamatu "{0}"...'}
