"""tools/image_e2.py (Estonian text drawn on the clean bases, review page) on tiny synthetic PNGs, plus checks
of the recipe modules that need no game files."""

import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import image_clean
import image_e2 as e2
import image_text as it
from make_textures import Glyph, TextureError

BG = (250, 230, 190, 255)
INK = (20, 20, 20, 255)
RED = (200, 30, 0, 255)
SIZE = (48, 16)
BOX = (6, 4, 42, 11)
BASE = 9
LANGS = ("en", "de-DE")

FONT = {
    "A": [".#.", "#.#", "###", "#.#", "#.#"],
    "B": ["##.", "#.#", "##.", "#.#", "##."],
    "C": [".##", "#..", "#..", "#..", ".##"],
}


def draw(word, x0, size=SIZE, base=BASE):
    img = Image.new("RGBA", size, BG)
    px = img.load()
    x = x0
    for ch in word:
        for dy, row in enumerate(FONT[ch]):
            for dx, c in enumerate(row):
                if c == "#":
                    px[x + dx, base - 4 + dy] = INK
        x += 4
    return img


@pytest.fixture
def content(tmp_path):
    d = tmp_path / "Sprites"
    d.mkdir()
    Image.new("RGBA", SIZE, BG).save(d / "Sign.png")  # the English, already without letters (a clean base)
    draw("CAB", 10).save(d / "Sign.de-DE.png")
    return it.Content(tmp_path)


def src(word="CAB", lang="de-DE"):
    return it.Src("Sprites/Sign", lang, BOX, word, BASE, langs=LANGS, plain=True, inks=(INK,))


def recipe(word="ABC", letters=None, room=(), **kw):
    letters = letters or e2.Alphabet([src()], derive=False)
    area = it.TextArea("t", "Sprites/Sign", BOX, BASE, word, letters, langs=LANGS, **kw)
    return e2.Recipe("Sprites/Sign@6,4,36,7", area, [e2.Option(word)], room=room)


def test_alphabet_cuts_letters_and_names_their_source(content):
    cut = it.Cutter(content)
    abc = e2.Alphabet([src()], derive=False)
    assert abc(cut, "A").glyph.px[(1, -4)] == INK
    assert abc.source(cut, "B") == "de-DE CAB"
    assert abc.get(cut, "D") is None
    with pytest.raises(TextureError):
        abc(cut, "D")


def test_cols_cut_one_letter_from_absolute_columns(content):
    cut = it.Cutter(content)
    abc = e2.Alphabet([e2.Cols("X", src(), 14, 17)], derive=False)  # the A of CAB, under another name
    assert abc(cut, "X").glyph.px == abc(cut, "X").glyph.px
    assert set(abc(cut, "X").glyph.px) == set(e2.Alphabet([src()], derive=False)(cut, "A").glyph.px)


def test_build_rule_wins_over_a_cut_letter_and_can_start_from_it(content):
    cut = it.Cutter(content)

    def a_without_top(g):
        return e2.without(g("A"), [(1, -4)])  # g("A") inside A's own rule: the cut A

    def d_from_b(g):
        return e2.without(g("B"), [(1, -2)])
    abc = e2.Alphabet([src()], build={"A": ("A without its peak", a_without_top), "D": ("B open", d_from_b)},
                      derive=False)
    assert (1, -4) not in abc(cut, "A").glyph.px
    assert abc.source(cut, "A") == "built: A without its peak"
    assert abc.source(cut, "D") == "built: B open"
    assert (1, -2) not in abc(cut, "D").glyph.px


def test_build_rule_needing_a_missing_letter_fails_clearly(content):
    cut = it.Cutter(content)
    abc = e2.Alphabet([src()], build={"Q": ("from Z", lambda g: g("Z"))}, derive=False)
    with pytest.raises(TextureError, match="needs 'Z'"):
        abc(cut, "Q")


def test_swap_recolours_every_letter(content):
    cut = it.Cutter(content)
    abc = e2.Alphabet([src()], derive=False, swap={INK: RED})
    assert set(abc(cut, "C").glyph.px.values()) == {RED}


def test_option_fits_inside_the_room_and_lists_sources(content):
    cut = it.Cutter(content)
    r = recipe("ABC")
    res = e2.render_option(cut, r, r.options[0], "ABC")
    assert res.fits and res.outside == 0 and res.missing == ""
    assert res.width == 11 and dict(res.sources)["A"] == "de-DE CAB"
    assert res.same_text


def test_option_outside_a_narrow_room_does_not_fit(content):
    cut = it.Cutter(content)
    r = recipe("ABC", room=((20, 4, 28, 11),))
    res = e2.render_option(cut, r, r.options[0], "ABC")
    assert not res.fits and res.outside > 0


def test_missing_letter_is_a_red_placeholder_and_never_fits(content):
    cut = it.Cutter(content)
    r = recipe("ADA")
    res = e2.render_option(cut, r, r.options[0], "ADA")
    assert not res.fits and res.missing == "D"
    assert any(res.image.getpixel((x, y)) == e2.MISSING for y in range(SIZE[1]) for x in range(SIZE[0]))


def test_moved_decoration_is_not_counted_as_letters(content):
    cut = it.Cutter(content)
    # the de-DE "C" put back at x 0..3 (outside the room): a decoration, not a letter
    content.image("Sprites/Sign").paste(draw("C", 0), (0, 0))
    r = recipe("A", room=(BOX,), moves=(((0, 4, 4, 10), 0, 0),), clear="none")
    res = e2.render_option(cut, r, r.options[0], "A")
    assert res.outside == 0


def test_keep_option_leaves_the_english(content):
    cut = it.Cutter(content)
    r = recipe("ABC")
    res = e2.render_option(cut, r, e2.Option("keep ABC"), "ABC")
    assert res.fits and res.image.tobytes() == content.image("Sprites/Sign").tobytes()


def result(label, fits, same):
    return e2.Result(label, None, None, fits, same_text=same)


def test_status_fits_shorter_owner_and_keep_is_not_a_fit():
    assert e2.status([result("A", True, True)]) == "fits"
    assert e2.status([result("A", False, True), result("B", True, False)]) == "shorter"
    assert e2.status([result("A", False, True)]) == "owner"
    assert e2.status([result("A", False, True), result("keep X", True, False)]) == "owner"


def test_words_of_ignores_line_breaks_and_hyphenation():
    assert e2.words_of("KVALI- / TEETSED") == "KVALITEETSED"
    assert e2.words_of("Liitu meiega. / Õitse.") == "Liitu meiega. Õitse."


def test_columns_reads_rows_below_999(tmp_path):
    d = tmp_path / "Sprites"
    d.mkdir()
    draw("A", 2, size=(8, 1010), base=1004).save(d / "Tall.png")
    s = it.Src("Sprites/Tall", "en", (0, 998, 8, 1006), "A", 1004, langs=("en",), plain=True, inks=(INK,))
    g = it.Cutter(it.Content(tmp_path)).columns(s, 0, 8)
    assert isinstance(g.glyph, Glyph) and len(g.glyph.px) == 10 and g.glyph.top == -4


# --- the recipe modules (no game files needed: they only describe areas) --------------------------------------


def test_every_clean_region_has_a_recipe():
    import image_clean_inpack
    have = e2.covered(e2.recipes())  # with the copies of an area elsewhere on the sheet (TextArea.copies)
    shipped = {r.region for r in image_clean_inpack.RECIPES}  # drawn by the shipped recipes (issue #81)
    assert sorted(set(image_clean.by_region()) - have - shipped) == []


def test_option_bases_are_alternative_clean_bases():
    variants = {(r.region, r.variant) for r in image_clean.recipes() if r.variant}
    for r in e2.recipes():
        for opt in getattr(r, "options", []):
            if opt.base:
                assert any(v == opt.base and reg.split("@")[0] == r.asset for reg, v in variants), (r.region, opt.base)


def test_every_recipe_has_a_first_option_and_a_region_id():
    for r in e2.recipes():
        assert "@" in r.region
        texts = [o.text for o in r.options] if isinstance(r, e2.Recipe) else r.texts
        assert texts, r.region


# --- repeated phrases (data/phrases.json, tools/phrases.py) -------------------------------------------------------


def test_phrase_check_matches_letters_and_parts():
    import phrases
    assert phrases.matches("TÄHEPIISA / KÕRTS", "Tähepiisa kõrts")
    assert phrases.matches("Pierre'i", "Pierre'i pood")              # part of the name
    assert phrases.matches("PREERIA / KUNINGA / TEEKOND / film", "Preeria kuninga teekond")
    assert not phrases.matches("SEE ULUB / VIHMAS", "See ulub vihma käes")


def test_phrase_check_flags_glossary_and_image_differences():
    import phrases
    ps = [{"id": "x", "en": "Stardrop Saloon", "et": "Tähepiisa kõrts",
           "images": [{"region": "A@1,1,1,1"}, {"region": "B@1,1,1,1", "open": "owner"}, {"region": "C@1,1,1,1"}]}]
    rs = [e2.Auto("A@1,1,1,1", ["KÕRTS"]), e2.Auto("B@1,1,1,1", ["BAAR"])]
    diffs = phrases.check(ps, rs, [{"en": "Stardrop Saloon", "et": "Tähetilga kõrts"}])
    assert [(d.where, bool(d.open)) for d in diffs] == [("glossary", False), ("B@1,1,1,1", True), ("C@1,1,1,1", False)]


def test_every_image_phrase_matches_or_waits_for_the_owner():
    import json

    import phrases
    glossary = json.loads(phrases.GLOSSARY.read_text(encoding="utf-8"))
    bad = [str(d) for d in phrases.check(phrases.load(), e2.recipes(), glossary) if not d.open]
    assert bad == []


def test_approved_text_is_a_current_option():
    """The owner's approved text has a render that is not superseded: the first option, or, when that one was
    superseded by a later owner request (options are only appended: the page names files by option position), a
    later one."""
    import phrases
    for r in e2.recipes():
        if r.review and r.review.approved and isinstance(r, e2.Recipe):
            want = phrases.letters(r.review.approved)
            if not r.options[0].superseded:
                assert phrases.letters(r.options[0].text) == want, r.region
            assert any(phrases.letters(o.text) == want for o in r.options if not o.superseded), r.region


def test_superseded_options_do_not_count_and_blank_renders_never_fit():
    r = lambda label, fits, same=True, old="": e2.Result(label, None, None, fits, same_text=same, superseded=old)  # noqa: E731
    assert e2.status([r("OLD", True, old="owner"), r("NEW", False), r("NEW2", True, same=False)]) == "shorter"
    assert e2.status([r("OLD", True, old="owner")]) == "owner"


def test_a_move_whose_decoration_the_clean_base_removed_needs_no_clearing(tmp_path):
    """Regression (#82, Mysterium): on a clean base a moved decoration is lifted off the base by clearing the
    English, which raises for a box holding frame pixels. A base that already removed the decoration needs no
    lifting, so the render works."""
    d = tmp_path / "Sprites"
    d.mkdir()
    en = draw("CAB", 10)
    en.putpixel((20, 5), RED)  # the decoration (an ornament over a letter): moved 3 px left
    frame = (0, 0, 200, 255)
    en.putpixel((30, 4), frame)  # frame: every variant draws it, so clear="box" refuses the box
    en.save(d / "Sign.png")
    de = draw("ABC", 10)
    de.putpixel((30, 4), frame)
    de.save(d / "Sign.de-DE.png")
    cut = it.Cutter(it.Content(tmp_path))
    area = it.TextArea("t", "Sprites/Sign", BOX, BASE, "A", e2.Alphabet([src("ABC")], derive=False), langs=LANGS,
                       on_clean=True, moves=(((20, 5, 21, 6), -3, 0),))
    with pytest.raises(TextureError, match="frame pixels"):
        it.clear(cut, area, en.copy())
    base = Image.new("RGBA", SIZE, BG)  # the clean base: letters and the ornament gone
    out = it.render(cut, area, "A", base.copy(), strict=False)
    assert out.getpixel((17, 5)) == RED and out.getpixel((20, 5)) != RED
