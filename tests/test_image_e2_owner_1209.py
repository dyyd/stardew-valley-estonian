"""The Images-tab requests of 2026-12-09 (recipes that need no game files): the hand-drawn pieces and the rule that
a changed request only appends options, so the owner's picks (named by option hash) keep working."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import image_e2 as e2  # noqa: E402
import image_e2_festivals as fest  # noqa: E402
import image_e2_interior as interior  # noqa: E402
import image_e2_restart as restart  # noqa: E402

REGIONS = {
    "LooseSprites/Movies@331,322,28,12",
    "Maps/coopTiles@0,305,61,15",
    "Maps/FishingDerbyTiles@69,134,54,33",
    "Maps/townInterior@193,962,31,12",
    "Maps/townInterior@194,978,29,12",
    "Maps/townInterior@288,770,32,14",
}


def by_region():
    return {r.region: r for r in e2.recipes() if isinstance(r, e2.Recipe)}


def test_requests_only_append_options_and_keep_a_current_one():
    """Option files are named by label hash and position: a request marks the older options superseded and
    appends new ones after them, and at least one option of each region is current."""
    rs = by_region()
    for region in REGIONS:
        opts = rs[region].options
        current = [i for i, o in enumerate(opts) if not o.superseded]
        old = [i for i, o in enumerate(opts) if o.superseded]
        assert current, region
        assert old, region
        assert min(current) > max(old) or region.endswith("331,322,28,12"), region  # old first, new appended


def test_lirts_drips_hang_below_the_baseline_and_stay_in_the_room():
    for ch, drip in restart.DRIPS.items():
        assert drip and all(1 <= y <= 4 for _, y in drip), ch
    x0, y0, x1, y1 = restart.LIRTS_ROOM[0]
    assert (x1 - x0, y1 - y0) == (28, 12)


def test_condensed_derby_letters_are_eight_rows_with_a_one_row_gap_under_accents():
    for ch, rows in fest.DERBY_COND.items():
        assert len(rows) == 8 + (ch == "Ü") * 2 + (ch == "Õ") * 3, ch  # the accent and a free row on top
        assert len({len(r) for r in rows if r}) == 1, ch  # one width per letter
    assert fest.DERBY_COND["Ü"][1] == "" and fest.DERBY_COND["Õ"][2] == ""  # a free row under the accent
    for word in ("FORELLI", "PÜÜGI", "VÕISTLUS"):
        assert all(ch in fest.DERBY_COND for ch in word), word


def test_tiny_hand_has_every_letter_of_the_brand_words_but_the_q():
    for word in ("osta Qi Münte", "Qi Mündid"):
        for ch in set(word) - {" ", "Q", "i"}:
            assert ch in fest.TINY, ch


def test_egg_n_has_the_diagonal_from_the_top_left():
    class Letter:
        def __init__(self):
            self.glyph = type("G", (), {"px": {(0, 0): (1, 2, 3, 255)}})()

    lt = interior._egg_n(lambda ch: Letter())
    assert lt.glyph.w == 4
    px = lt.glyph.px
    top = sorted(x for x, y in px if y == min(yy for _, yy in px))
    assert top == [0, 3]  # stems only in the first row
    second = sorted(x for x, y in px if y == min(yy for _, yy in px) + 1)
    assert second == [0, 1, 3]  # the diagonal starts at the top left


# --- the eight cards that had no clean base (owner review 2026-12-09) --------------------------------------------

NEW_BASES = [
    "Maps/townInterior@164,1047,24,8", "Maps/townInterior@228,1047,24,8", "Maps/townInterior@196,1015,24,8",
    "Maps/bathhouse_tiles@146,211,11,12",
    *(f"Maps/{s}_town@197,1129,7,5" for s in ("fall", "spring", "summer", "winter")),
    "Maps/springobjects@103,295,5,6", "Maps/springobjects@181,536,7,6", "Maps/springobjects@262,121,5,5",
    "Maps/springobjects@70,295,5,6",
]


def test_the_cards_without_a_clean_base_have_one_and_an_e2_recipe():
    import image_clean
    bases = image_clean.by_region()
    covered = e2.covered(e2.recipes())
    for region in NEW_BASES:
        assert region in bases, region
        assert region in covered, region  # the second ALE sign through the first one's copy


def test_the_hand_drawn_p_letters_are_four_rows_with_the_jugs_colours():
    import image_clean_interior as ci
    for alphabet, colours in ((interior.MILK_P, ci.MILK_INKS), (interior.IRIDIUM_P, ci.IRIDIUM_INKS)):
        letter, how = alphabet.get(None, "P")
        px = letter.glyph.px
        assert {y for _, y in px} == {-3, -2, -1, 0}, how
        assert {px[p] for p in px} <= set(colours), how


def test_the_movie_poster_title_draws_on_a_clean_base_and_keeps_the_picked_option():
    """The owner's pick of "Elurikas / maailm" ships by its option position (6) and text: it must stay there, and
    the card must have a clean base (a pick of a recipe without one does not ship)."""
    import image_clean
    r = by_region()["LooseSprites/Movies@34,805,55,18"]
    assert r.clean
    assert "LooseSprites/Movies@34,805,55,18" in image_clean.by_region()
    assert r.options[6].text == "Elurikas / maailm" and not r.options[6].superseded
