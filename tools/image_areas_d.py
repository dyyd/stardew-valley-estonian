"""Phase D image text areas (notes/images.json): everything else the inventory found (banners, minigames, movie
posters, the Joja intro).

Only owner-decided areas (``~/sdvet/images/decisions.json``, action "translate") are recipes here; the rest are
candidates on the review page (tools/image_candidates.py).
Coordinates are absolute pixels of the vanilla asset; boxes are (x0, y0, x1, y1) with exclusive ends.
"""

from __future__ import annotations

from image_text import Cutter, Letter, Src, TextArea, part, union
from make_textures import Glyph

CURSORS = "LooseSprites/Cursors"


def need(table: dict, ch: str):
    if ch not in table:
        from make_textures import TextureError
        raise TextureError(f"no recipe for {ch!r}")
    return table[ch]


# --- fishing/minigame SUCCESS banner -> TUBLI! (Cursors) ------------------------------------------------------
# Cream capitals with a dark teal outline over a sky-to-sea banner whose horizon line runs behind the letters, so
# only the two letter colours are text (``inks``) and the cleared pixels take their row's colour (``banded``):
# the horizon line closes up where the English letters were. T from es (ÉXITO), U from en, B from tr (BAŞARI),
# L from de (ERFOLG), I from hu (SIKER). No variant has a "!": it is hu's I with its stem cut above the last
# two rows, which (with the bottom outline) become the dot.

SUCCESS_BOX, SUCCESS_BASE = (29, 1369, 87, 1387), 1386
SUCCESS_INKS = ((255, 255, 225, 255), (0, 112, 132, 255))


def success_letter(cut: Cutter, ch: str) -> Letter:
    def s(lang, word):
        return Src(CURSORS, lang, SUCCESS_BOX, word, SUCCESS_BASE, banded=True, inks=SUCCESS_INKS, by_ink=True)
    hu_i = cut.letter(s("hu-HU", "SIKER"), "I")
    table = {
        "T": lambda: cut.letter(s("es-ES", "ÉXITO"), "T"),
        "U": lambda: cut.letter(s("en", "SUCCESS"), "U"),
        "B": lambda: cut.letter(s("tr-TR", "BAŞARI"), "B"),
        "L": lambda: cut.letter(s("de-DE", "ERFOLG"), "L"),
        "I": lambda: hu_i,
        "!": lambda: union((part(hu_i, rows=(-99, -4)), 0, 0), (part(hu_i, rows=(-2, 1)), 0, 0)),
    }
    return need(table, ch)()


AREAS: list = [
    TextArea("success-banner", CURSORS, SUCCESS_BOX, SUCCESS_BASE, "TUBLI!", success_letter, spacing=3,
             banded=True, clear="inks", inks=SUCCESS_INKS, context=(22, 1362, 92, 1392),
             note="TUBLI! (owner, 2026-12-06)"),
]


# Owner-decided texts that do not fit: left for the owner with rendered samples on the review page
# (tools/image_candidates.py), not shipped. region id -> why.
NOT_FITTING = {
    "LooseSprites/Cursors@608,1730,32,28": (
        "SEE PUHAS / SÜDA / PÄÄSTAB / MU!: in the bubble's 3x5 font (en THIS PURE / HEART / ...) line 1 is 29 px, "
        "the bubble's widest text row is 28 (26 at its top row); and the Ü and Ä dots need a row each plus a gap, "
        "27 rows for the four lines where the bubble has 26 (the tail cuts into its bottom row)."),
    "Minigames/jojacorps@509,743,82,25": (
        "VALLANDATUD: 11 letters in the sticker's hand (en's a, n, d, t; v, l, u drawn in its strokes) are about "
        "41 px at its 1 px spacing; the sticker has 38 (pt's Terminado already fills x514-551)."),
    "LooseSprites/Billboard@275,114,53,76": (
        "KVALITEETSED SEEMNED! AINULT PIERRE'IS (all caps as the poster): KVALITEETSED is 12 hand-drawn capitals, "
        "about 50 px, on a paper about 36 px wide (QUALITY's 7 letters fill a line; hu, tr and it split shorter "
        "words)."),
    "LooseSprites/Movies@17,514,88,54": (
        "ZUZU / LINNA EKSPRESS: ZUZU CITY's 9 letters (about 8 px each) already span the poster; LINNA EKSPRESS "
        "is 14, and the poster has no L, N, A or K (its only variant, ru-RU, is Cyrillic)."),
    "LooseSprites/Movies@34,805,55,18": (
        "Avastame meie / elurikast maailma: the second line is 16 letters where Vibrant World's 13 fill the 55 px "
        "title, and A, s, m, e and k are not in the title's hand."),
    "LooseSprites/Movies@16,896,90,50": (
        "SEE ULUB / VIHMA KÄES: every letter of IT HOWLS IN THE RAIN has its own drips; U, B, V, M and K are not "
        "in the title (ru-RU is Cyrillic), so they could not be cut, only drawn new."),
}


# --- movie poster The Miracle at Coldstar Ranch -> Ime Coldstari rantšos (LooseSprites/Movies) ------------------
# Serif letters in a pale face with a blue shade under and left of the strokes, on a starry night sky; the only
# variant (ru-RU) draws its letters over the same places, so the text is read straight off the poster: every pixel
# of the three letter colours (``plain``), the single-pixel stars kept (``keep_specks``), and the sparkle that
# dots en's i kept where it is as a star (ru keeps one too). Three lines placed as en places them: the first
# from the left edge, the second to the right edge, the third centred under it as Ranch.
# Letters from en: e, i (The, Miracle); a, t, C, o, l, d, s, r (at Coldstar); n (Ranch). I is T's stem with its
# foot serif repeated on top; m is n with a second arch (n's right half again, 4 px on); i takes a square dot
# (2x2 face over a row of shade) at the ascenders' height; š is s with a caron drawn in s's face colour.

MOVIES = "LooseSprites/Movies"
COLD_INKS = ((201, 198, 255, 255), (87, 79, 255, 255), (103, 99, 181, 255))
COLD_BOX = (17, 640, 105, 690)
CARON = ("##...##", ".##.##.", "..###..")


def cold_letter(cut: Cutter, ch: str) -> Letter:
    def src(y0, y1, base):
        return Src(MOVIES, "en", (17, y0, 105, y1), "?", base, plain=True, inks=COLD_INKS)
    l1, l2, l3 = src(644, 657, 655), src(661, 674, 672), src(677, 690, 688)

    def cols(s, x0, x1, y0=-999):
        return cut.columns(s, x0, x1 + 1, y0)
    T = cols(l1, 20, 25)                                      # T's stem and foot serif (and the bar above)
    i = cols(l1, 65, 68, 648)
    n = cols(l3, 63, 71)
    s = cols(l2, 77, 83, 664)
    foot = part(T, rows=(0, 2))
    face = part(i, cols=(1, 3), rows=(-7, -6))                # "##" in the face colour
    shade = part(i, cols=(1, 3), rows=(1, 2))                 # "++" in the shade colour
    face_px = next(c for c in s.glyph.px.values() if c == COLD_INKS[0])
    caron = Letter(Glyph({(x, y - 11): face_px for y, row in enumerate(CARON) for x, c in enumerate(row) if c == "#"}),
                   s.src)
    table = {
        "I": lambda: union((foot, 0, -10), (part(T, cols=(2, 4), rows=(-9, 0)), 0, 0), (foot, 0, 0)),
        "m": lambda: union((n, 0, 0), (part(n, cols=(3, 9)), 4, 0)),
        "e": lambda: cols(l1, 37, 44),
        "C": lambda: cols(l2, 47, 55),
        "o": lambda: cols(l2, 56, 63, 664),
        "l": lambda: cols(l2, 64, 67),
        "d": lambda: cols(l2, 68, 76),
        "s": lambda: s,
        "š": lambda: union((s, 0, 0), (caron, 0, 0)),
        "t": lambda: cols(l2, 36, 41),
        "a": lambda: cols(l2, 28, 35),
        "r": lambda: cols(l2, 98, 104, 664),
        "n": lambda: n,
        "i": lambda: union((i, 0, 0), (face, 0, -4), (face, 0, -3), (shade, 0, -10)),
    }
    return need(table, ch)()


AREAS.append(TextArea(
    "poster-coldstar", MOVIES, COLD_BOX, 655, "Ime / Coldstari / rantšos", cold_letter, spacing=0, space=5,
    clear="inks", inks=COLD_INKS, plain=True, keep_specks=True, bg_at=(18, 650),
    lines=((655, 31.5), (672, 74), (688, 66.5)), moves=(((64, 640, 70, 647), 0, 0),),
    context=(13, 636, 109, 694), note="Ime Coldstari rantšos (owner, 2026-12-06)"))
