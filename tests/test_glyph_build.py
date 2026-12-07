"""tools/glyph_build.py (letters built in an area's own lettering style) and tools/game_fonts.py on synthetic data."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import game_fonts as gf
import glyph_build as gb

INK = (20, 20, 20, 255)
FILL = (250, 240, 200, 255)
OUT = (90, 30, 10, 255)


def glyph(rows, colour=INK):
    """Rows of '#' (ink) / 'o' (outline) / '.', the last row on the baseline."""
    top = -len(rows) + 1
    cols = {"#": colour, "o": OUT, "f": FILL}
    return {(x, top + y): cols[c] for y, row in enumerate(rows) for x, c in enumerate(row) if c != "."}


E = glyph(["###", "#..", "##.", "#..", "###"])
T = glyph(["###", ".#.", ".#.", ".#.", ".#."])
RING = glyph([".#.", "#.#", "#.#", "#.#", ".#."])
PLAIN = {"E": E, "T": T, "O": RING}

# outlined: cream fill with a dark outline all round, 2 px stems
OUTLINED_O = glyph(["oooo", "offo", "offo", "offo", "offo", "offo", "oooo"])


def test_derive_l_and_f_from_e():
    L, how = gb.derive("L", PLAIN)
    assert set(L) == set(glyph(["#..", "#..", "#..", "#..", "###"])) and "E" in how
    F, _ = gb.derive("F", PLAIN)
    assert set(F) == set(glyph(["###", "#..", "##.", "#..", "#.."]))
    bar, _ = gb.derive("-", PLAIN)
    assert set(bar) == {(0, -2)}  # E's middle bar right of the stem


def test_derive_i_from_t_stem():
    i, _ = gb.derive("I", PLAIN)
    assert set(i) == {(0, y) for y in range(-4, 1)}


def test_accent_borrowed_from_a_donor_keeps_its_gap():
    donor = glyph(["#.#", "...", ".#.", "#.#", "#.#", "#.#", "###"])  # a Ü-like letter: dots, one empty row
    got, how = gb.accented("Ö", PLAIN, {"Ü": donor}, None, None)
    assert "Ü" in how
    assert {(0, -6), (2, -6)} <= set(got) and not any(y == -5 for _, y in got)


def test_dots_drawn_in_the_letters_stroke_when_no_donor():
    m = gb.Metrics.measure(PLAIN)
    style = gb.StyleModel.learn(list(PLAIN.values()))
    got, how = gb.accented("Ö", PLAIN, {}, m, style)
    assert "drawn" in how
    dots = {p for p in got if p[1] < -4}
    assert len(dots) == 2 and all(got[p] == INK for p in dots)
    assert min(y for _, y in dots) == -6  # one empty row between the dots and the O


def test_style_model_puts_the_outline_on_the_edge():
    style = gb.StyleModel.learn([OUTLINED_O])
    mask = {(x, y) for x in range(4) for y in range(-7, 1)}
    px = style.paint(mask)
    assert px[(0, 0)] == OUT and px[(3, -7)] == OUT
    assert px[(1, -3)] == FILL and px[(2, -4)] == FILL


def test_metrics_and_synth_follow_the_line():
    m = gb.Metrics.measure(PLAIN)
    assert (m.cap, m.stem, m.outline, m.width) == (5, 1, 0, 3)
    style = gb.StyleModel.learn(list(PLAIN.values()))
    k = gb.synth("K", m, style)
    ys = {y for _, y in k}
    assert min(ys) == -4 and max(ys) == 0          # as tall as the line's capitals
    assert set(k.values()) == {INK}
    assert gb.synth("«", m, style) is None


def test_synth_adds_the_outline():
    m = gb.Metrics.measure({"O": OUTLINED_O})
    assert m.outline == 1
    style = gb.StyleModel.learn([OUTLINED_O])
    k = gb.synth("H", m, style)
    assert OUT in k.values() and FILL in k.values()


# --- game fonts ----------------------------------------------------------------------------------------------

FONT = gf.GameFont("Test", {"A": glyph([".#.", "#.#", "###", "#.#", "#.#"]), "B": glyph(["##.", "#.#", "##.", "#.#", "##."]),
                            "C": glyph([".##", "#..", "#..", "#..", ".##"])}, space=3)


def test_layout_sets_glyph_boxes_spacing_apart():
    lay, w = gf.layout(FONT, "AB A", 1)
    assert w == 3 + 1 + 3 + 3 + 3
    assert (10, 0) in lay and (11, -4) in lay and (4, -4) in lay


def test_match_glyphs_and_best_font():
    letters = {c: set(g) for c, g in FONT.glyphs.items()}
    assert gf.match_glyphs(FONT, letters) == 1.0
    other = gf.GameFont("Other", {"A": glyph(["###", "#.#", "###", "#.#", "#.#"])})
    assert gf.best_font([other, FONT], letters) is FONT
    assert gf.best_font([other], letters) is None


def test_find_word_locates_the_english_word():
    lay, _ = gf.layout(FONT, "CAB", 1)
    pts = {(x + 10, y + 20) for x, y in lay}
    sets = {INK: pts | {(50, 50)}, FILL: {(x, y) for x in range(5) for y in range(5)}}
    found = gf.find_word(FONT, "CAB", sets)
    assert [(f.x, f.base, f.spacing) for f in found] == [(10, 20, 1)]
    assert not gf.find_word(FONT, "BAC", sets)
