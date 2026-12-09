"""Phase E step 2 text recipes (tools/image_e2.py) for LooseSprites/Movies (movie posters and scenes).

Movies has one official variant, ru-RU, which redraws every title in the same lettering as the English one, so the
letters come from the English poster and its Russian title (Cyrillic letters shaped like Latin ones: а е о р с х к
м т), and from other words on the sheet lettered the same way."""

from __future__ import annotations

from image_e2 import Alphabet, Option, Recipe, Review, accent, without  # noqa: F401
from image_text import Letter, Src, TextArea, part, union  # noqa: F401
from make_textures import Glyph

MOVIES = "LooseSprites/Movies"


def src(lang, box, word, base, inks, **kw) -> Src:
    return Src(MOVIES, lang, box, word, base, plain=True, inks=tuple(inks), **kw)


def shifted(letter: Letter, dx: int = 0, dy: int = 0) -> Letter:
    return Letter(Glyph({(x + dx, y + dy): c for (x, y), c in letter.glyph.px.items()}), letter.src)


class MovieAlphabet(Alphabet):
    """An Alphabet whose cut letters can be tidied: ``fix`` ch -> (how, fn(letter) -> letter), e.g. a neighbour's
    shade pixels that were cut with the letter."""

    def __init__(self, words, fix: dict | None = None, given: dict | None = None, **kw):
        super().__init__(words, **kw)
        self.fix = dict(fix or {})
        self.given = dict(given or {})  # ch -> (source, fn(cut) -> Letter): letters cut by hand (columns)

    def _cut(self, cut):
        fresh = "\0cut" not in self._cache.setdefault(id(cut), {})
        got = super()._cut(cut)
        if fresh:
            for ch, (where, fn) in self.given.items():
                got.setdefault(ch, (fn(cut), where))
            for ch, (how, fn) in self.fix.items():
                if ch in got:
                    got[ch] = (fn(got[ch][0]), f"{got[ch][1]} ({how})")
        return got


# --- The Brave Little Sapling -> Väike vapper idu ------------------------------------------------------------------
# Rounded sans letters, yellow face with a dark green shade on the left and below (the letters touch through the
# shade: cut at the yellow's empty columns). Capitals 13 rows, x-height 10, ascenders as tall as the capitals.
SAP_INK = ((255, 213, 0, 255), (41, 109, 74, 255))
SAP_WORDS = [
    src("en", (18, 4, 106, 22), "The Brave", 18, SAP_INK, by_ink=True, splits=(75,)),
    src("en", (18, 22, 77, 41), "Little", 36, SAP_INK, by_ink=True),
    src("en", (18, 41, 80, 61), "Sapling", 54, SAP_INK, by_ink=True),
    src("ru-RU", (18, 4, 106, 22), "Маленький", 17, SAP_INK, by_ink=True),
    src("ru-RU", (18, 22, 77, 41), "Храбрый", 35, SAP_INK, by_ink=True),
    src("ru-RU", (18, 41, 74, 61), "Росток", 53, SAP_INK, by_ink=True),
]


def _sap_v_cap(g):
    # V: Brave's v with its arms carried straight up to the capitals' height (its top row moved up 3 rows, the
    # row under it repeated in between)
    v = g("v")
    return union((v, 0, 0), (part(v, rows=(-8, -7)), 0, -1), (part(v, rows=(-8, -7)), 0, -2),
                 (part(v, rows=(-8, -7)), 0, -3), (part(v, rows=(-9, -8)), 0, -3))


def _sap_u(g):
    # u: о's round bottom (rows -5..1) with its two sides carried straight up to the x-height
    o = g("о")
    side = part(o, rows=(-5, -4))
    return union((part(o, rows=(-5, 2)), 0, 0), *((side, 0, d) for d in (-1, -2, -3, -4)))


SAP = MovieAlphabet(SAP_WORDS, build={
    "V": ("V: en v (Brave) with its arms carried up to the capitals' height", _sap_v_cap),
    "ä": ("ä: en a (Brave) with two i dots (en Little)",
          lambda g: union((g("a"), 0, 0), (part(g("i"), rows=(-12, -8)), 1, -1), (part(g("i"), rows=(-12, -8)), 5, -1))),
    "k": ("k: ru к (Маленький) with the top of l's stem (en Little) on its stem",
          lambda g: union((g("к"), 0, 0), (part(g("l"), rows=(-13, -9)), 0, 0))),
    "d": ("d: ru о (Росток) with l's stem (en Little) as its right side",
          lambda g: union((g("l"), 6, 0), (g("о"), 0, 0))),
    "u": ("u: ru о (Росток) with its sides carried up as stems", _sap_u),
}, fix={"r": ("without the a's shade cut with it", lambda r: without(r, [(6, -3), (6, -2), (6, -1)]))})


def sapling() -> Recipe:
    area = TextArea("e2-sapling", MOVIES, (18, 3, 106, 62), 18, "Väike / vapper / idu", SAP, spacing=0, space=7,
                    left=19, lines=((18, None), (36, None), (54, None)), context=(12, 0, 110, 64))
    return Recipe("LooseSprites/Movies@18,4,87,57", area, [Option("Väike / vapper / idu")],
                  room=((18, 3, 106, 22), (18, 22, 77, 41), (18, 41, 87, 62)),
                  note="three left-aligned lines as in English; the sprout keeps its place (letters stay left of it)",
                  review=Review(approved="Väike / vapper / idu"))




# --- Mysterium -> Müsteerium -----------------------------------------------------------------------------------
# Thin hand-drawn letters in the pale face colour with a grey edge, each on its own wavy baseline, over a night
# sky with one-pixel stars (in the letter colours: letters are cut by columns and rows, never by colour alone).
# Every letter is cut with the one baseline of the word (177), so it keeps its own height in the wave. The r and
# the i interlock (the i's flowered foot runs under the r), so they keep their English overlap.
MYST_INK = ((200, 200, 189, 255), (132, 132, 120, 255), (78, 77, 66, 255))
MYST_EN = src("en", (18, 164, 104, 188), "?", 177, MYST_INK)


def _myst(x0, x1, y0=166, y1=186):
    return lambda cut: cut.columns(MYST_EN, x0, x1, y0, y1)


def _myst_i(cut):
    return union((cut.columns(MYST_EN, 72, 75, 166, 178), 2, 0), (cut.columns(MYST_EN, 70, 77, 178, 183), 0, 0))


MYST = MovieAlphabet([], derive=False, given={
    "M": ("en Mysterium", _myst(23, 38, 166, 186)),
    "s": ("en Mysterium", _myst(45, 51, 166, 180)),
    "t": ("en Mysterium", _myst(51, 57, 166, 180)),
    "e": ("en Mysterium", _myst(58, 66, 171, 180)),
    "r": ("en Mysterium", _myst(66, 72, 166, 178)),
    "i": ("en Mysterium", _myst_i),
    "u": ("en Mysterium", _myst(77, 84, 166, 182)),
    "m": ("en Mysterium", _myst(85, 98, 166, 186)),
}, build={
    "ü": ("ü: en u with two dots, each the top pixel of the i's diamond dot",
          lambda g: union((g("u"), 0, 0), (part(g("i"), cols=(3, 4), rows=(-10, -9)), -2, 3),
                          (part(g("i"), cols=(3, 4), rows=(-10, -9)), 1, 3))),
})
MYST_KERN = {("M", "ü"): 1, ("s", "t"): -1, ("r", "i"): -3, ("u", "m"): 1}


def mysterium() -> Recipe:
    # the diamond over the first e: an ornament of the English art (the clean base removes it with the letters),
    # moved with that e
    area = TextArea("e2-mysterium", MOVIES, (18, 164, 104, 187), 177, "Müsteerium", MYST, spacing=1, left=19,
                    kern=MYST_KERN, context=(12, 158, 110, 192), moves=(((59, 166, 66, 171), -3, 0),))
    return Recipe("LooseSprites/Movies@18,166,85,22", area, [Option("Müsteerium")],
                  room=((18, 164, 104, 187),),
                  note="each letter keeps the height it has in the English wave; one more e than Mysterium, so the "
                       "word starts 4 px further left",
                  review=Review(approved="Müsteerium"))




# --- Journey of the Prairie King / The motion picture -> PREERIA / KUNINGA / TEEKOND / film -------------------------
# Yellow serif capitals with an orange shade on the right and below (PRAIRIE and KING; ru КОРОЛЯ and ПРЕРИЙ in the
# same letters), 10 rows; the big JOURNEY and ru's sans ПУТЕШЕСТВИЕ are other fonts. The small line is a 5-row
# lowercase in the face yellow.
PK_INK = ((255, 221, 24, 255), (255, 66, 24, 255))
PK_WORDS = [
    src("en", (28, 281, 96, 293), "PRAIRIE", 291, PK_INK, by_ink=True, splits=(38, 77)),
    src("en", (38, 294, 92, 306), "KING", 304, PK_INK, by_ink=True, splits=(70,)),
    src("ru-RU", (30, 278, 94, 290), "КОРОЛЯ", 288, PK_INK, by_ink=True),
    src("ru-RU", (30, 290, 92, 303), "ПРЕРИЙ", 301, PK_INK, by_ink=True),
]


def own_shade(face, shade):
    """A fix: drop the shade pixels cut with a letter that belong to its left neighbour (the shade falls right and
    down of the face, so a shade pixel with no face pixel left of, above or up-left of it is not this letter's)."""
    def f(letter: Letter) -> Letter:
        px = letter.glyph.px
        keep = {p: c for p, c in px.items()
                if c != shade or any(px.get(q) == face for q in ((p[0] - 1, p[1]), (p[0], p[1] - 1),
                                                                  (p[0] - 1, p[1] - 1)))}
        return Letter(Glyph(keep), letter.src)
    return f


def _pk_t(g):
    # T: ru П's top bar (its legs' first row trimmed to serifs) over en I's stem and foot, centred
    bar = without(part(g("П"), rows=(-9, -7)), [(2, -8), (3, -8), (4, -8), (5, -8), (6, -8), (7, -8)])
    return union((bar, 0, 0), (part(g("I"), cols=(1, 6), rows=(-8, 2)), 2, 0))


def _pk_u(g):
    # U: ru О's lower half with its sides carried straight up, under the top serifs of en N
    o = g("О")
    side = part(o, rows=(-6, -5))
    return union((part(o, rows=(-6, 2)), 0, 0), (side, 0, -1), (side, 0, -2), (part(g("N"), rows=(-9, -8)), -1, 0))


def _pk_d(g):
    # D: en P's stem with its serifs (its row -4, where P's bowl joins, taken from the row under it) and ru О's
    # right half as the bowl
    p = g("P")
    return union((part(p, cols=(0, 5), rows=(-9, -4)), 0, 0), (part(p, cols=(0, 5), rows=(-3, -2)), 0, -1),
                 (part(p, cols=(0, 5), rows=(-3, 2)), 0, 0), (part(g("О"), cols=(5, 11)), 0, 0))


_PK_FIX = own_shade(*PK_INK)
PK_SMALL = src("en", (18, 306, 106, 316), "?", 312, PK_INK)
PK_SMALL_OF = src("en", (40, 273, 80, 281), "?", 279, PK_INK)
PK_LINES = ((266, None), (279, None), (292, None), (303, None))
PK = MovieAlphabet(PK_WORDS, fix={ch: ("its neighbour's shade left out", _PK_FIX) for ch in "PRAIEKNGОЛПЙ"},
                   build={"T": ("T: ru П's top bar (ПРЕРИЙ) on en I's stem", _pk_t),
                          "U": ("U: ru О's sides carried up under en N's top serifs", _pk_u),
                          "D": ("D: en P's stem and ru О's right half", _pk_d),
                          "O": ("O: ru О (КОРОЛЯ)", lambda g: g("О"))},
                   given={  # the small lowercase line (en "of the", "The motion picture"), cut by columns
                       "f": ("en of the", lambda cut: cut.columns(PK_SMALL_OF, 50, 54, 274, 281)),
                       "i": ("en The motion picture", lambda cut: cut.columns(PK_SMALL, 57, 58, 306, 314)),
                       "m": ("en The motion picture", lambda cut: cut.columns(PK_SMALL, 39, 45, 306, 314)),
                       # l: the stem of h (en "of the"), one row above the x-height like h's
                       "l": ("en of the (h's stem)", lambda cut: cut.columns(PK_SMALL_OF, 65, 66, 274, 281)),
                   })



def prairie_poster() -> Recipe:
    kern = {("f", "i"): 1, ("i", "l"): 1, ("l", "m"): 1}
    area = TextArea("e2-prairie-poster", MOVIES, (18, 256, 106, 317), 291, "PREERIA / KUNINGA / TEEKOND / film", PK,
                    spacing=0, space=5, lines=PK_LINES, kern=kern, centre=61, context=(12, 250, 112, 322))
    three = ((266, None), (279, None), (292, None))
    return Recipe("LooseSprites/Movies@18,257,87,59", area, [
        Option("PREERIA / KUNINGA / TEEKOND / film"),
        Option("PREERIA / KUNINGA / TEEKOND / film", {"lines": PK_LINES[:3] + ((312, None),)},
               note="film where the English small line is"),
        Option("PREERIA / KUNINGA / TEEKOND", {"lines": three}, note="without the small line"),
    ], room=((18, 256, 106, 294), (31, 294, 91, 305), (18, 305, 106, 317)),
        note="the title in PRAIRIE's serif capitals on three lines above the stars (the big JOURNEY letters have "
             "no P, A or I to build from); TEEKOND is too wide to sit between the stars as KING does",
        review=Review(approved="PREERIA / KUNINGA / TEEKOND / film"))




# --- RUMBLE (painted on the canyon wall) -> MÜRIN ---------------------------------------------------------------
# Tiny dark-brown letters, 3-5 px wide and 4-6 rows tall, painted unevenly so the word runs down to the right;
# each letter is cut with the word's one baseline (339), so it keeps its height. The rock at the lower left has the
# same colour: letters are cut above it.
CANYON_INK = (73, 51, 42, 255)
RUMBLE = src("en", (19, 333, 45, 343), "?", 339, (CANYON_INK,))


def _rumble(x0, x1, y1=341, dy=0):
    return lambda cut: shifted(cut.columns(RUMBLE, x0, x1, 333, y1), 0, dy)


RUMBLE_ABC = MovieAlphabet([], derive=False, given={
    "M": ("en RUMBLE", _rumble(29, 34, 340)),  # its column 33 below row 339 is the B's
    "U": ("en RUMBLE", _rumble(24, 28)),
    "R": ("en RUMBLE", _rumble(20, 23, dy=2)),       # one row lower than in RUMBLE: the word runs downhill
    "I": ("en RUMBLE (L's stem)", _rumble(39, 40, 342)),
}, build={
    "Ü": ("Ü: en U with two dots, each the top pixel of R's stem", lambda g: union(
        (g("U"), 0, 0), (part(g("R"), cols=(0, 1), rows=(-3, -2)), 0, -2), (part(g("R"), cols=(0, 1), rows=(-3, -2)), 3, -2))),
    "N": ("N: en M without its fourth column (stem, diagonal, stem), two rows lower",
          lambda g: shifted(union((part(g("M"), cols=(0, 3)), 0, 0), (part(g("M"), cols=(4, 5)), -1, 0)), 0, 2)),
})


def rumble() -> Recipe:
    area = TextArea("e2-rumble", MOVIES, (19, 333, 44, 343), 339, "MÜRIN", RUMBLE_ABC, spacing=1, left=20,
                    context=(14, 328, 52, 348))
    return Recipe("LooseSprites/Movies@21,334,23,9", area, [Option("MÜRIN")], room=((19, 333, 44, 343),),
                  review=Review(approved="MÜRIN"))




# --- THE END (the Prairie King end card) -> LÕPP ------------------------------------------------------------------
# The poster's serif capitals (yellow, orange shade right and below), 11 rows in END and in ru КОНЕЦ (THE is a
# row taller); the stars either side stay.
END_WORDS = [
    src("en", (428, 350, 466, 363), "END", 361, PK_INK, by_ink=True),
    src("ru-RU", (420, 343, 474, 360), "КОНЕЦ", 354, PK_INK, by_ink=True),
]


def taller(letter: Letter, row: int) -> Letter:
    """The letter one row taller: ``row`` (a row of plain stems) drawn twice, the rows above it moved up one; the
    art makes THE a row taller than END the same way."""
    px = {}
    for (x, y), c in letter.glyph.px.items():
        if y <= row:
            px[(x, y - 1)] = c
        if y >= row:
            px[(x, y)] = c
    return Letter(Glyph(px), letter.src)


def _end_l(g):
    # L: E's stem (its top serif closed by the shade E's bar has at its end; the rows where E's middle bar joins
    # it taken from the stem row above) on E's bottom bar
    e = g("E")
    stem = part(e, cols=(0, 4), rows=(-7, -6))
    return union((part(e, cols=(0, 4), rows=(-10, -1)), 0, 0), (part(e, cols=(8, 9), rows=(-10, -7)), -4, 0),
                 (stem, 0, 1), (stem, 0, 2), (part(e, rows=(-1, 2)), 0, 0))


def _end_tilde(g):
    # Õ: О with a wave over it, two rows thick like the letters' bars, in their face and shade colours
    o = g("О")
    face, shade = PK_INK
    rows = (".111...11.", "111211112.", ".2..2222..")
    px = {(x, y - 14): (face if ch == "1" else shade) for y, row in enumerate(rows) for x, ch in enumerate(row)
          if ch != "."}
    return union((o, 0, 0), (Letter(Glyph(px), o.src), 0, 0))


END = MovieAlphabet(END_WORDS, fix={ch: ("its neighbour's shade left out", _PK_FIX) for ch in "ENDКОНЕЦ"},
                    given={"P": ("en PRAIRIE (its P one row taller, a stem row repeated, as THE is to END)",
                                 lambda cut: taller(PK(cut, "P"), -2))},
                    build={"O": ("O: ru О (КОНЕЦ)", lambda g: g("О")),
                           "L": ("L: en E's stem and bottom bar (END)", _end_l),
                           "Õ": ("Õ: ru О (КОНЕЦ) with a tilde in the letters' bar stroke and colours", _end_tilde)})


def the_end() -> Recipe:
    area = TextArea("e2-the-end", MOVIES, (426, 334, 466, 364), 355, "LÕPP", END, spacing=0, centre=446,
                    context=(400, 330, 490, 366))
    return Recipe("LooseSprites/Movies@404,335,82,28", area, [
        Option("LÕPP", note="one line on the stars' row, as ru КОНЕЦ"),
        Option("LÕPP", {"base": 361}, note="on END's row"),
    ], room=((426, 334, 466, 364),), review=Review(approved="LÕPP"))



# --- the bird's cry SQWAAA -> KRÄÄÄ ---------------------------------------------------------------------------
# One-pixel black capitals on the meadow, 3-4 wide, 5 rows (the A's 6). K from ru's СКВААА (a row higher there:
# cut with its own baseline); R from ru В's upper half on К's leg.
CRY_INK = ((0, 0, 0, 255),)
CRY_EN = src("en", (426, 392, 456, 401), "?", 398, CRY_INK)
CRY_RU = src("ru-RU", (426, 392, 456, 398), "?", 397, CRY_INK)
CRY_RU_B = src("ru-RU", (426, 392, 456, 399), "?", 398, CRY_INK)  # В sits on the English baseline
CRY = MovieAlphabet([], derive=False, given={
    "K": ("ru СКВААА", lambda cut: cut.columns(CRY_RU, 433, 437)),
    "В": ("ru СКВААА", lambda cut: cut.columns(CRY_RU_B, 438, 442)),
    "A": ("en SQWAAA", lambda cut: cut.columns(CRY_EN, 443, 446)),
}, build={
    "R": ("R: ru В's upper half (bowl and bar) on ru К's leg",
          lambda g: union((part(g("В"), rows=(-4, -1)), 0, 0), (part(g("K"), rows=(-1, 1)), 0, 0))),
    "Ä": ("Ä: en A with two dots, each one pixel of its own black, a row above it",
          lambda g: union((g("A"), 0, 0), (part(g("A"), cols=(0, 1), rows=(-3, -2)), 0, -3),
                          (part(g("A"), cols=(2, 3), rows=(-3, -2)), 0, -3))),
})


def cry() -> Recipe:
    area = TextArea("e2-cry", MOVIES, (426, 390, 456, 401), 398, "KRÄÄÄ", CRY, spacing=1, left=428,
                    context=(420, 386, 462, 404))
    return Recipe("LooseSprites/Movies@428,393,14,6", area,
                  [Option("KRÄÄÄ"), Option("KRAAA", note="the English AAA kept, no dots")],
                  room=((426, 390, 456, 401),),
                  note="the whole cry is replaced (the clean base removes SQWAAA); a crow's KRÄÄÄ",
                  review=Review(approved="KRÄÄÄ"))




# --- Natural Wonders -> Looduse / imed ---------------------------------------------------------------------------
# Black one-pixel letters with a khaki shade left of and below each stroke, on the pale paper band; the wind swirls
# right of the first line and left of the second stay. "Looduseimed" (11 letters) is too wide for either line, so
# it is split into its two words, Looduse imed, one per line where Natural and Wonders are.
WONDER_INK = ((26, 22, 16, 255), (150, 150, 120, 255))
WONDER_WORDS = [
    src("en", (18, 772, 76, 784), "Natural", 781, WONDER_INK),
    src("en", (49, 785, 105, 798), "Wonders", 795, WONDER_INK),
    src("ru-RU", (18, 772, 76, 786), "Чудеса", 781, WONDER_INK),
]


def _wonder_l(g):
    # L: N's left stem (its shade column and stroke) on the bottom bar of u
    n, u = g("N"), g("u")
    return union((part(n, cols=(0, 2), rows=(-8, 0)), 0, 0), (part(u, cols=(1, 5), rows=(0, 2)), -1, 0))


def _wonder_i(g):
    # i: l's stem from the x-height down (with its foot), under l's top two rows as the dot
    l_ = g("l")
    return union((part(l_, rows=(-5, 2)), 0, 0), (part(l_, rows=(-8, -6)), 0, 0))


def _wonder_m(g):
    # m: n with its right hump drawn once more to the right (the hump's columns, 3 px further on)
    n = g("n")
    return union((n, 0, 0), (part(n, cols=(3, n.glyph.w)), 3, 0))


WONDER = MovieAlphabet(WONDER_WORDS, derive=False, build={
    "L": ("L: en N's left stem on the bottom bar of en u (Natural)", _wonder_l),
    "i": ("i: en l's stem (Natural) with its top as the dot", _wonder_i),
    "m": ("m: en n (Wonders) with its right hump repeated", _wonder_m),
})


def wonders() -> Recipe:
    area = TextArea("e2-wonders", MOVIES, (18, 771, 106, 799), 781, "Looduse / imed", WONDER, spacing=1, space=4,
                    lines=((781, 42), (795, 78)), context=(12, 766, 110, 802))
    return Recipe("LooseSprites/Movies@19,773,85,25", area, [
        Option("Looduse / imed", note="each word centred in the free part of its line"),
    ], room=((18, 771, 74, 785), (50, 785, 106, 799)), review=Review(approved="Looduse / imed"),
        note="Looduseimed is split into its two words (Looduse imed, the same meaning); the swirls stay")




# --- Exploring Our Vibrant World -> Avastame meie / elurikast maailma (owner) ----------------------------------------
# A small plain pixel sans in the frame's dark brown with grey anti-alias pixels on the curves, on a pale plate in a
# dark frame. ru draws the same letters in pure black (taken over in the dark brown). No clean base: the area clears
# its own English (every dark and grey pixel inside the frame).
EXPLORE_DARK, EXPLORE_GREY, RU_BLACK = (26, 22, 16, 255), (150, 150, 120, 255), (0, 0, 0, 255)
EXPLORE_INK = (EXPLORE_DARK, EXPLORE_GREY)
EXPLORE_L1 = src("en", (33, 804, 90, 814), "Exploring Our", 811, EXPLORE_INK)
EXPLORE_L2 = src("en", (33, 814, 90, 823), "Vibrant World", 821, EXPLORE_INK)
EXPLORE_RU2 = src("ru-RU", (33, 814, 90, 823), "живой мир", 820, (RU_BLACK, EXPLORE_GREY))


def _ex(source, x0, x1):
    return lambda cut: cut.columns(source, x0, x1)


def _ex_a_cap(g):
    # A: en V upside down, with three pixels of E's middle bar across its legs
    v = g("V")
    top = max(y for _, y in v.glyph.px)
    flipped = Letter(Glyph({(x, top - 6 - y): c for (x, y), c in v.glyph.px.items()}), v.src)
    return union((flipped, 0, -top), (part(g("E"), cols=(1, 5), rows=(-3, -2)), 0, 1))


def _ex_v(g):
    # v: the lower four rows of en V (the x-height is four rows)
    return part(g("V"), rows=(-3, 1))


def _ex_s(g):
    # s: en o's top and bottom rows, joined by its left side above and its right side below
    o = g("o")
    return union((part(o, rows=(-3, -2)), 0, 0), (part(o, cols=(0, 1), rows=(-2, -1)), 0, 0),
                 (part(o, cols=(2, 3), rows=(-1, 0)), 0, 0), (part(o, rows=(0, 1)), 0, 0))


def _ex_e(g):
    # e: en o's top row and left side, three pixels of E's middle bar across it, o's bottom row without its right
    # pixel
    o = g("o")
    return union((part(o, rows=(-3, -2)), 0, 0), (part(g("E"), cols=(1, 4), rows=(-3, -2)), -1, 1),
                 (part(o, cols=(0, 1), rows=(-1, 0)), 0, 0), (part(o, cols=(0, 2), rows=(0, 1)), 0, 0))


def _ex_m(g):
    # m: en n with its right stem drawn again two columns further on
    n = g("n")
    return union((n, 0, 0), (part(n, cols=(1, 3)), 2, 0))


def _ex_k(g):
    # k: l's stem above the x-height, ru ж's right half (its middle stem and arms) below it
    zh = g("ж")
    return union((part(g("l"), rows=(-6, -3)), 0, 0), (part(zh, cols=(2, 5), rows=(-3, 1)), -2, 0))


def _ex_j(g):
    # j: en i (dot and stem) with en g's descender under it: the stem one row on, then a hook pixel to the left (as en g's
    # descender, Exploring)
    i = g("i")
    ink = i.glyph.px[max(i.glyph.px, key=lambda p: p[1])]
    tail = Letter(Glyph({(1, 1): ink, (0, 2): ink}), i.src)  # one column of hook: it tucks under the r
    return union((tail, 0, 0), (i, 1, 0))


def _ex_d(g):
    # d: en o with its right side carried up as the stem (the o's top right corner pixel becomes plain ink)
    o = g("o")
    ink = o.glyph.px[(0, -2)]
    px = dict(o.glyph.px)
    for y in (-5, -4, -3):
        px[(2, y)] = ink
    return Letter(Glyph(px), o.src)


def _ex_M(g):
    # M: two stems with a V between them, drawn in the lettering's ink (7 columns, the capitals' 7 rows)
    ink = g("E").glyph.px[(0, -6)]
    rows = ["#.....#", "##...##", "#.#.#.#", "#..#..#", "#.....#", "#.....#", "#.....#"]
    return Letter(Glyph({(x, y - 6): ink for y, r in enumerate(rows) for x, c in enumerate(r) if c == "#"}),
                  g("E").src)


EXPLORE = MovieAlphabet([], derive=False, swap={RU_BLACK: EXPLORE_DARK}, given={
    "E": ("en Exploring", _ex(EXPLORE_L1, 36, 41)),
    "l": ("en Exploring", _ex(EXPLORE_L1, 50, 51)),
    "o": ("en Exploring", _ex(EXPLORE_L1, 52, 55)),
    "r": ("en Exploring", _ex(EXPLORE_L1, 56, 59)),
    "i": ("en Exploring", _ex(EXPLORE_L1, 60, 61)),
    "n": ("en Exploring", _ex(EXPLORE_L1, 62, 65)),
    "u": ("en Our", _ex(EXPLORE_L1, 79, 82)),
    "V": ("en Vibrant", _ex(EXPLORE_L2, 34, 40)),
    "a": ("en Vibrant", _ex(EXPLORE_L2, 51, 55)),
    "t": ("en Vibrant", _ex(EXPLORE_L2, 60, 62)),
    "ж": ("ru живой", _ex(EXPLORE_RU2, 38, 43)),
}, build={
    "A": ("A: en V upside down with E's middle bar across", _ex_a_cap),
    "v": ("v: the lower four rows of en V", _ex_v),
    "s": ("s: en o's top and bottom joined by its sides", _ex_s),
    "e": ("e: en o with three pixels of E's middle bar", _ex_e),
    "m": ("m: en n with its right stem repeated", _ex_m),
    "k": ("k: en l's stem on ru ж's right half", _ex_k),
    "j": ("j: en i with en g's descender hook", _ex_j),
    "d": ("d: en o with its right side carried up as the stem", _ex_d),
    "M": ("M: two stems and a V between them, in the lettering's ink", _ex_M),
})


MAAD_SUP = "owner (2026-12-09): Avastame kirevat Maad (capital M, Maad for the world)"


def exploring() -> Recipe:
    lines = ((811, None), (821, None))
    area = TextArea("e2-exploring", MOVIES, (33, 804, 90, 823), 811, "Avastame meie / elurikast maailma", EXPLORE,
                    spacing=1, space=4, lines=lines, clear="inks", inks=EXPLORE_INK, plain=True, bg_at=(40, 814),
                    centre=61.5, context=(26, 798, 98, 828))
    return Recipe("LooseSprites/Movies@34,805,55,18", area, [
        Option("Avastame / kirjut maailma", note="owner's suggestion; j's descender takes the plate's last two rows",
               superseded="owner (2026-12-08): kirevat instead of kirjut (last options)"),
        Option("Avastame / maailma"),
        Option("Avastame meie / elurikast maailma"),
        Option("Avastame meie / elurikast maailma", {"spacing": 0, "space": 3},
               note="letters close together, as tight as the plate allows"),
        Option("Avastame / elurikast maailma"),
        Option("Avastame / elurikast maailma", {"spacing": 0, "space": 3}, note="letters close together"),
        Option("Elurikas / maailm"),
        Option("Avastame / kirevat maailma", note="owner (2026-12-08): try kirevat", superseded=MAAD_SUP),
        Option("Avastame / kirevat maailma", {"spacing": 0, "space": 3}, superseded=MAAD_SUP,
               note="owner (2026-12-08): try kirevat; letters close together (1 px gaps do not fit)"),
        Option("Avastame / kirevat Maad", note="owner (2026-12-09): Avastame kirevat Maad"),
        Option("Avastame / kirevat Maad", {"spacing": 0, "space": 3}, note="letters close together"),
    ], clean=False, decided="Avastame kirevat Maad", room=((33, 804, 90, 824),),
        review=Review(revised="owner (2026-12-09): Avastame kirevat Maad (the last three options)",
                      ask="which line break and spacing?", recommend="the first one that fits"),
        note="no clean base: the plate is cleared of every letter pixel here; the plate holds about 55 pixels a line")


# --- It Howls In The Rain -> SEE ULUB VIHMA KÄES ------------------------------------------------------------------
# Big blocky letters with dark outlines and blue faces (two-pixel stems), green slime and grey splashes dripping off
# their bottoms. The letters hang from a fairly level top line and are of mixed heights: line two's middle letters
# are short to clear the umbrella, the outer ones hang long. Letters share their outline with a neighbour, so they
# are cut as blobs: the 4-connected blue face from a seed pixel, the outline around it, and the drips below it.
from image_clean_movies import RAIN_INK  # noqa: E402

RAIN_FACE = ((0, 220, 255, 255), (0, 109, 255, 255), (0, 75, 173, 255), (0, 89, 206, 255))
RAIN_DRIP = ((17, 178, 0, 255), (64, 64, 66, 255), (65, 65, 66, 255), (65, 65, 67, 255), (65, 65, 69, 255))
RAIN_BOX = (14, 893, 107, 958)


def _rain_src(lang):
    return Src(MOVIES, lang, RAIN_BOX, "?", 0, plain=True, inks=RAIN_INK)


def rain_blob(lang, seed, drips_to, cols=None):
    """The letter whose face holds ``seed``: face, the outline pixels touching it, and the slime and splash pixels
    under it (face columns +-1, rows down to ``drips_to``-1). Rows are relative to the outline row above the face
    (the letters are top-aligned). ``cols`` limits the drips' columns when a neighbour's drips are near."""
    def fn(cut):
        px = cut.pixels(_rain_src(lang))
        face, todo = {seed}, [seed]
        if px.get(seed) not in RAIN_FACE:
            raise ValueError(f"rain {lang} seed {seed} is not on a face")
        while todo:
            x, y = todo.pop()
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if q not in face and px.get(q) in RAIN_FACE:
                    face.add(q)
                    todo.append(q)
        keep = set(face)
        for x, y in face:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    q = (x + dx, y + dy)
                    if q in px and px[q] not in RAIN_FACE and px[q] not in RAIN_DRIP:
                        keep.add(q)
        fx0, fx1 = min(x for x, _ in face), max(x for x, _ in face)
        x0, x1 = cols or (fx0 - 1, fx1 + 2)
        top = min(y for _, y in face) - 1
        mid = (top + max(y for _, y in face)) // 2
        keep |= {(x, y) for (x, y), c in px.items() if c in RAIN_DRIP and x0 <= x < x1 and mid < y < drips_to}
        return Letter(Glyph({(x, y - top): px[(x, y)] for x, y in keep}), _rain_src(lang))
    return fn


RAIN = MovieAlphabet([], derive=False, given={
    "I": ("en IT", rain_blob("en", (24, 900), 920)),
    "T": ("en IT", rain_blob("en", (36, 900), 920)),
    "H": ("en HOWLS", rain_blob("en", (52, 899), 921)),
    "O": ("en HOWLS", rain_blob("en", (66, 900), 920)),
    "W": ("en HOWLS", rain_blob("en", (75, 900), 918)),
    "L": ("en HOWLS", rain_blob("en", (89, 899), 921)),
    "S": ("en HOWLS", rain_blob("en", (96, 900), 922)),
    "N": ("en IN", rain_blob("en", (27, 925), 946)),
    "A": ("en RAIN", rain_blob("en", (83, 922), 946)),
    "E": ("en THE", rain_blob("en", (58, 917), 946)),
    "B": ("ru ВОЮЩЕЕ", rain_blob("ru-RU", (22, 898), 920)),
    "Е": ("ru ВОЮЩЕЕ", rain_blob("ru-RU", (81, 911), 921)),
    "Ж": ("ru ДОЖДЕ", rain_blob("ru-RU", (65, 928), 937, cols=(64, 80))),
}, build={
    "U": ("U: en O's sides carried straight up, capped with its outline colour", lambda g: _rain_u(g)),
    "V": ("V: en A upside down, its crossbar rows replaced by the leg row above them, O's drips under the point",
          lambda g: _rain_v(g)),
    "M": ("M: en W upside down (slime in its face turned blue, an outline row on top), W's drips under the legs",
          lambda g: _rain_m(g)),
    "K": ("K: ru Ж's stem and right arms, the cut edge closed with outline", lambda g: _rain_k(g)),
    "Ä": ("Ä: en A with two dots: 4x4 squares of W's stem top closed with its cap row", lambda g: _rain_a_dots(g)),
})


def _is_face(c):
    return c in RAIN_FACE


def _is_drip(c):
    return c in RAIN_DRIP


def _outline_of(letter):
    return next(c for c in letter.glyph.px.values() if not _is_face(c) and not _is_drip(c))


def _rows(letter, y0, y1):
    return {(x, y): c for (x, y), c in letter.glyph.px.items() if y0 <= y < y1}


def _rain_u(g):
    # O's rows from 7 down (straight sides, then the round bottom and its drips); rows 1..6 repeat row 7; row 0
    # caps both sides with the outline colour
    o = g("O")
    line = _outline_of(o)
    px = {p: c for p, c in o.glyph.px.items() if p[1] >= 7}
    side = _rows(o, 7, 8)
    for y in range(1, 7):
        px.update({(x, y): c for (x, _), c in side.items()})
    px.update({(x, 0): line for (x, _) in side})
    return Letter(Glyph(px), o.src)


def _rain_v(g):
    # A upside down. A's crossbar rows 9..10 are replaced by row 8 (the legs and the hole between them); its left
    # leg, whose foot sinks into slime, stops at row 11 and is carried on to row 17 by repeating row 11's left part
    # one column further left every two rows; the right leg is A's own down to row 17; an outline row closes both
    # legs, then all is flipped and O's drips (its rows 14 and down) hang from the point
    a, o = g("A"), g("O")
    line = _outline_of(a)
    px = {p: c for p, c in a.glyph.px.items() if p[1] <= 11 and p[1] not in (9, 10)}
    px.update({(x, y): c for (x, _), c in _rows(a, 8, 9).items() for y in (9, 10)})
    row11 = {x: c for (x, _), c in _rows(a, 11, 12).items() if x <= 5}
    for y in range(12, 18):
        px.update({(x - (y - 10) // 2, y): c for x, c in row11.items()})
    px.update({p: c for p, c in a.glyph.px.items() if 12 <= p[1] <= 17 and p[0] >= 7})
    px.update({(x, 18): line for (x, y) in list(px) if y == 17})
    px = {(x, 18 - y): c for (x, y), c in px.items()}
    tip = [x for (x, y) in px if y == 17]
    ocols = [x for (x, y), c in o.glyph.px.items() if y == 13]
    dx = round(sum(tip) / len(tip) - sum(ocols) / len(ocols))
    px.update({(x + dx, y + 4): c for (x, y), c in o.glyph.px.items() if y >= 14 and _is_drip(c)})
    return Letter(Glyph(px), a.src)


def _rain_m(g):
    # W upside down: W's rows 0..13 (its slime-free part; the slime in its face turned light blue), flipped, an
    # outline row over the new top; W's drips under the left leg as they are and under the right leg moved 3 right
    w = g("W")
    line = _outline_of(w)
    px = {(x, 13 - y + 1): ((0, 220, 255, 255) if _is_drip(c) else c)
          for (x, y), c in w.glyph.px.items() if y <= 13}
    px.update({(x, 0): line for (x, y) in list(px) if y == 1})
    drips = {(x, y): c for (x, y), c in w.glyph.px.items() if y >= 15 and _is_drip(c)}
    px.update({(x, y): c for (x, y), c in drips.items() if x <= 4})
    px.update({(x + 3, y): c for (x, y), c in drips.items() if 8 <= x <= 11})
    return Letter(Glyph(px), w.src)


def _rain_k(g):
    # Ж from its stem's left outline rightwards (column 7 down to row 6, column 6 below, where the stem leans);
    # where the left arms join the stem that column is face, so it is turned to the outline colour
    zh = g("Ж")
    line = _outline_of(zh)
    px = {}
    for (x, y), c in zh.glyph.px.items():
        edge = 7 if y <= 6 else 6
        if x >= edge:
            px[(x, y)] = line if x == edge and _is_face(c) else c
    return Letter(Glyph(px), zh.src)


def _rain_dot(g):
    w = g("W")
    sq = {(x, y): c for (x, y), c in w.glyph.px.items() if x <= 3 and 1 <= y <= 3}
    sq.update({(x, 4): c for (x, y), c in w.glyph.px.items() if x <= 3 and y == 1})
    return sq


def _rain_a_dots(g):
    # A with two dots over it, four rows above its top, over its left and right legs' tops
    a = g("A")
    dot = _rain_dot(g)
    px = dict(a.glyph.px)
    for x0 in (2, 7):
        px.update({(x + x0, y - 6): c for (x, y), c in dot.items()})
    return Letter(Glyph(px), a.src)


# L's stem leans in from the left and its foot reaches right under the next letter, as in HOWLS
RAIN_KERN = {("U", "L"): -2, ("L", "U"): 2, ("L", "G"): 2}


def rain() -> Recipe:
    # top-aligned lines: row 0 of every letter is the outline row over its face
    lines = ((898, 61), (917, 61))
    area = TextArea("e2-rain", MOVIES, (16, 893, 106, 958), 898, "SEE ULUB / VIHMA KÄES", RAIN, spacing=-1,
                    space=5, lines=lines, kern=RAIN_KERN, context=(10, 888, 112, 960))
    return Recipe("LooseSprites/Movies@16,896,90,50", area, [
        Option("SEE ULUB / VIHMAS"),
        Option("ULUB / VIHMAS"),
        Option("SEE ULUB / VIHMA KÄES", note="the earlier text: line 2 is too wide"),
    ], room=((16, 893, 106, 958),), decided="SEE ULUB VIHMAS",
        review=Review(approved="SEE ULUB / VIHMAS"),
        note="letters keep their own heights and hang from a level top line, as in the poster")


RECIPES: list = [sapling(), mysterium(), prairie_poster(), rumble(), the_end(), cry(), wonders(), exploring(), rain()]
