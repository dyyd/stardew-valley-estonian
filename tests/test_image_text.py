"""tools/image_text.py (letters cut from official variants, drawn into small areas) on tiny synthetic PNGs."""

import json
import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import image_text as it
import make_textures as mt

from sdvet.build import LANG, texture_changes

BG = (250, 230, 190, 255)
FRAME = (90, 40, 40, 255)
INK = (20, 20, 20, 255)
SHADE = (120, 110, 100, 255)
RED = (200, 30, 0, 255)
RED_SHADE = (120, 20, 0, 255)

# 3x5 letters: "#" ink, "+" shade
FONT = {
    "A": [".#.", "#+#", "###", "#.#", "#.#"],
    "B": ["##.", "#.#", "##+", "#.#", "##."],
    "C": [".##", "#..", "#..", "#..", ".##"],
    "D": ["##.", "#.#", "#.#", "#.#", "##."],
    "!": ["#", "#", "#", ".", "#"],
}
SIZE = (48, 16)
BOX = (6, 4, 42, 11)    # inside the frame, rows 4..10
BASE = 9                # bottom row of the letters


def draw(word, x0, colours=(INK, SHADE), bg=BG):
    img = Image.new("RGBA", SIZE, bg)
    px = img.load()
    for x in range(SIZE[0]):  # frame: identical in every variant
        px[x, 1] = FRAME
        px[x, 13] = FRAME
    for y in range(SIZE[1]):
        px[3, y] = FRAME
        px[44, y] = FRAME
    x = x0
    for ch in word:
        rows = FONT[ch]
        for dy, row in enumerate(rows):
            for dx, c in enumerate(row):
                if c != ".":
                    px[x + dx, BASE - 4 + dy] = colours[0] if c == "#" else colours[1]
        x += len(rows[0]) + 1
    return img


@pytest.fixture
def content(tmp_path):
    d = tmp_path / "Sprites"
    d.mkdir()
    draw("AB", 20).save(d / "Sign.png")                       # English
    draw("CAB", 10).save(d / "Sign.de-DE.png")
    draw("DC!", 12).save(d / "Sign.fr-FR.png")
    draw("BAD", 8, colours=(RED, RED_SHADE)).save(d / "Sign.es-ES.png")
    return tmp_path


def src(lang, word, box=BOX):
    return it.Src("Sprites/Sign", lang, box, word, BASE, langs=("en", "de-DE", "fr-FR", "es-ES"))


def letters(cut, ch):
    table = {"A": src("de-DE", "CAB"), "B": src("de-DE", "CAB"), "C": src("de-DE", "CAB"), "D": src("fr-FR", "DC!"),
             "!": src("fr-FR", "DC!")}
    return cut.letter(table[ch], ch)


def area(**kw):
    args = {"id": "sign", "asset": "Sprites/Sign", "box": BOX, "base": BASE, "word": "DAB!", "letters": letters,
            "langs": ("en", "de-DE", "fr-FR", "es-ES")}
    args.update(kw)
    return it.TextArea(**args)


def pixels(img):
    return {(x, y): img.getpixel((x, y)) for y in range(img.height) for x in range(img.width)}


def test_cut_pairs_glyphs_with_the_letters_of_the_word(content):
    cut = it.Cutter(it.Content(content))
    gs = cut.glyphs(src("de-DE", "CAB"))
    assert [g.w for g in gs] == [3, 3, 3]
    a = cut.letter(src("de-DE", "CAB"), "A").glyph
    # rows relative to the baseline, the shade kept
    assert a.px[(1, -4)] == INK and a.px[(1, -3)] == SHADE and (0, 0) in a.px and (1, 0) not in a.px


def test_cut_refuses_a_word_that_does_not_match_the_glyphs(content):
    cut = it.Cutter(it.Content(content))
    with pytest.raises(mt.TextureError, match="3 glyphs"):
        cut.glyphs(src("de-DE", "CABA"))
    with pytest.raises(mt.TextureError, match="not in"):
        cut.letter(src("de-DE", "CAB"), "D")


def test_render_changes_only_the_box_and_draws_the_word_centred(content):
    c = it.Content(content)
    cut = it.Cutter(c)
    en = c.image("Sprites/Sign")
    out = it.render(cut, area())
    a, b = pixels(en), pixels(out)
    x0, y0, x1, y1 = BOX
    outside = [p for p in a if a[p] != b[p] and not (x0 <= p[0] < x1 and y0 <= p[1] < y1)]
    assert outside == []
    # the English "AB" is gone, "DAB!" (3+1+3+1+3+1+1 = 13 px) sits centred on the English text (x 20..26)
    ink = sorted(x for (x, y), col in b.items() if col == INK)
    assert min(ink) == round(23.5 - 13 / 2) and max(ink) == min(ink) + 12
    assert all(b[(x, y)] in (BG, INK, SHADE) for y in range(y0, y1) for x in range(x0, x1))


def test_patches_cover_the_box_and_each_copy(content):
    cut = it.Cutter(it.Content(content))
    # a copy one pixel to the right still fits inside the frame
    parts = it.patches(cut, area(copies=((1, 0),)))
    assert [box for _, box in parts] == [BOX, (7, 4, 43, 11)]
    assert all(img.size == (36, 7) for img, _ in parts)


def test_word_that_does_not_fit_is_refused_unless_previewing(content):
    cut = it.Cutter(it.Content(content))
    small = area(box=(16, 4, 30, 11))
    with pytest.raises(mt.TextureError, match="does not fit"):
        it.render(cut, small, "DABDAB")
    img = it.render(cut, small, "DABDAB", strict=False)  # preview of an owner alternative
    assert img.size == SIZE


def test_box_holding_frame_pixels_is_refused(content):
    cut = it.Cutter(it.Content(content))
    with pytest.raises(mt.TextureError, match="frame pixels"):
        it.render(cut, area(box=(2, 4, 42, 11)))


def test_rank_recolour_maps_body_to_body_and_shade_to_shade(content):
    cut = it.Cutter(it.Content(content))

    def red_letters(cut, ch):
        return cut.letter(src("es-ES", "BAD"), ch)
    out = pixels(it.render(cut, area(word="AB", letters=red_letters, recolour="rank")))
    colours = {col for (x, y), col in out.items() if BOX[0] <= x < BOX[2] and BOX[1] <= y < BOX[3]}
    assert colours == {BG, INK, SHADE}


def test_blend_keeps_the_mix_between_background_and_ink():
    assert it.blend(INK, BG, INK, (0, 0, 0, 255), (255, 255, 255, 255)) == (255, 255, 255, 255)
    mid = tuple((a + b) // 2 for a, b in zip(BG[:3], INK[:3])) + (255,)
    out = it.blend(mid, BG, INK, (0, 0, 0, 255), (200, 200, 200, 255))
    assert all(abs(v - 100) <= 2 for v in out[:3])


def test_pieces_union_and_mirror(content):
    cut = it.Cutter(it.Content(content))
    b = cut.letter(src("de-DE", "CAB"), "B")
    stem = it.part(b, cols=(0, 1))
    assert {x for x, _ in stem.glyph.px} == {0} and len(stem.glyph.px) == 5
    m = it.mirror(b)
    assert m.glyph.px[(2, -4)] == INK and (0, -4) not in m.glyph.px
    e = it.union((stem, 0, 0), (it.part(b, rows=(0, 1)), 0, 0))
    assert e.glyph.w == 2 and (1, 0) in e.glyph.px


def test_write_text_areas_makes_editimage_entries_for_the_build(content, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    pending = area(id="pending", owner=("ABC", "AB"))
    entries = mt.write_text_areas(content, out, [area(copies=((1, 0),)), pending])
    assert entries == [
        {"file": "Text_sign.png", "target": "Sprites/Sign", "action": "EditImage", "area": [6, 4, 36, 7],
         "size": [36, 7]},
        {"file": "Text_sign.png", "target": "Sprites/Sign", "action": "EditImage", "area": [7, 4, 36, 7],
         "size": [36, 7]},
    ]
    assert Image.open(out / "Text_sign.png").size == (36, 7)
    assert not (out / "Text_pending.png").exists()
    patches = texture_changes(json.loads(json.dumps(entries)))
    assert patches[0] == {"Action": "EditImage", "Target": "Sprites/Sign", "FromFile": "assets/Text_sign.png",
                          "ToArea": {"X": 6, "Y": 4, "Width": 36, "Height": 7}, "PatchMode": "Replace",
                          "When": {"Language": LANG}}
    assert patches[1]["ToArea"]["X"] == 7


def test_patch_applied_to_the_english_sheet_reproduces_the_render(content, tmp_path):
    """Pasting the patch at its ToArea (what Content Patcher's EditImage does) gives the rendered image."""
    c = it.Content(content)
    cut = it.Cutter(c)
    (img, box), = it.patches(cut, area())
    sheet = c.image("Sprites/Sign").copy()
    sheet.paste(img, box[:2])
    assert pixels(sheet) == pixels(it.render(cut, area()))


def test_frame_background_ignores_text_even_when_text_dominates_a_row(content):
    c = it.Content(content)
    f = it.Frame(c, "Sprites/Sign", BOX, ("en", "de-DE", "fr-FR", "es-ES"))
    assert f.bg(c.image("Sprites/Sign")) == [BG] * (BOX[3] - BOX[1])
    assert set(f.bg(c.image("Sprites/Sign"), banded=True)) == {BG}


def drawn(**kw):
    args = {"id": "drawn", "asset": "Sprites/Sign", "box": (20, 4, 24, 7), "origin": (20, 4),
            "rows": ("#+#.", ".#..", ".#.."), "colours": {"#": (3, 1), "+": (6, 2)}}
    args.update(kw)
    return it.DrawnArea(**args)


def test_drawn_area_paints_its_pattern_in_colours_taken_from_the_sheet(content):
    c = it.Content(content)
    cut = it.Cutter(c)
    en = pixels(c.image("Sprites/Sign"))
    out = pixels(it.render(cut, drawn()))
    assert out[(20, 4)] == FRAME and out[(21, 4)] == BG and out[(21, 5)] == FRAME  # (3,1) frame, (6,2) background
    assert out[(23, 4)] == (0, 0, 0, 0)  # "." is transparent: the old letter pixels are gone
    assert [p for p in en if en[p] != out[p] and not (20 <= p[0] < 24 and 4 <= p[1] < 7)] == []
    (img, box), = it.patches(cut, drawn())
    assert box == (20, 4, 24, 7) and img.size == (4, 3)


def test_drawn_area_refuses_a_pattern_outside_its_box_or_an_unknown_colour(content):
    cut = it.Cutter(it.Content(content))
    with pytest.raises(mt.TextureError, match="outside"):
        it.render(cut, drawn(origin=(21, 4)))
    with pytest.raises(mt.TextureError, match="colour"):
        it.render(cut, drawn(rows=("#x",)))


def test_write_text_areas_ships_drawn_areas(content, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    entries = mt.write_text_areas(content, out, [drawn()])
    assert entries == [{"file": "Text_drawn.png", "target": "Sprites/Sign", "action": "EditImage",
                        "area": [20, 4, 4, 3], "size": [4, 3]}]


def test_moves_paint_english_decoration_elsewhere_in_the_box(content):
    """A decoration of the English image (here its "A") moved to make room, as official variants move birds."""
    c = it.Content(content)
    cut = it.Cutter(c)
    en = pixels(c.image("Sprites/Sign"))
    a_box = (20, 5, 23, 10)  # the English "A" at x 20..22
    out = pixels(it.render(cut, area(word="B", clear="box", centre=36, moves=((a_box, -13, 0),))))
    assert all(out[(x - 13, y)] == en[(x, y)] for y in range(5, 10) for x in range(20, 23))
    with pytest.raises(mt.TextureError, match="leaves the box"):
        it.render(cut, area(word="B", clear="box", centre=36, moves=((a_box, -16, 0),)))


def test_bg_box_measures_colours_in_a_smaller_box_with_the_same_rows(content):
    cut = it.Cutter(it.Content(content))
    wide = area(box=(5, 4, 43, 11), bg_box=BOX, clear="text")  # reaches the columns next to the frame
    out = pixels(it.render(cut, wide))
    assert all(out[(x, y)] in (BG, INK, SHADE) for y in range(4, 11) for x in range(6, 42))
    with pytest.raises(mt.TextureError, match="rows"):
        it.render(cut, area(bg_box=(6, 5, 42, 11)))


# --- phase B: left-aligned form lines with a dotted leader -------------------------------------------------------


@pytest.fixture
def form(tmp_path):
    """A form line: a word, then a leader (every 3rd column of the baseline, the same in every variant) up to a
    price column at x 40."""
    d = tmp_path / "Sprites"
    d.mkdir()
    for lang, word, x0 in (("en", "AB", 7), ("de-DE", "CAB", 8), ("fr-FR", "DC!", 9)):
        img = draw(word, x0)
        px = img.load()
        for x in range(13 if lang == "en" else 19, 41, 3):  # leader: shared from x 19 on
            if x >= 19 or lang == "en":
                px[x, BASE] = INK
        img.save(d / ("Sign.png" if lang == "en" else f"Sign.{lang}.png"))
    return tmp_path


def form_area(word, **kw):
    args = {"id": "form", "asset": "Sprites/Sign", "box": (6, 4, 42, 11), "base": BASE, "word": word,
            "letters": letters, "langs": ("en", "de-DE", "fr-FR"), "left": 7, "leader": (BASE, 3, 40)}
    args.update(kw)
    return it.TextArea(**args)


def test_form_line_is_left_aligned_and_the_leader_follows_the_word(form):
    cut = it.Cutter(it.Content(form))
    out = it.render(cut, form_area("DABA"))  # 4 letters: 3*4 + 3 = 15 px, columns 7..21
    b = pixels(out)
    word_cols = sorted({x for (x, y), c in b.items() if c in (INK, SHADE) and 4 <= y < BASE})
    assert word_cols[0] == 7 and word_cols[-1] == 21
    dots = sorted(x for x in range(6, 42) if b[(x, BASE)] == INK and x > 21)
    # every 3rd column from the last dot (40) back to LEADER_GAP columns after the word
    assert dots == list(range(40, 21 + it.LEADER_GAP - 1, -3))[::-1]
    assert dots[0] - 21 >= it.LEADER_GAP


def test_form_line_shorter_word_gets_a_longer_leader(form):
    cut = it.Cutter(it.Content(form))
    b = pixels(it.render(cut, form_area("D")))  # 3 px, columns 7..9
    dots = sorted(x for x in range(10, 42) if b[(x, BASE)] == INK)
    assert dots[0] == 13 and dots[-1] == 40


def test_leader_row_is_the_only_frame_a_box_may_clear(form):
    cut = it.Cutter(it.Content(form))
    with pytest.raises(mt.TextureError, match="frame pixels"):
        it.render(cut, form_area("D", leader=None))


# --- phase C: engraved plates, flat signs, seasonal colours -------------------------------------------------------


def test_segment_by_ink_gives_the_bevel_to_the_letter_on_its_right():
    K, H = INK, SHADE
    # two 1-px stems at x 1 and x 3, a bevel pixel at x 0 and one at x 2 (as near to both stems: a tie)
    px = {(1, 0): K, (1, 1): K, (3, 0): K, (3, 1): K, (0, 1): H, (2, 0): H}
    gs = it.segment_by_ink(px)
    assert len(gs) == 2
    assert sorted(gs[0].px) == [(0, 1), (1, 0), (1, 1)]
    assert sorted(gs[1].px) == [(0, 0), (1, 0), (1, 1)]  # x 2, 3 moved to 0, 1


def test_plain_source_keeps_strokes_every_variant_shares(content):
    cut = it.Cutter(it.Content(content))
    # en and de draw the same "A" pixels at x 20..22 vs 14..16: with plain=True nothing is compared
    s = it.Src("Sprites/Sign", "en", (18, 4, 30, 11), "AB", BASE, plain=True)
    assert [g.w for g in cut.glyphs(s)] == [3, 3]


def test_plate_clear_ignores_shared_pixels_and_remap_swaps_colours(content):
    cut = it.Cutter(it.Content(content))
    out = it.render(cut, area(word="A", clear="plate", remap=((INK, RED),), bg_at=(8, 6)))
    b = pixels(out)
    x0, y0, x1, y1 = BOX
    inside = {b[(x, y)] for y in range(y0, y1) for x in range(x0, x1)}
    assert inside == {BG, RED, SHADE}


def test_opaque_drawn_area_paints_over_the_sheet(content):
    c = it.Content(content)
    d = it.DrawnArea("t", "Sprites/Sign", (20, 5, 23, 7), (20, 5), ("ab.", "ba."), {"a": (3, 1), "b": (0, 0)},
                     opaque=True)
    out = d.paint(c.image("Sprites/Sign"))
    assert out.getpixel((22, 5)) == c.image("Sprites/Sign").getpixel((22, 5))  # "." keeps the sheet
    assert out.getpixel((20, 5)) == FRAME and out.getpixel((21, 5)) == BG


def test_challenge_rows_are_ten_letters_one_pixel_apart():
    import image_areas_c as c
    rows = c.challenge_rows()
    assert len(rows) == 11 and {len(r) for r in rows} == {39}
    assert rows[0][4:7] == "b.b" and rows[1] == "." * 39  # Ä's dots, an empty row


def test_lines_set_each_part_of_the_word_on_its_own_baseline(content):
    cut = it.Cutter(it.Content(content))
    box = (6, 2, 42, 13)
    out = pixels(it.render(cut, area(box=box, word="A / B", clear="plate", bg_at=(8, 6),
                                     lines=((6, 15.5), (12, 30.5)))))
    ink = {p for p, c in out.items() if c == INK and box[1] <= p[1] < box[3] and box[0] <= p[0] < box[2]}
    # A (3 px) centred on x 15.5: columns 14..16, rows 2..6; B on x 30.5: columns 29..31, rows 8..12
    assert {x for x, y in ink if y <= 6} == {14, 15, 16} and {y for x, y in ink if x <= 16} == {2, 3, 4, 5, 6}
    assert {x for x, y in ink if y >= 8} == {29, 30, 31} and max(y for x, y in ink) == 12


def test_lines_refuse_a_word_with_another_number_of_lines(content):
    cut = it.Cutter(it.Content(content))
    with pytest.raises(mt.TextureError, match="2 lines for 1"):
        it.render(cut, area(word="A / B", lines=((9, None),)))


def test_plain_inks_clear_keeps_single_pixel_specks(tmp_path):
    d = tmp_path / "Sprites"
    d.mkdir()
    img = draw("AB", 20)
    img.putpixel((8, 5), INK)                                  # a star: no ink next to it
    img.save(d / "Sign.png")
    draw("CAB", 10).save(d / "Sign.de-DE.png")
    cut = it.Cutter(it.Content(tmp_path))
    out = pixels(it.render(cut, area(word="C", clear="inks", inks=(INK, SHADE), plain=True, keep_specks=True,
                                     langs=("en",), centre=30.5, bg_at=(8, 6),
                                     letters=lambda c, ch: c.letter(src("de-DE", "CAB"), ch))))
    assert out[(8, 5)] == INK                                  # the star stays
    assert all(out[(x, y)] == BG for x in range(20, 27) for y in range(5, 10))  # "AB" is gone
    assert {x for (x, y), c in out.items() if c == INK and x > 8} == {29, 30, 31}  # C drawn at x 29..31


def test_plain_source_with_inks_takes_only_those_colours(content):
    cut = it.Cutter(it.Content(content))
    s = it.Src("Sprites/Sign", "en", (18, 4, 30, 11), "AB", BASE, plain=True, inks=(INK,))
    assert set(cut.pixels(s).values()) == {INK}


def test_plate_clear_keep_frame_keeps_what_every_variant_shares(content):
    cut = it.Cutter(it.Content(content))
    box = (2, 4, 42, 11)                                       # takes in the frame column at x 3
    out = it.render(cut, area(box=box, word="A", clear="plate", keep_frame=True, bg_at=(8, 6), centre=22.5))
    assert all(out.getpixel((3, y)) == FRAME for y in range(4, 11))
    out = it.render(cut, area(box=box, word="A", clear="plate", bg_at=(8, 6), centre=22.5))
    assert out.getpixel((3, 6)) == BG
