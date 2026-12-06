"""Look-alike letters and the misreading check (issue #45). Made-up words and tiny synthetic glyphs only."""

import json

import pytest

from sdvet import confusables as cf
from sdvet import consistency as c

# 5-row glyphs on one line box: "o" is a ring, "a" the ring with a tail, "h" has an ascender, "ö" has dots.
RING = cf.bitmap("""
.....
.###.
#...#
#...#
.###.
""")
A = cf.bitmap("""
.....
.###.
#...#
#...#
.####
""")
H = frozenset((x, y - 2) for x, y in cf.bitmap("""
#....
#....
#....
#....
####.
#...#
#...#
"""))  # rows -2..4: the ascender rises above the others' top row
OE = cf.bitmap("""
.#.#.
.###.
#...#
#...#
.###.
""")
X = cf.bitmap("""
.....
#...#
.#.#.
.#.#.
#...#
""")


def test_bitmap_and_pixel_scale():
    assert cf.bitmap(["#.", ".#"]) == {(0, 0), (1, 1)}
    double = frozenset((2 * x + dx, 2 * y + dy) for x, y in A for dx in (0, 1) for dy in (0, 1))
    assert cf.pixel_scale({"a": double}) == 2
    assert cf.normalise({"a": double, "o": frozenset((2 * x + dx, 2 * y + dy) for x, y in RING
                                                     for dx in (0, 1) for dy in (0, 1))}) == {"a": A, "o": RING}
    assert cf.pixel_scale({"a": A}) == 1


def test_similarity_is_iou_with_a_small_sideways_shift():
    assert cf.similarity(RING, RING) == 1.0
    assert cf.similarity(RING, frozenset((x + 3, y) for x, y in RING)) == 1.0  # position does not matter
    assert cf.similarity(A, RING) == pytest.approx(10 / 11)
    assert cf.similarity(X, RING) < 0.5
    assert cf.similarity(RING, frozenset()) == 0.0


def test_score_pairs_skips_other_extents_and_bare_accent_pairs():
    glyphs = {"a": A, "o": RING, "h": H, "ö": OE, "õ": OE, "x": X}
    pairs = {(p.a, p.b) for p in cf.score_pairs(glyphs)}
    assert ("a", "o") in pairs and ("a", "x") in pairs
    assert not {("h", "o"), ("a", "h")} & pairs  # ascender: different rows
    assert ("o", "ö") not in pairs  # same letter plus a mark
    assert ("õ", "ö") in pairs  # two different marks are compared
    assert [str(p) for p in cf.confusable(glyphs, 0.8)] == ["õ/ö 1.00", "a/o 0.91"]


def test_upper_and_lower_case_are_compared_separately():
    pairs = cf.score_pairs({"a": A, "O": RING})
    assert pairs == []


def test_pairs_file_round_trip(tmp_path):
    data = cf.pairs_data({"FontA": {"a": A, "o": RING, "x": X}}, 0.8)
    assert data == {"threshold": 0.8, "fonts": {"FontA": [["a", "o", 0.909]]}}
    path = tmp_path / "pairs.json"
    path.write_text(cf.dump_pairs(data), encoding="utf-8")
    assert json.loads(path.read_text(encoding="utf-8")) == data
    assert cf.load_pairs(path) == {"FontA": [cf.Pair("a", "o", 0.909)]}
    assert cf.load_pairs(tmp_path / "missing.json") == {}


def test_load_spritefont_and_spritetext_from_synthetic_files(tmp_path):
    from PIL import Image

    (tmp_path / "Fonts").mkdir()
    (tmp_path / "LooseSprites").mkdir()
    img = Image.new("RGBA", (16, 8), (0, 0, 0, 0))
    for x, y in A:
        img.putpixel((x, y), (255, 255, 255, 255))
    for x, y in RING:
        img.putpixel((8 + x, y), (255, 255, 255, 255))
    img.save(tmp_path / "Fonts" / "SmallFont.png")
    glyph = lambda c, x: {"Character": c, "BoundsInTexture": {"X": x, "Y": 0, "Width": 5, "Height": 5},  # noqa: E731
                          "Cropping": {"X": 1, "Y": 3, "Width": 5, "Height": 9}}
    (tmp_path / "Fonts" / "SmallFont.json").write_text(json.dumps(
        {"Characters": ["a", "o"], "Glyphs": {"a": glyph("a", 0), "o": glyph("o", 8)}}), encoding="utf-8")
    g = cf.load_spritefont(tmp_path, "SmallFont")
    assert g["a"] == frozenset((x + 1, y + 3) for x, y in A) and set(g) == {"a", "o"}

    sheet = Image.new("RGBA", (128, 16 * 6), (0, 0, 0, 0))
    for ch, bm in (("a", A), ("o", RING)):
        n = ord(ch) - 32
        for x, y in bm:
            sheet.putpixel((n * 8 % 128 + x, n * 8 // 128 * 16 + y), (80, 20, 10, 255))  # dark ink
        sheet.putpixel((n * 8 % 128 + 7, n * 8 // 128 * 16 + 15), (230, 150, 80, 255))  # light shadow: not ink
    sheet.save(tmp_path / "LooseSprites" / "font_bold.png")
    st = cf.load_spritetext(tmp_path, "font_bold")
    assert st["a"] == A and st["o"] == RING and "b" not in st


def test_parse_words():
    w = cf.parse_words("# comment\nblax- blaxes  # trailing comment\nzug, zugs\n!blox\n")
    assert w.words == {"blax", "blaxes", "zug", "zugs"}
    assert w.heads == {"blax"} and w.accepted == {"blox"}
    assert not cf.parse_words("# nothing\n")


AO = cf.lookalikes([cf.Pair("a", "o", 0.9), cf.Pair("u", "o", 0.8), cf.Pair("P", "R", 0.8)])
WORDS = cf.parse_words("blax- zug zuga Pip")


def test_misreadings_whole_words_case_and_swap_limit():
    assert [m.reads_as for m in cf.misreadings("blox", WORDS, AO)] == ["blax"]
    assert cf.misreadings("Blox", WORDS, AO)[0].swaps == (("o", "a"),)
    assert [m.reads_as for m in cf.misreadings("zog", WORDS, AO)] == ["zug"]
    assert cf.misreadings("zoga", WORDS, AO)[0].reads_as == "zuga"
    assert cf.misreadings("Rip", WORDS, AO)[0].swaps == (("R", "P"),)
    assert cf.misreadings("rip", WORDS, AO) == []  # no lower-case r/p pair
    assert cf.misreadings("blax", WORDS, AO) == []  # on the list itself
    assert cf.misreadings("blix", WORDS, AO) == []  # i is not like a
    assert cf.misreadings("zoo", cf.parse_words("zua"), AO, max_swaps=1) == []
    assert cf.misreadings("zoo", cf.parse_words("zua"), AO, max_swaps=2)[0].swaps == (("o", "u"), ("o", "a"))


def test_misreadings_compound_heads():
    assert [m.reads_as for m in cf.misreadings("bloxtower", WORDS, AO)] == ["blax…"]
    assert cf.misreadings("bloxto", WORDS, AO) == []  # too short a rest: not a compound
    assert cf.misreadings("zogtower", WORDS, AO) == []  # zug is not marked as a compound head
    assert cf.misreadings("blaxtower", WORDS, AO) == []  # starts with the listed word itself


def test_best_prefers_whole_words_then_longer_then_fewer_swaps():
    m = lambda r, n: cf.Misreading("w", r, (("o", "a"),) * n)  # noqa: E731
    assert cf.best([m("blax…", 1), m("blaxes", 2)]).reads_as == "blaxes"
    assert cf.best([m("zug", 2), m("zug", 1)]).swaps == (("o", "a"),)
    assert cf.best([]) is None


@pytest.mark.parametrize("asset,key,loc", [
    ("Strings/BundleNames", "Blorp's", cf.SPRITE_TEXT),
    ("Data/Bundles", "Pantry\\/0#f6", cf.SPRITE_TEXT),
    ("Data/Bundles", "Pantry\\/0#f0", cf.UNKNOWN),
    ("Data/mail", "someLetter", cf.SPRITE_TEXT),
    ("Data/Quests", "7#f1", cf.SPRITE_TEXT),
    ("Strings/SpecialOrderStrings", "Blorp_Name", cf.SPRITE_TEXT),
    ("Characters/Dialogue/Blorp", "Mon", cf.DIALOGUE),
    ("Data/Events/Town", "1#q0", cf.DIALOGUE),
    ("Data/Festivals/FestivalDates", "spring1", cf.UNKNOWN),
    ("Strings/Objects", "Blorp_Name", cf.TOOLTIP),
    ("Data/hats", "1#f1", cf.TOOLTIP),
    ("Strings/UI", "Anything", cf.UNKNOWN),
])
def test_location(asset, key, loc):
    assert cf.location(asset, key) == loc


PAIRS = {"font_bold": [cf.Pair("a", "o", 0.8)], "font_colored": [cf.Pair("a", "o", 0.8)],
         "SpriteFont1": [cf.Pair("u", "o", 0.9)], "SmallFont": [], "tinyFont": [cf.Pair("i", "l", 0.8)]}


def test_checker_uses_the_fonts_of_the_location():
    ch = cf.Checker(cf.parse_words("blax zug blaxzug"), PAIRS)
    hits = ch.line(1, "Strings/BundleNames", "X", "Blox $h zog")
    assert [(h.misreading.word, h.misreading.reads_as, h.fonts) for h in hits] == [
        ("Blox", "blax", ("font_bold", "font_colored"))]  # u/o is a SpriteFont1 pair: not in SpriteText
    assert [h.misreading.reads_as for h in ch.line(2, "Characters/Dialogue/X", "Mon", "Blox zog")] == ["zug"]
    unknown = ch.line(3, "Strings/UI", "X", "blox zog")
    assert {(h.misreading.reads_as, h.fonts) for h in unknown} == {("blax", ("font_bold", "font_colored")),
                                                                   ("zug", ("SpriteFont1",))}
    # one misreading never mixes swaps from two fonts: o→a is SpriteText, o→u SpriteFont1
    assert ch.line(4, "Strings/UI", "X", "bloxzog") == []


def test_checker_load(tmp_path):
    (tmp_path / "w.txt").write_text("blax\n", encoding="utf-8")
    (tmp_path / "p.json").write_text(cf.dump_pairs({"threshold": 0.8, "fonts": {"font_bold": [["a", "o", 0.8]]}}),
                                     encoding="utf-8")
    assert cf.Checker.load(tmp_path / "w.txt", tmp_path / "p.json") is not None
    assert cf.Checker.load(tmp_path / "none.txt", tmp_path / "p.json") is None
    assert cf.Checker.load(tmp_path / "w.txt", tmp_path / "none.json") is None


def _rows(*items):
    return [({"id": i, "asset": a, "key": "k", "en": en}, et) for i, (a, en, et) in enumerate(items, 1)]


def test_consistency_reports_confusable_words():
    ch = cf.Checker(cf.parse_words("blax- !blox"), PAIRS)
    rep = c.check(_rows(("Strings/BundleNames", "Blob's", "Blox"),
                        ("Data/mail", "A blob tower", "Bloxtorn ja muud"),
                        ("Strings/BundleNames", "Brick's", "Brick")), [], ch)
    found = sorted((f.kind, f.term, f.expected, tuple(f.ids), f.explained) for f in rep.findings)
    assert found == [("confusable", "Blox", "blax", (1,), True),  # accepted with !blox
                     ("confusable", "Bloxtorn", "blax…", (2,), False)]
    assert rep.by_row() == {2: ["'Bloxtorn' can be misread as 'blax…' (SpriteText: o→a in font_bold/font_colored)"]}
    assert "confusable 1" in rep.summary() and "1 explained" in rep.summary()
    assert c.check(_rows(("Strings/BundleNames", "Blob's", "Bloxtorn")), []).findings == []  # no checker: skipped


def test_real_data_files():
    pairs = cf.load_pairs()
    assert set(pairs) == set(cf.FONTS)
    for font in ("font_bold", "SpriteFont1", "SmallFont"):  # the pair the owner misread (issue #45)
        assert any({p.a, p.b} == {"a", "o"} for p in pairs[font])
    words = cf.load_words()
    assert {"kaka", "kakk", "pask", "perse", "sitt", "pissi"} <= words.words and "kaka" in words.heads
    assert all(w == w.lower() and " " not in w for w in words.words)
