"""Phase E step 2 text recipes (tools/image_e2.py) for the Cursors minigame art: the Calico Jack machine and the
Journey of the Prairie King screens (pause board, title logo, end card, speech bubbles)."""

from __future__ import annotations

from image_e2 import Alphabet, Cols, Option, Recipe, Review
from image_text import Letter, Src, TextArea, part, union
from make_textures import Glyph

CURSORS = "LooseSprites/Cursors"


def src(lang: str, box, word: str, base: int, inks, **kw) -> Src:
    return Src(CURSORS, lang, box, word, base, plain=True, inks=tuple(inks), **kw)


def px_letter(letter: Letter, add: dict, drop=()) -> Letter:
    """The letter with some pixels set (glyph coordinates -> colour) and some removed."""
    px = {p: c for p, c in letter.glyph.px.items() if p not in set(drop)}
    px.update(add)
    return Letter(Glyph(px), letter.src)


class LineTuple(tuple):
    """``TextArea.lines`` that records which line ``image_text.render`` is setting: render zips the text's lines
    with this tuple and sets each line right after taking its entry, so ``current`` is the line being set while
    its letters are asked for (``PerLine``)."""

    def __new__(cls, items):
        obj = super().__new__(cls, items)
        obj.current = 0
        return obj

    def __iter__(self):
        for i, item in enumerate(tuple.__iter__(self)):
            self.current = i
            yield item

    def __reduce__(self):
        return (LineTuple, (tuple(self),))


class PerLine(Alphabet):
    """Letters from a different alphabet per line (a machine whose buttons and title are lettered differently):
    ``alphabets[i]`` for line i of ``lines`` (a LineTuple)."""

    def __init__(self, lines: LineTuple, alphabets: list[Alphabet]):
        self.lines, self.alphabets = lines, alphabets
        self.swap = {}

    def _pick(self, lines: LineTuple | None = None) -> Alphabet:
        return self.alphabets[min(self.lines.current, len(self.alphabets) - 1)]

    def get(self, cut, ch, _stack=()):
        return self._pick().get(cut, ch, _stack)

    def __call__(self, cut, ch):
        return self._pick()(cut, ch)

    def source(self, cut, ch):
        seen = []
        for a in self.alphabets:
            s = a.source(cut, ch)
            if s != "missing" and s not in seen:
                seen.append(s)
        return " / ".join(seen) or "missing"


def per_line(lines, alphabets) -> tuple[LineTuple, PerLine]:
    lt = LineTuple(lines)
    return lt, PerLine(lt, alphabets)


# --- Calico Jack machine (441,385,66,52) ------------------------------------------------------------------------
# Three buttons lettered in a 3x7 capital font, dark letters with an orange shade pixel at the round corners, 1 px
# apart; the middle button is darker (its own two letter colours). Under them the machine's title in a 4x9 font
# with a vertical colour gradient (the same per row in every variant). Every letter is cut from the buttons and the
# title of the variants (pt APOSTAR/VOLTAR, fr MISER/TERMINER, es USAR, en BET/DONE; title en CALICO SPIN, fr
# JACKPOT CALICO, pt ROLETA CALICO). The variants widen the buttons for their longer words; the clean base keeps
# the English buttons, so PANUS (5 letters) doesn't fit them and PANE (put, place a bet) is offered.

B1 = ((68, 18, 28, 255), (177, 78, 5, 255))   # top and bottom buttons: letter dark, shade
B2 = ((68, 18, 40, 255), (177, 38, 5, 255))   # middle button
TITLE_INKS = ((213, 55, 124, 255), (255, 55, 0, 255), (255, 136, 50, 255), (255, 232, 0, 255),
              (255, 255, 193, 255), (74, 55, 85, 255))
DARK_CORNER, PINK = (74, 55, 85, 255), (213, 55, 124, 255)

BUTTON_WORDS = [
    src("pt-BR", (443, 388, 482, 395), "APOSTAR 10", 394, B1),
    src("pt-BR", (445, 414, 474, 421), "VOLTAR", 420, B1, splits=(462,)),  # L and T touch
    src("fr-FR", (443, 414, 476, 421), "TERMINER", 420, B1),
    src("es-ES", (443, 388, 471, 395), "USAR 10", 394, B1),
    src("en", (443, 388, 472, 395), "BET 10", 394, B1),
    src("en", (443, 414, 470, 421), "DONE", 420, B1),
]


def _button_k(get) -> Letter:
    """K: R's leg half (its middle bar and the stem and leg below) and that half mirrored upward for the arm."""
    r = get("R")
    low = {(x, y): c for (x, y), c in r.glyph.px.items() if y >= -3}
    return Letter(Glyph({**{(x, -7 - y): c for (x, y), c in low.items() if y in (-2, -1)},
                         **{(x, -4): c for (x, y), c in low.items() if y == -3}, **low}), r.src)


def button_alphabet(inks) -> Alphabet:
    return Alphabet(BUTTON_WORDS, build={
        "K": ("K: R (pt) below its bowl, mirrored upward for the arm", _button_k),
        "L": ("L: pt VOLTAR's L without the corner of T's bar that touches it",
              lambda g: px_letter(g("L"), {}, drop=[(3, -6)]))},
                    swap=dict(zip(B1, inks)) if inks != B1 else None)


def _title_u(get) -> Letter:
    """U: the title's O with its top row the open top of K (two stems), the rounded bottom kept."""
    o, k = get("O"), get("K")
    top = min(y for _, y in o.glyph.px)
    px = {p: c for p, c in o.glyph.px.items() if p[1] != top}
    px.update({(x, top): c for (x, y), c in k.glyph.px.items() if y == top})
    return Letter(Glyph(px), o.src)


def _title_d(get) -> Letter:
    """D: the title's O with square left corners (pink, as P's stem meets its bowl)."""
    o = get("O")
    top, bot = min(y for _, y in o.glyph.px), max(y for _, y in o.glyph.px)
    return px_letter(o, {(0, top): PINK, (0, bot): PINK})


TITLE = Alphabet([
    src("en", (442, 426, 495, 435), "CALICO SPIN", 434, TITLE_INKS),
    src("fr-FR", (442, 426, 508, 435), "JACKPOT CALICO", 434, TITLE_INKS),
    src("pt-BR", (442, 426, 503, 435), "ROLETA CALICO", 434, TITLE_INKS),
], build={
    "U": ("U: the title's O (fr) with the open top row of K (fr)", _title_u),
    "D": ("D: the title's O (fr) with square left corners as P's", _title_d),
}, derive=False)

CALICO_BOXES = ((443, 388, 473, 395), (443, 401, 478, 408), (443, 414, 472, 421))


def calico_option(text: str, note: str = "") -> Option:
    lines, letters = per_line(((394, 457), (407, 459.5), (420, 456.5), (434, 474.5)),
                              [button_alphabet(B1), button_alphabet(B2), button_alphabet(B1), TITLE])
    return Option(text, {"lines": lines, "letters": letters}, note=note)


# inside each button's frame with a column free next to it (frames at x 442 and 473 / 478 / 471)
CALICO_ROOM = ((444, 388, 472, 395), (444, 401, 477, 408), (444, 414, 470, 421), (442, 425, 507, 436))

CALICO = Recipe(
    "LooseSprites/Cursors@441,385,66,52",
    TextArea("e2-calico", CURSORS, (442, 386, 507, 436), 394, "PANUS 10", button_alphabet(B1), spacing=1, space=5,
             context=(436, 381, 512, 440)),
    [calico_option("PANE 10 / PANE 100 / VALMIS / KALIKO", "PANE: put (your stake) in, as ru Поставить"),
     ],
    room=CALICO_ROOM,
    note="The Calico Spin slot machine in the casino: the two top buttons spin the reels for a stake of 10 or "
         "100 club coins (the game names them Bet10 / Bet100; de Einsatz, fr Miser, pt Apostar, ru Поставить), "
         "DONE leaves. The title is one static image on the sheet, its colour gradient baked into the pixels: no "
         "other frame or copy exists. The variants widen the buttons for longer words; the clean base keeps the "
         "English ones.",
    review=Review(revised="owner approved PANE (PAKU dropped), title KALIKO",
                  approved="PANE 10 / PANE 100 / VALMIS / KALIKO"),
)


# --- THE END -> LÕPP (238,1759,35,20) -------------------------------------------------------------------------
# Yellow 4-wide capitals, 7 rows, with a red then dark-red shade under every horizontal stroke and under the
# letter. L is en's E without its top and middle bars, O is ru's О (КОНЕЦ), P is that L's E without
# its bottom bar with the bowl closed (two face pixels at the right of the top and middle bars); the tilde is drawn
# in the letters' own stroke. Stars around the words stay.

END_INKS = ((242, 188, 82, 255), (188, 51, 74, 255), (88, 29, 43, 255))
END_FACE = END_INKS[0]


def _end_p(get) -> Letter:
    e = get("E")
    # E's rows: top bar -6 (shade -5), middle bar -4 (shade -3, -2), bottom bar 0 (shade +1, +2): the bars down to
    # the middle bar's shade, then the stem alone
    px = {(x, y): c for (x, y), c in e.glyph.px.items() if y <= -2 or x == 0}
    px.update({(3, -5): END_FACE, (3, -4): END_FACE})
    return Letter(Glyph(px), e.src)


END = Alphabet([
    src("en", (244, 1770, 266, 1779), "END", 1776, END_INKS),
    # ru КОНЕЦ, its О (4 wide like en's letters; tr's O is 5) named as a Latin O
    src("ru-RU", (241, 1765, 268, 1775), "КOНЕЦ", 1771, END_INKS),
], build={"P": ("P: E (en) without its bottom bar, the bowl closed with two face pixels", _end_p),
          # E's top and middle bars touch through the top bar's shade, so glyph_build can't find its bars
          "L": ("L: E (en) without its top and middle bars", lambda g: Letter(Glyph(
              {(x, y): c for (x, y), c in g("E").glyph.px.items() if x == 0 or y >= 0}), g("E").src))})

THE_END = Recipe(
    "LooseSprites/Cursors@238,1759,35,20",
    TextArea("e2-the-end", CURSORS, (238, 1759, 273, 1779), 1774, "LÕPP", END, spacing=1, centre=254.5,
             context=(234, 1755, 277, 1783)),
    [Option("LÕPP"), Option("LÕPP", {"base": 1776}, note="one row lower")],
    room=((244, 1759, 266, 1779),),
    review=Review(approved="LÕPP"),
)

# --- the speech bubbles (boss 608,1730,32,28; outlaw 576,1793,62,30) ------------------------------------------
# Hand-lettered 3x5 capitals (a few 4 wide), dark on the pale bubble, 1 px apart, lines 6-7 rows apart. The
# letters are cut from the three English bubbles (THE PURE HEART WILL KEEP ME ALIVE!, YOU'LL NEVER TAKE ME
# ALIVE!, THE TRAIL ENDS HERE, COWBOY); the variants letter their bubbles in other sizes (tr 4 rows, de lowercase),
# so none is used. COWBOY is a row taller than the other words, so O comes from YOU'LL and B is KEEP's P over
# the lower half of ENDS's D. Ä and Ü get two dots, Õ a two-row tilde, one empty row above the letter: an accented
# line needs two or three more rows, so the boss bubble holds four lines only with no row to spare. The bubbles'
# outline and tail stay; ``room`` is the pale inside.

INK = (88, 29, 43, 255)


def bubble(word: str, box, base: int) -> Src:
    return src("en", box, word, base, (INK,))


def dots(get, ch: str) -> Letter:
    """``ch`` with a dot over its first and last column, one empty row above its top (right above it the dots
    would merge with U's and A's stems)."""
    g = get(ch)
    top = min(y for _, y in g.glyph.px)
    return px_letter(g, {(0, top - 2): INK, (g.glyph.w - 1, top - 2): INK})


def tilde(get, ch: str) -> Letter:
    """``ch`` with a 4 px wave two rows high, one row above it."""
    g = get(ch)
    top = min(y for _, y in g.glyph.px)
    return px_letter(g, {(1, top - 3): INK, (3, top - 3): INK, (0, top - 2): INK, (2, top - 2): INK})


BUBBLE = Alphabet([
    bubble("HEART", (610, 1736, 639, 1741), 1740),
    # THE PURE: its E touches nothing but splits in two; only its U is taken
    Cols("U", bubble("PURE", (610, 1730, 639, 1735), 1734), 627, 630),
    bubble("WILL KEEP", (610, 1742, 639, 1747), 1746),
    bubble("ME ALIVE!", (610, 1748, 639, 1753), 1752),
    bubble("ENDS", (610, 1800, 639, 1805), 1804),
    bubble("HERE,", (610, 1806, 639, 1813), 1810),
    Cols("O", bubble("YOU'LL", (579, 1794, 605, 1800), 1799), 585, 589),
    bubble("COWBOY", (611, 1813, 638, 1819), 1818),
    bubble("NEVER", (579, 1801, 605, 1806), 1805),
    bubble("TAKE ME", (578, 1808, 605, 1813), 1812),
], build={
    "Ä": ("Ä: A (HEART) with two dots over it", lambda g: dots(g, "A")),
    "Ü": ("Ü: U (PURE) with two dots over it", lambda g: dots(g, "U")),
    "Õ": ("Õ: O (YOU'LL) with a 4 px tilde over it", lambda g: tilde(g, "O")),
    "B": ("B: P (KEEP) over the lower half of D (ENDS)", lambda g: union(
        (part(g("P"), rows=(-4, -1)), 0, 0), (part(g("D"), rows=(-1, 1)), 0, 0))),
}, derive=False)

BOSS_ROOM = ((611, 1729, 638, 1756),)  # the pale inside (rows 1729 and 1755 touch the outline's curve)
BOSS_C = 624.5  # the inside is x 611-637


def boss(text: str, bases, note: str = "") -> Option:
    return Option(text, {"lines": tuple((b, BOSS_C) for b in bases)}, note=note)


BOSS = Recipe(
    "LooseSprites/Cursors@608,1730,32,28",
    TextArea("e2-boss", CURSORS, (610, 1729, 639, 1756), 1734, "SÜDA", BUBBLE, spacing=1, space=2,
             context=(602, 1724, 646, 1762)),
    [boss("PUHAS / SÜDA / PÄÄSTAB / MU", (1733, 1741, 1749, 1755),
          "owner's text: no row to spare, the first and last lines touch the outline's curve")],
    room=BOSS_ROOM,
    review=Review(revised="owner's text PUHAS / SÜDA / PÄÄSTAB / MU, without the exclamation mark",
                  approved="PUHAS / SÜDA / PÄÄSTAB / MU"),
)

LEFT_C, RIGHT_C = 592, 624
# the pale insides as far as the English letters go (TAKE ME from x 578, ENDS from x 610), a pale column kept
# next to the outline
OUTLAW_ROOM = ((578, 1794, 606, 1820), (610, 1794, 638, 1820))


def outlaw(text: str, left, right, note: str = "", shift=(), **over) -> Option:
    """``shift``: per right-hand line, px to move it from the bubble's centre."""
    rs = tuple((b, RIGHT_C + (shift[i] if i < len(shift) else 0)) for i, b in enumerate(right))
    return Option(text, {"lines": tuple((b, LEFT_C) for b in left) + rs, **over}, note=note)


def tilde_on(get, ch: str) -> Letter:
    """``ch`` with the 4 px wave right on top of it (no empty row): for a line with no row to spare."""
    g = get(ch)
    top = min(y for _, y in g.glyph.px)
    return px_letter(g, {(1, top - 2): INK, (3, top - 2): INK, (0, top - 1): INK, (2, top - 1): INK})


OUTLAW_LETTERS = Alphabet(BUBBLE.words, build={
    **BUBBLE.build,
    "Õ": ("Õ: O (YOU'LL) with the 4 px tilde right on top of it", lambda g: tilde_on(g, "O")),
    # HERE,'s comma hangs two rows under the line; one row up it leaves an empty row over the next line
    ",": ("comma (HERE,) one row higher, starting on the baseline", lambda g: union((g(","), 0, -1))),
}, derive=False)


# The owner's text (round 3): ELUSALT / SA MIND / EI PÜÜA on the left bubble, SINU TEE / LÕPEB / SIIN, / KAUBOI on
# the right, as the English splits its two sentences. Word spaces 4 px (the English 2-3 px read as one word with
# these 1 px letter gaps). Right bubble: Õ's tilde needs three rows over LÕPEB and SIIN's comma two under it, so the
# lines sit with no row to spare: the tilde sits right on the O, an empty row under SINU TEE.
LEFT_BASES = (1799, 1806, 1815)  # PÜÜA's dots two rows over it, an empty row between them and SA MIND
RIGHT_BASES = (1798, 1806, 1812, 1819)
OUTLAW = Recipe(
    "LooseSprites/Cursors@576,1793,62,30",
    TextArea("e2-outlaw", CURSORS, (578, 1793, 640, 1821), 1799, "SIIN", OUTLAW_LETTERS, spacing=1, space=4,
             context=(570, 1788, 646, 1826)),
    [outlaw("ELUSALT / SA MIND / EI PÜÜA / SINU TEE / LÕPEB / SIIN, / KAUBOI", LEFT_BASES, RIGHT_BASES,
            "owner's text; word spaces 4 px; the comma starts on the baseline so a row stays free above KAUBOI"),
     outlaw("ELUSALT / SA MIND / EI PÜÜA / SINU TEE / LÕPEB / SIIN, / KAUBOI", LEFT_BASES, RIGHT_BASES,
            "the same with 3 px word spaces, for comparison", space=3),
     outlaw("ELUSALT / SA MIND / EI SAA! / SIIN ON / SU TEE / OTS, / KAUBOI", (1802, 1808, 1814),
            (1798, 1804, 1810, 1818), "the earlier text with 4 px word spaces, for comparison")],
    room=OUTLAW_ROOM,
    review=Review(revised="owner's new text and wider word spaces (4 px; the English letters' 2 px merged words)"),
)

# --- Prairie King pause board (353,1650,78,45) ------------------------------------------------------------------
# Two fonts in the board's dark ink, one colour, no shade: a wide one (4 px O, G, S) under the W/A/S/D and arrow
# keys, and a narrow 3x5 one in the SPACE key cap and for ITEM. Wide letters: S, H, O, T (en SHOOT), A, I (pt
# ATIRAR), G (tr GİTME), L (hu LÖVÉS); U is SHOOT's O with its top row opened. Narrow letters: S, E (en SPACE),
# I, T, E (en ITEM), П (ru ПРОБЕЛ); U, H and K are built from П's two stems (no variant has them in this font).
# Ü's dots sit one empty row above, so TÜHIK starts a row lower than SPACE (the cap's pale inside is 7 rows).

def _wide_u(get) -> Letter:
    o = get("O")
    top = min(y for _, y in o.glyph.px)
    w = o.glyph.w
    return px_letter(o, {(0, top): INK, (w - 1, top): INK}, drop=[(x, top) for x in range(1, w - 1)])


def _stems(get, add_rows) -> Letter:
    """П (ПРОБЕЛ) without its top bar's middle pixel, with a middle pixel on the rows ``add_rows`` (from the top)."""
    p = get("П")
    top = min(y for _, y in p.glyph.px)
    return px_letter(p, {(1, top + r): INK for r in add_rows}, drop=[(1, top)])


def _k(get) -> Letter:
    p = get("П")
    top = min(y for _, y in p.glyph.px)
    return px_letter(p, {(1, top + 2): INK}, drop=[(1, top), (2, top + 2)])


BOARD_WIDE = Alphabet([
    src("en", (361, 1673, 384, 1678), "MOVE", 1677, (INK,)),
    src("en", (399, 1673, 423, 1678), "SHOOT", 1677, (INK,)),
    src("pt-BR", (397, 1673, 426, 1678), "ATIRAR", 1677, (INK,)),
    Cols("G", src("tr-TR", (360, 1672, 386, 1679), "GİTME", 1678, (INK,)), 361, 365),
    Cols("L", src("hu-HU", (401, 1672, 426, 1679), "LÖVÉS", 1678, (INK,)), 402, 405),
], build={"U": ("U: SHOOT's O with its top row opened to two stems", _wide_u)}, derive=False)

BOARD_NARROW = Alphabet([
    src("en", (369, 1683, 395, 1688), "SPACE", 1687, (INK,)),
    src("en", (398, 1684, 417, 1689), "ITEM", 1688, (INK,)),
    Cols("П", src("ru-RU", (363, 1683, 390, 1688), "ПРОБЕЛ", 1687, (INK,)), 365, 368),
], build={
    "U": ("U: П (ru ПРОБЕЛ) with the middle pixel of its top bar moved to the bottom row",
          lambda g: _stems(g, (4,))),
    "H": ("H: П (ru ПРОБЕЛ) with the middle pixel of its top bar moved to the middle row",
          lambda g: _stems(g, (2,))),
    "K": ("K: H with the right pixel of its middle bar removed (П's stems and one middle pixel)",
          _k),
    "Ü": ("Ü: the built U with two dots, one empty row above", lambda g: dots(g, "U")),
}, derive=False)



MOVE_C, SHOOT_C, CAP_C, ITEM_C = 372, 410.5, 382, 407
BOARD_ROOM = ((355, 1671, 431, 1680), (368, 1682, 396, 1689), (397, 1680, 431, 1690))


def board(text: str, cap_base: int = 1688, note: str = "") -> Option:
    lines, letters = per_line(((1677, MOVE_C), (1677, SHOOT_C), (cap_base, CAP_C), (1688, ITEM_C)),
                              [BOARD_WIDE, BOARD_WIDE, BOARD_NARROW, BOARD_NARROW])
    return Option(text, {"lines": lines, "letters": letters}, note=note)


BOARD = Recipe(
    "LooseSprites/Cursors@353,1650,78,45",
    TextArea("e2-board", CURSORS, (355, 1671, 431, 1690), 1677, "LIIGU", BOARD_WIDE, spacing=1, space=3,
             context=(350, 1648, 434, 1697)),
    [board("LIIGU / TULISTA / TÜHIK / ESE")],
    room=BOARD_ROOM,
    review=Review(revised="owner chose LIIGU / TULISTA / ESE; the alternatives are dropped",
                  approved="LIIGU / TULISTA / TÜHIK / ESE"),
)

# --- Prairie King title logo (129,1744,95,66) -------------------------------------------------------------------
# Three letterings on the transparent sheet: a small red 7-row line (JOURNEY OF THE), two big lines of 23-row
# capitals (red face, purple outline at the left) and a pale 7-row line (PRESS SPACE). The English big font is
# too wide for Estonian words (KUNINGA would need ~105 px of 95); the narrower big font of fr ROI DE LA, it RE
# DELLA / PRATERIA and tr KRALININ has every letter of TEEKOND and PREERIA, but no U or G (tr's U and Ğ are in
# its second line's shorter 20-row font). So the proposed layout keeps the order of the Estonian title with the
# small line on top: PREERIA KUNINGA (small) / TEEKOND (big, in the middle of the two big rows). The variant
# with KUNINGA big too is shown for the owner with its missing letters.
RED, PURPLE, PALE = (188, 51, 74, 255), (120, 44, 115, 255), (234, 222, 233, 255)


def _small_p(get) -> Letter:
    """P: R with its leg rows replaced by the stem alone."""
    r = get("R")
    return px_letter(r, {}, drop=[(x, y) for (x, y) in r.glyph.px if y >= -2 and x > 0])


def _small_k(get) -> Letter:
    """K: R's stem and leg (its three bottom rows), the leg mirrored upward for the arm, joined on the middle
    row."""
    r = get("R")
    leg = {(x, y): c for (x, y), c in r.glyph.px.items() if y >= -2}
    px = {(0, y): RED for y in range(-6, 1)}
    px.update(leg)
    px.update({(x, -4 - (y + 2)): c for (x, y), c in leg.items()})  # rows -2..0 -> -4..-6
    px.update({(1, -3): RED})
    return Letter(Glyph(px), r.src)


LOGO_SMALL = Alphabet([
    src("en", (136, 1744, 217, 1751), "JOURNEY OF THE", 1750, (RED,)),
    src("it-IT", (146, 1744, 211, 1751), "VIAGGIO DEL", 1750, (RED,)),
    src("tr-TR", (157, 1744, 197, 1752), "ÇAYIR", 1750, (RED,)),
], build={
    "P": ("P: R (en JOURNEY) without its leg, the stem kept", _small_p),
    "K": ("K: R's stem and leg (en JOURNEY) with the leg mirrored upward as the arm", _small_k),
}, derive=False)


def _lone(letter: Letter, drop=()) -> Letter:
    """The letter without pixels that touch none of its others (the neighbour's outline that by-ink cutting
    hands it) and without ``drop``."""
    px = letter.glyph.px
    keep = {p: c for p, c in px.items() if p not in set(drop) and any(
        (p[0] + dx, p[1] + dy) in px for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)}
    return Letter(Glyph(keep), letter.src)


def _logo_o(get) -> Letter:
    """fr ROI's O: its columns 143-155 without the two bottom rows of R's leg that reach under it."""
    raw = get("\x01")
    return px_letter(raw, {}, drop=[(x, y) for x in (0, 1) for y in (-1, 0)])


def _stretch(letter: Letter, row: int, n: int) -> Letter:
    """The letter ``n`` rows taller: its row ``row`` (a straight stretch of stem) repeated, the rows above moved up."""
    px = {}
    for (x, y), c in letter.glyph.px.items():
        if y < row:
            px[(x, y - n)] = c
        elif y == row:
            for k in range(n + 1):
                px[(x, y - k)] = c
        else:
            px[(x, y)] = c
    return Letter(Glyph(px), letter.src)


def _outline_top(letter: Letter) -> Letter:
    """The full-height font's top row: the purple outline over the top serifs, one column to the left (as K's)."""
    top = letter.glyph.top
    add = {(x - 1, top - 1): PURPLE for (x, y), c in letter.glyph.px.items() if y == top and c == RED}
    px = {**add, **letter.glyph.px}
    shift = -min(0, min(x for x, _ in px))
    return Letter(Glyph({(x + shift, y): c for (x, y), c in px.items()}), letter.src)


def _big_u(get) -> Letter:
    """U: tr YOLCULUĞU's U (20 rows) with two more stem rows and the outline row over its serifs: 23 rows."""
    return _outline_top(_stretch(get("u"), -10, 2))


def _big_g(get) -> Letter:
    """G: tr YOLCULUĞU's Ğ without its breve (18 rows), its straight left side five rows longer: 23 rows."""
    g = get("ğ")
    body = Letter(Glyph({p: c for p, c in g.glyph.px.items() if p[1] >= -17}), g.src)
    return _stretch(body, -11, 5)


LOGO_BIG = Alphabet([
    src("it-IT", (129, 1753, 224, 1776), "RE DELLA", 1775, (RED, PURPLE), by_ink=True),
    src("tr-TR", (129, 1753, 224, 1776), "KRALININ", 1775, (RED, PURPLE), by_ink=True),
    Cols("P", src("it-IT", (129, 1777, 224, 1800), "PRATERIA", 1799, (RED, PURPLE)), 131, 144),
    Cols("T", src("it-IT", (129, 1777, 224, 1800), "PRATERIA", 1799, (RED, PURPLE)), 168, 180),
    Cols("\x01", src("fr-FR", (129, 1752, 224, 1776), "ROI DE LA", 1775, (RED, PURPLE)), 143, 156),
    # tr's second line (YOLCULUĞU, 20 rows) under lowercase names: only its U and Ğ are used, lengthened
    src("tr-TR", (129, 1776, 224, 1802), "yolculuğu", 1798, (RED, PURPLE), by_ink=True),
], build={
    "U": ("U: tr YOLCULUĞU's U, two stem rows longer, with the font's outline row on top", _big_u),
    "G": ("G: tr YOLCULUĞU's Ğ without its breve, its straight left side five rows longer", _big_g),
    "O": ("O: fr ROI's O, cut free of the R leg that reaches under it", _logo_o),
    "T": ("T: it PRATERIA's T without the two pixels of A's foot in its first column",
          lambda g: _lone(g("T"), drop=[(0, -1), (0, 0)])),
    **{ch: (f"{ch}: cut without the neighbour's stray outline pixels", (lambda c: lambda g: _lone(g(c)))(ch))
       for ch in "DRPNI"},
}, derive=False)


def _open_top(get, ch: str, ink) -> Letter:
    """``ch`` with its rounded top row opened into the tops of its two side strokes."""
    g = get(ch)
    top, w = g.glyph.top, g.glyph.w
    return px_letter(g, {(0, top): ink, (w - 1, top): ink}, drop=[(x, top) for x in range(1, w - 1)])


def _pale_v(get) -> Letter:
    """V: O's sides down to its second-last row, then its bottom row twice."""
    o = get("O")
    top, bot = o.glyph.top, o.glyph.bottom
    px = {(x, y): c for (x, y), c in o.glyph.px.items() if top < y < bot - 1}
    px.update({(0, top): PALE, (o.glyph.w - 1, top): PALE})
    px.update({(x, y): c for (x, b), c in o.glyph.px.items() if b == bot for y in (bot - 1, bot)})
    return Letter(Glyph(px), o.src)


def _pale_k(get) -> Letter:
    """K: R with its top row's bowl opened (a stem pixel at the right instead of the top bar's)."""
    r = get("R")
    top = r.glyph.top
    return px_letter(r, {(2, top): PALE}, drop=[(1, top)])


def _pale_dots(get, ch: str) -> Letter:
    g = get(ch)
    top = g.glyph.top
    return px_letter(g, {(0, top - 2): PALE, (g.glyph.w - 1, top - 2): PALE})


LOGO_PALE = Alphabet([
    src("en", (150, 1803, 210, 1810), "PRESS SPACE", 1809, (PALE,)),
    src("it-IT", (150, 1803, 212, 1810), "PREMI SPAZIO", 1809, (PALE,)),
    Cols("N", src("hu-HU", (145, 1803, 213, 1810), "NYOMJ SPACE-T", 1809, (PALE,)), 148, 153),
    Cols("J", src("hu-HU", (145, 1803, 213, 1810), "NYOMJ SPACE-T", 1809, (PALE,)), 168, 171),
    Cols("T", src("hu-HU", (145, 1803, 213, 1810), "NYOMJ SPACE-T", 1809, (PALE,)), 201, 206),
], build={
    "U": ("U: O (it SPAZIO) with its rounded top opened into two stems", lambda g: _open_top(g, "O", PALE)),
    "H": ("H: A (en SPACE) with its rounded top opened into two stems", lambda g: _open_top(g, "A", PALE)),
    "V": ("V: O (it SPAZIO) with its top opened and its bottom row doubled to a point", _pale_v),
    "K": ("K: R (en PRESS) with its top bar's right pixel moved to the stem column", _pale_k),
    "Ü": ("Ü: the built U with two dots, one empty row above", lambda g: _pale_dots(g, "U")),
}, derive=False)

LOGO_C = 176
LOGO_ROOM = ((129, 1744, 224, 1811),)


def logo(text: str, bases, alphabets, note: str = "") -> Option:
    lines, letters = per_line(tuple((b, LOGO_C) for b in bases), alphabets)
    return Option(text, {"lines": lines, "letters": letters}, note=note)


# The owner's layout: PREERIA KUNINGA big on the two big rows, TEEKOND small under them (the English order
# turned round), the pale line last. The big rows move up to the top of the logo to make room: 23 + 1 + 23 rows,
# 2 free, TEEKOND's 7, 3 free, the pale line's 7.
LOGO_BASES = (1766, 1790, 1799, 1809)

LOGO = Recipe(
    "LooseSprites/Cursors@129,1744,95,66",
    TextArea("e2-logo", CURSORS, (129, 1743, 224, 1811), 1766, "PREERIA", LOGO_BIG, spacing=1, space=4,
             context=(124, 1739, 229, 1815)),
    [logo("PREERIA / KUNINGA / TEEKOND / VAJUTA TÜHIKUT", LOGO_BASES, [LOGO_BIG, LOGO_BIG, LOGO_SMALL, LOGO_PALE],
          "big lines in the narrow big font of it, fr and tr (the English one is too wide for KUNINGA)"),
     ],
    room=LOGO_ROOM,
    review=Review(revised="PREERIA KUNINGA big, TEEKOND small under it (owner); big U and G built from tr's "
                          "second-line U and Ğ, lengthened by their straight stem rows; owner approved VAJUTA TÜHIKUT",
                  approved="PREERIA / KUNINGA / TEEKOND / VAJUTA TÜHIKUT"),
)

RECIPES = [CALICO, BOARD, LOGO, THE_END, BOSS, OUTLAW]
