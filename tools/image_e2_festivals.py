"""Phase E step 2 text recipes (tools/image_e2.py) for Maps/Festivals, FishingDerbyTiles, DesertTiles, the desert
festival sheets and MovieTheaterJoja (clean bases: tools/image_clean_festivals.py)."""

from __future__ import annotations

from image_e2 import Alphabet, Cols, Option, Recipe, Review, accent, without  # noqa: F401
from image_text import Letter, Src, TextArea, mirror, part, union  # noqa: F401
from make_textures import Glyph, TextureError

DESERT = "Maps/DesertTiles"


def src(asset: str, lang: str, box, word: str, base: int, inks, **kw) -> Src:
    return Src(asset, lang, box, word, base, plain=True, inks=tuple(inks), **kw)


# --- Casino booth BUY QI COINS -> QI MÜNDID (DesertTiles, three animation frames 48 px apart) ----------------------
# Dark capitals 7-8 rows tall (some bounce a row up or down), their rounded corners dark green, 1 px apart, on the
# green plate. The star under the middle of the sign stays: letters keep off it (en's letters sit just above it).
# Frames 2 and 3 draw the same letters as frame 1, so every frame takes frame 1's. M O N E T Q I from it-IT (MONETE
# QI; it-IT sets its letters a row lower than en, so they are cut a row up, on en's bottom row; the star under
# it-IT's E is left out of the cut), U from en (BUY). Ü: en's U with two dots like the dot of en's i. D: it-IT's O
# with its left side a straight stem.
QI_INKS = ((16, 45, 63, 255), (0, 105, 43, 255))
QI_DOT = (16, 45, 63, 255)


def qi_alphabet() -> Alphabet:
    def s(lang, box, word, base=186):
        return src(DESERT, lang, box, word, base, QI_INKS)

    def u_dots(g):
        U = g("U")
        px = dict(U.glyph.px)
        top = U.glyph.top
        px[(0, top - 2)] = QI_DOT
        px[(U.glyph.w - 1, top - 2)] = QI_DOT
        return Letter(Glyph(px), U.src)

    def d_from_o(g):
        o = g("O").glyph
        px = {p: c for p, c in o.px.items() if p[0] >= 1}
        for y in range(o.top, o.bottom + 1):
            px[(0, y)] = QI_DOT
        return Letter(Glyph(px), g("O").src)

    return Alphabet(
        [s("it-IT", (36, 177, 52, 189), "MON", 187), s("it-IT", (52, 177, 66, 187), "ETE", 187),
         s("it-IT", (66, 177, 78, 189), "QI", 187), s("en", (36, 177, 48, 189), "BUY")],
        build={"Ü": ("en's U with two dots like the dot of en's i", u_dots),
               "D": ("it-IT's O with its left side a straight stem", d_from_o)})


QI = qi_alphabet()


def qi_recipe(dx: int, star_top: int) -> Recipe:
    region = f"Maps/DesertTiles@{36 + dx},176,43,16"
    x0, x1, cx = 37 + dx, 77 + dx, 54 + dx
    # free: above the star, beside its top pixel, and a pixel off its wider rows
    room = ((x0, 177, x1, star_top), (x0, star_top, cx, star_top + 1), (cx + 1, star_top, x1, star_top + 1),
            (x0, star_top + 1, cx - 3, 189), (cx + 4, star_top + 1, x1, 189))
    area = TextArea(f"e2-qi-{dx}", DESERT, (x0, 177, x1, 189), 186, "QI MÜNDID", QI, spacing=1, space=2,
                    centre=56 + dx, context=(32 + dx, 172, 82 + dx, 194))
    return Recipe(region, area, [Option("QI MÜNDID")], room=room,
                  note="the star under the text stays: letters keep off it", review=Review(approved="QI MÜNDID"))


# owner (2026-12-08): try "osta Qi Münte", osta and Münte in a smaller font. es-ES (Monedas Qi) and pt-BR (Moedas
# Qi) letter their words in a small hand: lowercase on 5 rows, its M 6 rows, 1 px apart, over the star's row
# (cut with the baseline two rows lower, so they keep es's height on the sign). M o n e a s from es; Q and i are
# en's own "Qi" (the brand stays big). Built: t (a 6-row stem crossed one row from its top, its foot turning
# right, as the hand's round corners do) and ü (es n upside down, with two dots like en's i dot).
QI_CORNER = (0, 105, 43, 255)


def qi_small_alphabet() -> Alphabet:
    def s(lang, box, word, base):
        return src(DESERT, lang, box, word, base, QI_INKS)

    def t(g):
        px = {(1, y): QI_DOT for y in range(-6, 0)}
        px.update({(0, -5): QI_DOT, (2, -5): QI_DOT, (1, 0): QI_CORNER, (2, 0): QI_DOT})
        return Letter(Glyph(px), g("n").src)

    def u_umlaut(g):
        n = g("n").glyph
        px = {(x, n.bottom + n.top - y): c for (x, y), c in n.px.items()}
        top = min(y for _, y in px)
        px[(0, top - 2)] = QI_DOT
        px[(max(x for x, _ in px), top - 2)] = QI_DOT
        return Letter(Glyph(px), g("n").src)

    return Alphabet(
        [s("es-ES", (36, 178, 69, 186), "Monedas", 186),
         # en's Q and i: the star's top pixel sits between them on row 186, so they are cut by columns above it
         Cols("Q", s("en", (49, 177, 57, 186), "Qi", 186), 49, 54), Cols("i", s("en", (49, 177, 57, 186), "Qi", 186), 55, 57)],
        build={"t": ("t: a stem of the hand's M height crossed one row from the top", t),
               "ü": ("ü: es n upside down with two dots", u_umlaut)}, derive=False)


QI_SMALL = qi_small_alphabet()


# owner (2026-12-09): "osta" and "münte" still look as big as the rest; make them smaller so they fit. A tiny hand
# drawn here: lowercase on 4 rows (t and d 5), the capital M 5 rows, 1 px letters in the sign's dark ink; the Qi stays
# in en's big letters (the brand). The plate holds 40 px: osta + Qi + Münte is 44-46 px even in 3 px letters, so that
# option is still too wide; Qi Münte and Qi Mündid fit with room to spare.
TINY = {
    "o": [".#.", "#.#", "#.#", ".#."], "s": [".##", "##.", "..#", "##."], "t": [".#.", "###", ".#.", ".#.", "..#"],
    "a": [".##", "#.#", "#.#", ".##"], "e": [".#.", "#.#", "###", ".##"], "n": ["##.", "#.#", "#.#", "#.#"],
    "m": ["##.##", "#.#.#", "#.#.#", "#.#.#"], "ü": ["#.#", "...", "#.#", "#.#", "#.#", ".##"],
    "d": ["..#", ".##", "#.#", "#.#", ".##"], "i": ["#", ".", "#", "#", "#"],
    "M": ["#...#", "##.##", "#.#.#", "#...#", "#...#"],
}


class TinyHand:
    """The tiny lowercase hand for everything but the brand: ``Q`` and the ``i`` right after it come from
    ``fallback`` (en's big letters), every other letter is drawn from ``TINY``."""

    def __init__(self, fallback):
        self.fallback = fallback
        self.after_q = False

    def __call__(self, cut, ch: str) -> Letter:
        after_q, self.after_q = self.after_q, ch == "Q"
        if ch == "Q" or (ch == "i" and after_q):
            return self.fallback(cut, ch)
        rows = TINY[ch]
        h = len(rows)
        return Letter(Glyph({(x, y - h): QI_DOT for y, row in enumerate(rows) for x, c in enumerate(row)
                             if c == "#"}), None)


def qi_options(dx: int) -> list[Option]:
    why = "owner (2026-12-08): try osta Qi Münte, osta and Münte smaller"
    sup = "owner (2026-12-09): osta and Münte still look as big as the rest: a smaller hand (options after)"
    tiny = TinyHand(QI_SMALL)
    return [Option("osta Qi Münte", {"letters": QI_SMALL}, note=why + "; es-ES's small hand, 2 px spaces",
                   superseded=sup),
            Option("osta Qi Münte", {"letters": QI_SMALL, "space": 1, "centre": 57 + dx},
                   note=why + "; 1 px spaces (as tight as it goes)", superseded=sup),
            Option("Qi Münte", {"letters": QI_SMALL}, note="without osta: what fits", superseded=sup),
            Option("osta Qi Münte", {"letters": tiny, "space": 1, "centre": 56 + dx},
                   note="owner (2026-12-09): osta and Münte in a tiny hand (4 rows), 1 px spaces; still wider than "
                        "the plate"),
            Option("Qi Münte", {"letters": tiny, "space": 2, "centre": 56 + dx},
                   note="the tiny hand without osta: fits"),
            Option("Qi Mündid", {"letters": tiny, "space": 2, "centre": 56 + dx},
                   note="owner (2026-12-09): the alternative, Mündid in the tiny hand under the big Qi")]


RECIPES: list = [qi_recipe(0, 186), qi_recipe(48, 186), qi_recipe(96, 187)]
for _r, _dx in zip(RECIPES, (0, 48, 96)):
    _r.options[0].superseded = "owner (2026-12-08): osta Qi Münte, osta and Münte smaller (options after it)"
    _r.options += qi_options(_dx)
    _r.review = Review(revised="owner (2026-12-09): osta and Münte smaller; and the alternative Qi Mündid",
                       ask="osta Qi Münte is wider than the 40 px plate even in the tiny hand: Qi Münte, or Qi Mündid?",
                       recommend="Qi Mündid")


# --- OASIS -> OAAS (DesertTiles): slanted blue capitals with pale green corners on the striped plate; the palm
# stays. The slanted letters share columns, so they are cut at given columns (en OASIS: O 39-43, A 44-48, ...)
# and set as en sets them: O and A box to box, a column between A and S.
OASIS_INKS = ((30, 140, 204, 255), (136, 204, 155, 255))
OASIS = Alphabet([src(DESERT, "en", (38, 320, 64, 328), "OASIS", 327, OASIS_INKS,
                    splits=(44, 50, 55, 59))])
RECIPES.append(Recipe(
    "Maps/DesertTiles@35,318,45,12",
    TextArea("e2-oasis", DESERT, (38, 320, 64, 328), 327, "OAAS", OASIS, spacing=0,
             kern={("A", "A"): 1, ("A", "S"): 1}, context=(32, 314, 83, 333)),
    [Option("OAAS")], note="the palm on the right stays", review=Review(approved="OAAS")))


# --- Fair booth SHOP -> POOD (Festivals): 3x5 square capitals in one dark brown, 1 px apart, on the green plate ---
FESTIVALS = "Maps/Festivals"
SHOP_INK = (86, 32, 2, 255)


def d_from_square_o(g):
    """D in a square font: its O without the two right-hand corners."""
    o = g("O").glyph
    right = o.w - 1
    return without(g("O"), [(right, o.top), (right, o.bottom)])


FAIR_SHOP = Alphabet([src(FESTIVALS, "en", (186, 69, 207, 76), "SHOP", 74, (SHOP_INK,))],
                     build={"D": ("en's O without its right-hand corners", d_from_square_o)})
def d_round_wide(g):
    """A 4 px D: en's O's left side and its top and bottom rows, its right side a column further out (the corners
    left open, rounded), so POOD is 16 px and sits centred on the 18 px plate with 1 px either side."""
    o = g("O").glyph
    r = o.w - 1
    px = {(x, y): c for (x, y), c in o.px.items() if x == 0 or y in (o.top, o.bottom)}
    px.update({(r + 1, y): c for (x, y), c in o.px.items() if x == r and o.top < y < o.bottom})
    return Letter(Glyph(px), g("O").src)


FAIR_SHOP_WIDE_D = Alphabet([src(FESTIVALS, "en", (186, 69, 207, 76), "SHOP", 74, (SHOP_INK,))],
                            build={"D": ("en's O with its right side a column further out (a 4 px D)", d_round_wide)})
POOD_OLD = ("owner (2026-12-08): centre it; the old POOD (15 px) sat as the English SHOP does, 1 px from the "
            "plate's left edge and 2 px from its right")
RECIPES.append(Recipe(
    "Maps/Festivals@181,65,39,14",
    TextArea("e2-fair-shop", FESTIVALS, (188, 70, 206, 75), 74, "POOD", FAIR_SHOP, spacing=1, centre=196,
             context=(178, 62, 222, 82)),
    # the plate's inside is x 188..205 (18 px); 3 px letters 1 px apart make 15, which cannot sit centred
    [Option("POOD", superseded=POOD_OLD),
     Option("POOD", {"letters": FAIR_SHOP_WIDE_D, "centre": 197},
            note="centred: a 4 px D makes the word 16 px, 1 px free on both sides"),
     Option("POOD", {"centre": 197}, note="the 15 px word one column right: 2 px free left, 1 px right")],
    room=((188, 70, 206, 75),),
    review=Review(revised="owner: centre POOD (it sat a column left)", ask="the 4 px D (exactly centred) or the "
                  "word one column right?", recommend="the 4 px D")))


# --- Planter board PIERRE'S -> PIERRE (Festivals): orange capitals 4 rows lit (two oranges) over a dark orange
# bottom row, on the brown board; the board's dark edge runs under them. P I E R ' from en (PIERRE'S; its second E
# touches the apostrophe through its bottom row: cut at column 401). PIERRE'I POOD needs an O and a D, which no
# variant draws in this lettering: O is ru-RU's П closed with the bottom row of ru-RU's Ь, D that O without its
# right-hand corners.
PIERRE_INKS = ((255, 148, 0, 255), (227, 114, 0, 255), (179, 73, 0, 255))


def o_from_pe(g):
    pe, soft = g("П"), g("Ь")
    bottom = part(soft, rows=(0, 1))
    return union((pe, 0, 0), (bottom, 0, 0))


PIERRE = Alphabet(
    [src(FESTIVALS, "en", (372, 101, 412, 107), "PIERRE'S", 106, PIERRE_INKS, splits=(401,)),
     src(FESTIVALS, "ru-RU", (382, 101, 407, 107), "ПЬЕРА", 106, PIERRE_INKS)],
    build={"O": ("ru-RU's П closed with the bottom row of ru-RU's Ь", o_from_pe),
           "D": ("that O without its right-hand corners", d_from_square_o)})
RECIPES.append(Recipe(
    "Maps/Festivals@369,97,46,14",
    TextArea("e2-pierre", FESTIVALS, (374, 101, 409, 107), 106, "PIERRE", PIERRE, spacing=1,
             context=(365, 93, 419, 112)),
    [Option("PIERRE'I"), Option("PIERRE"), Option("PIERRE'I POOD")], room=((374, 101, 409, 107),),
    review=Review(approved="PIERRE'I")))


# --- Strength game STRENGTH -> JÕUD (Festivals): hand-lettered red capitals 7 rows tall on the flat brown plate -----
# O from fr-FR (FORCE). The plate has one free row above the capitals, too little for a tilde over a full O: hu-HU
# (ERŐ) sets its Ő as a short 4-row O under its accent, so Õ is hu-HU's Ő with its accent (two short strokes)
# moved a column left, over the middle, as a tilde. U: fr-FR's O open at the top (its top row becomes the stems'
# tops). D: fr-FR's O with square left corners. J: fr-FR's O's right stem run up to the top row, its bottom hook
# kept. No variant draws J, U or D in this lettering.
STRENGTH_INK = (255, 56, 53, 255)


def strength_alphabet() -> Alphabet:
    def u_from_o(g):
        o = g("O").glyph
        px = {p: c for p, c in o.px.items() if p[1] != o.top}
        px[(0, o.top)] = px[(0, o.top + 1)]
        px[(o.w - 1, o.top)] = px[(o.w - 1, o.top + 1)]
        return Letter(Glyph(px), g("O").src)

    def d_from_o(g):
        o = g("O").glyph
        px = dict(o.px)
        px[(0, o.top)] = px[(1, o.top)]
        px[(0, o.bottom)] = px[(1, o.bottom)]
        return Letter(Glyph(px), g("O").src)

    def j_from_o(g):
        o = g("O").glyph
        r = o.w - 1
        ink = o.px[(r, o.top + 1)]
        px = {p: c for p, c in o.px.items() if p[0] == r or p[1] >= o.bottom - 1}
        px = {p: c for p, c in px.items() if not (p[1] == o.bottom - 1 and 0 < p[0] < r)}
        for y in range(o.top, o.bottom):
            px[(r, y)] = ink
        return Letter(Glyph(px), g("O").src)

    def o_tilde(g):
        oo = g("Ő").glyph
        rows = sorted({y for _, y in oo.px})
        gap = next(b for a, b in zip(rows, rows[1:]) if b - a > 1)
        px = {}
        for (x, y), c in oo.px.items():
            px[(x - 1, y) if y < gap else (x, y)] = c
        return Letter(Glyph(px), g("Ő").src)

    return Alphabet(
        [src(FESTIVALS, "fr-FR", (433, 229, 465, 239), "FORCE", 237, (STRENGTH_INK,)),
         src(FESTIVALS, "hu-HU", (440, 229, 458, 239), "ERŐ", 237, (STRENGTH_INK,)),
         src(FESTIVALS, "en", (433, 230, 466, 239), "STRENGTH", 237, (STRENGTH_INK,))],
        build={"U": ("fr-FR's O open at the top", u_from_o),
               "D": ("fr-FR's O with square left corners", d_from_o),
               "J": ("fr-FR's O's right stem run up to the top, with its bottom hook", j_from_o),
               "Õ": ("hu-HU's short Ő with its accent moved a column left as a tilde", o_tilde)},
        derive=False)


# RAMM / TUGEVUS (owner, 2026-12-08: try them instead of JÕUD) are set in en's own narrow hand (STRENGTH: 7-row
# letters 2-4 px wide, 1 px apart), which TUGEVUS needs to fit. T G E S R from en; U, V, A, M drawn in its 1 px
# stroke (no variant draws them in this hand): U as en's H without its bar, closed by a full bottom row; V the
# same sides meeting in one pixel; A en's H with a pointed top; M en's N's stems with a V down to the middle row.


def _strength_drawn(rows: list[str]):
    def f(g):
        px = {(x, y - len(rows) + 1): STRENGTH_INK for y, row in enumerate(rows) for x, ch in enumerate(row)
              if ch == "#"}
        return Letter(Glyph(px), g("T").src)
    return f


STRENGTH_EN = Alphabet(
    [src(FESTIVALS, "en", (433, 230, 466, 239), "STRENGTH", 237, (STRENGTH_INK,))],
    build={"U": ("drawn: en H's sides closed by a bottom row", _strength_drawn(
               ["#.#", "#.#", "#.#", "#.#", "#.#", "#.#", "###"])),
           "V": ("drawn: en H's sides meeting at the bottom", _strength_drawn(
               ["#.#", "#.#", "#.#", "#.#", "#.#", ".#.", ".#."])),
           "A": ("drawn: en H with a pointed top", _strength_drawn(
               [".#.", "#.#", "#.#", "###", "#.#", "#.#", "#.#"])),
           "M": ("drawn: en N's stems with a V to the middle row", _strength_drawn(
               ["#...#", "##.##", "#.#.#", "#...#", "#...#", "#...#", "#...#"]))},
    derive=False)

RECIPES.append(Recipe(
    "Maps/Festivals@428,227,38,17",
    TextArea("e2-strength", FESTIVALS, (434, 230, 465, 239), 237, "JÕUD", strength_alphabet(), spacing=1,
             context=(424, 223, 470, 246)),
    [Option("JÕUD", superseded="owner (2026-12-08): try RAMM and TUGEVUS instead"),
     Option("RAMM", {"letters": STRENGTH_EN}, note="owner: try RAMM; in en's narrow hand"),
     Option("TUGEVUS", {"letters": STRENGTH_EN}, note="owner: try TUGEVUS; in en's narrow hand")],
    room=((434, 230, 465, 239),),
    review=Review(revised="owner: try RAMM and TUGEVUS instead of JÕUD", ask="RAMM or TUGEVUS?")))


# --- Small booth SHOP -> POOD (Festivals): slanted yellow capitals with a dark shadow down-left, on the brown board.
# The shadows touch the next letter, so letters are cut at the yellow's empty columns. P O from en (SHOP); D: en's P
# stem with en's O's right side.
SMALL_INKS = ((255, 213, 0, 255), (86, 32, 2, 255))


def small_d(g):
    p, o = g("P"), g("O")
    return union((part(p, cols=(0, 2)), 0, 0), (part(o, cols=(2, 6)), 0, 0))


SMALL_SHOP = Alphabet([src(FESTIVALS, "en", (481, 247, 511, 253), "SHOP", 252, SMALL_INKS, by_ink=True),
                       src(FESTIVALS, "hu-HU", (481, 247, 511, 253), "BOLT", 252, SMALL_INKS, by_ink=True)],
                      build={"D": ("en's P's stem with en's O's right side", small_d)}, derive=False)
RECIPES.append(Recipe(
    "Maps/Festivals@481,245,29,8",
    TextArea("e2-small-shop", FESTIVALS, (482, 247, 510, 253), 252, "POOD", SMALL_SHOP, spacing=0,
             centre=495.5, context=(476, 241, 515, 256)),
    [Option("POOD")],
    review=Review(approved="POOD")))


# --- Fair banner Stardew Valley Fair -> Stardew Valley laat (Festivals): peach script with a pink edge on the purple
# cloth. "Stardew Valley" is the game's name and stays exactly as drawn (copied back from en onto the clean cloth);
# only "Fair" becomes "laat". Letters from en, cut at their columns (the script letters share columns with their
# neighbours): l the first l of Valley, a the a of Fair, t the t of Stardew; each keeps its own height in the script.
BANNER_INKS = ((255, 159, 132, 255), (205, 89, 143, 255))


def banner_src(box) -> Src:
    return src(FESTIVALS, "en", box, "?", 200, BANNER_INKS)


BANNER = Alphabet([Cols("l", banner_src((403, 180, 420, 206)), 407, 411),
                   Cols("a", banner_src((452, 193, 462, 206)), 454, 459),
                   Cols("t", banner_src((355, 180, 372, 206)), 362, 368)])
RECIPES.append(Recipe(
    "Maps/Festivals@354,178,124,29",
    TextArea("e2-fair-banner", FESTIVALS, (355, 180, 476, 206), 200, "laat", BANNER, spacing=1, centre=458,
             moves=(((355, 180, 443, 206), 0, 0),), context=(350, 175, 481, 210)),
    [Option("laat", note="Stardew Valley kept as drawn; Fair -> laat")],
    room=((355, 180, 476, 206),),
    note="the name Stardew Valley is kept as drawn (en's pixels); the room for laat is right of it",
    review=Review(approved="laat")))


# --- Trout derby board The Annual / TROUT / DERBY (FishingDerbyTiles) -------------------------------------------
# Bold capitals 9 rows tall, 2 px strokes, dark olive with a lighter olive edge, on the olive board between the
# yellow side stripes (free columns 71-119). en sets them 2 columns apart (TROUT DERBY), ru-RU 1 column apart
# (ТУРНИР). Owner: two lines, "Annual" dropped. Letters: T R O U E from en, I from fr-FR (TRUITE); F L - P from
# en's E and R (glyph_build); K: en's R's stem and leg, the leg mirrored for the upper arm; Ü: en's U with two 2x2
# dots in the free row between the lines. No variant draws S, V or A in this lettering (red boxes): the texts that
# need them don't fit anyway.
DERBY = "Maps/FishingDerbyTiles"
DERBY_INKS = ((105, 91, 41, 255), (142, 110, 49, 255))


def _drawn(rows: list[str], src=None) -> Letter:
    """A letter from a 9-row pattern (top row first, the last row on the baseline): ``0`` the dark olive, ``1`` the
    lighter edge pixel."""
    ink = {"0": DERBY_INKS[0], "1": DERBY_INKS[1]}
    h = len(rows)
    return Letter(Glyph({(x, y - h + 1): ink[c] for y, r in enumerate(rows) for x, c in enumerate(r) if c in ink}), src)


def derby_alphabet() -> Alphabet:
    def s(lang, word, row0, base):
        return src(DERBY, lang, (69, row0, 123, base + 1), word, base, DERBY_INKS)

    def k_from_r(g):
        r = g("R").glyph.px
        top = min(y for _, y in r)
        px = {}
        for (x, y), c in r.items():
            dy = y - top                      # 0..8
            if x <= 1:
                px[(x, y)] = c                # the stem
            elif dy >= 6:
                px[(x, y)] = c                # the leg
                px[(x, top + 8 - dy)] = c     # mirrored: the upper arm
            elif dy in (3, 5) and x <= 4 or dy == 4 and x <= 3:
                px[(x, y)] = c                # the joint
        return Letter(Glyph(px), g("R").src)

    def u_dots(g):
        u = g("U")
        px = dict(u.glyph.px)
        ink = DERBY_INKS[0]
        top = u.glyph.top
        for x0 in (1, u.glyph.w - 3):
            for dx in (0, 1):
                for y in (top - 3, top - 2):
                    px[(x0 + dx, y)] = ink
        return Letter(Glyph(px), u.src)

    build = {"K": ("en's R: its stem and leg, the leg mirrored for the upper arm", k_from_r),
             "Ü": ("en's U with two 2x2 dots in the free row between the lines", u_dots)}
    return Alphabet(
        [s("en", "TROUT", 143, 152), s("en", "DERBY", 155, 164), s("fr-FR", "TRUITE", 155, 164)], build=build)


DERBY_LINES = ((152, 95.5), (164, 95.5))

# owner (2026-12-09): "Forelli / püügi / võistlus" on three lines. VÕISTLUS in the board's 7 px letters is about 58 px for
# the 47 px between the yellow side stripes (x 73-118), and no variant draws G, S or V in this lettering. So a
# condensed hand of the same bold strokes is drawn here: 8 rows, 5 px letters (T 6, I 2) with 2 px stems around a
# 1 px hole, in the board's dark olive. Three lines of 8 rows leave 3 free rows under the first line (the umlaut of Ü:
# one row, with a free row either side) and 4 under the second (the tilde of Õ: two rows, with a free row either side).
DERBY_COND = {
    "F": ["00000", "00000", "00...", "0000.", "00...", "00...", "00...", "00..."],
    "O": [".000.", "00.00", "00.00", "00.00", "00.00", "00.00", "00.00", ".000."],
    "R": ["0000.", "00.00", "00.00", "0000.", "000..", "00.0.", "00.00", "00.00"],
    "E": ["00000", "00000", "00...", "0000.", "00...", "00...", "00000", "00000"],
    "L": ["00...", "00...", "00...", "00...", "00...", "00...", "00000", "00000"],
    "I": ["00"] * 8,
    "P": ["0000.", "00.00", "00.00", "0000.", "00...", "00...", "00...", "00..."],
    "U": ["00.00"] * 7 + [".000."],
    "G": [".000.", "00.00", "00...", "00...", "00000", "00.00", "00.00", ".000."],
    "S": [".0000", "00.00", "00...", ".000.", "...00", "...00", "00.00", "0000."],
    "V": ["00.00"] * 5 + [".000.", ".000.", "..0.."],
    "T": ["000000", "000000"] + ["..00.."] * 6,
}
DERBY_COND["Ü"] = ["00.00", ""] + DERBY_COND["U"]
DERBY_COND["Õ"] = [".00.0", "0.00.", ""] + DERBY_COND["O"]


def derby_condensed(cut, ch: str) -> Letter:
    rows = DERBY_COND.get(ch)
    if rows is None:
        raise TextureError(f"no letter {ch!r}")
    ink = DERBY_INKS[0]
    h = len(rows)
    return Letter(Glyph({(x, y - h + 1): ink for y, r in enumerate(rows) for x, c in enumerate(r) if c == "0"}), None)


DERBY3_LINES = ((141, 95.5), (152, 95.5), (164, 95.5))
DERBY3_ROOM = ((73, 133, 119, 168),)  # between the side stripes, down to the rounded bottom
DERBY_3 = "owner (2026-12-09): Forelli / püügi / võistlus on three lines (the option after these)"
DERBY_UP = "owner (2026-12-08): FORELLI ran into the yellow side stripes; moved up a line (last options)"
RECIPES.append(Recipe(
    "Maps/FishingDerbyTiles@69,134,54,33",
    TextArea("e2-derby", DERBY, (71, 133, 120, 166), 164, "FORELLI- / VÕISTLUS", derby_alphabet(), spacing=2,
             space=4, lines=DERBY_LINES, context=(64, 128, 126, 168)),
    [Option("FORELLI / PÜÜK", {"spacing": 1}, note="owner: OK at 1 column apart, as ru-RU sets its letters",
            superseded=DERBY_UP),
     Option("FORELLI / PÜÜK", superseded=DERBY_UP),
     Option("FORELLI- / VÕISTLUS", superseded=DERBY_3),
     Option("FORELLI- / VÕISTLUS", {"spacing": 1}, note="1 column apart, as ru-RU sets its letters",
            superseded=DERBY_3),
     Option("FORELLI / VÕISTLUS", {"spacing": 1}, superseded=DERBY_3),
     Option("KALA / VÕISTLUS", {"spacing": 1}, superseded=DERBY_3),
     # FORELLI on the line of "The Annual" (rows 134-142), clear of the yellow stripes (rows 147-151 and 158-162)
     Option("FORELLI / PÜÜK", {"spacing": 1, "lines": ((142, 95.5), (164, 95.5))},
            note="owner: FORELLI up a line (where 'The Annual' is), clear of the side stripes; PÜÜK stays",
            superseded=DERBY_3),
     Option("FORELLI / PÜÜK", {"spacing": 1, "lines": ((142, 95.5), (155, 95.5))},
            note="FORELLI up a line, PÜÜK under it (the two lines kept together)", superseded=DERBY_3),
     # owner (2026-12-09): "Forelli / püügi / võistlus" on three lines; the sign is lettered in capitals, so the
     # capitals are drawn (all caps only where the original is)
     Option("FORELLI / PÜÜGI / VÕISTLUS", {"spacing": 1, "letters": derby_condensed, "lines": DERBY3_LINES},
            note="owner (2026-12-09): three lines in a condensed hand of the same strokes (5 px letters), clear "
                 "of the side stripes", room=DERBY3_ROOM)],
    room=((71, 133, 120, 166),),
    note="the yellow side stripes stay; 9-row capitals: about 6 letters a line (7 with ru-RU's 1-column spacing)",
    review=Review(revised="owner (2026-12-09): Forelli / püügi / võistlus on three lines (the last option)")))


# --- Squid / Fest posters (FishingDerbyTiles): thin lilac script on the paper. Letters cut at their columns (the
# script shares columns); the rows of a source box keep other words and the tentacle out.
LILAC = ((189, 140, 204, 255), (186, 137, 199, 255))


def poster(lang, box, ch, x0, x1, base) -> Cols:
    return Cols(ch, src(DERBY, lang, box, ch, base, LILAC), x0, x1)


def p_from_q(g):
    return mirror(g("q"))


POSTER = Alphabet([
    poster("en", (3, 131, 26, 147), "q", 12, 16, 143), poster("en", (3, 131, 26, 147), "u", 16, 19, 143),
    poster("en", (3, 131, 26, 147), "i", 19, 22, 143), poster("en", (3, 131, 26, 147), "d", 22, 25, 143),
    poster("fr-FR", (41, 131, 60, 141), "C", 41, 46, 139), poster("fr-FR", (41, 135, 60, 141), "a", 46, 50, 139),
    poster("fr-FR", (41, 131, 60, 141), "l", 50, 52, 139), poster("fr-FR", (41, 131, 60, 141), "-", 57, 59, 139),
    poster("fr-FR", (41, 141, 60, 147), "m", 43, 50, 145), poster("fr-FR", (41, 141, 60, 147), "r", 54, 58, 145),
    poster("ru-RU", (3, 131, 25, 141), "K", 7, 14, 139)],
    build={"p": ("en's q mirrored", p_from_q)}, derive=False)

RECIPES.append(Recipe(
    "Maps/FishingDerbyTiles@40,131,19,19",
    TextArea("e2-fest", DERBY, (40, 131, 59, 147), 143, "pidu", POSTER, spacing=1, context=(35, 127, 62, 152)),
    [Option("pidu")], room=((40, 134, 59, 147), (40, 131, 51, 134), (56, 131, 59, 134)),
    note="the ring ornament above and the underline stay; p's descender crosses the underline as en's q does",
    review=Review(approved="pidu")))
RECIPES.append(Recipe(
    "Maps/FishingDerbyTiles@5,131,23,25",
    TextArea("e2-squid", DERBY, (4, 131, 26, 147), 143, "Kalmaari", POSTER, spacing=1,
             context=(0, 127, 30, 152)),
    [Option("keep Squid"), Option("Kal- / maar", {"lines": ((138, None), (144, None)), "left": 4},
                                  note="two lines, as fr-FR, from the paper's left edge"),
     Option("Kala", {"left": 4}, note="'fish': the poster pair reads Kala / pidu")],
    room=((4, 134, 25, 147), (4, 131, 12, 134), (17, 131, 25, 134)),
    note="K from ru-RU, a l m r - from fr-FR (Calamar), i from en; the ring ornament and the tentacle stay",
    review=Review(deferred="keep the English for now: tilted Kalmaar lettering in a later phase, with the seed "
                           "poster")))


# --- Joja poster slogan Join us. Thrive. -> Liitu! Õitse! (MovieTheaterJoja_TileSheet): thin one-colour letters,
# capitals 9 rows, x-height 5, on the flat blue under the Joja wordmark (which stays, with its sparkle; its j
# reaches down to row 167). Cut from en at their columns: i u s e o, T. Built from them (no variant draws them in
# this lettering; ru-RU's slogan is Cyrillic): L = T's stem with 4 px of T's bar at its foot; t = T's stem as tall
# as i with its dot, crossed by 3 px of T's bar; ! = en's i upside down; Õ = an O of T's stem (both sides) and 3 px
# of T's bar (top and bottom), with a one-pixel ~ a row above it.
JOJA_SHEET = "Maps/MovieTheaterJoja_TileSheet"
JOJA_J = "owner (2026-12-09): add space so Liitu. and Õitse. sit on either side of the j (the option after these)"
JOJA_TAGLINE = "owner (2026-12-08): the Joja tagline is Liitu. Õitse. everywhere (data/phrases.json joja-tagline)"
SLOGAN_INK = (145, 154, 247, 255)


def slogan_alphabet() -> Alphabet:
    def c(ch, x0, x1, row0=169):
        return Cols(ch, src(JOJA_SHEET, "en", (27, row0, 118, 178), ch, 176, (SLOGAN_INK,)), x0, x1)

    def tee(g):
        """T as (stem rows, bar columns) relative to the baseline."""
        t = g("T").glyph.px
        top = min(y for _, y in t)
        stem_x = max(set(x for x, y in t if y == top + 2), key=lambda x: x)
        return top, stem_x, sorted(x for x, y in t if y == top)

    def L(g):
        top, sx, bar = tee(g)
        px = {(0, y): SLOGAN_INK for y in range(top, 1)}
        px.update({(i, 0): SLOGAN_INK for i in range(4)})
        return Letter(Glyph(px), None)

    def t(g):
        top_i = g("i").glyph.top
        px = {(1, y): SLOGAN_INK for y in range(top_i, 1)}
        px.update({(i, top_i + 2): SLOGAN_INK for i in range(3)})
        return Letter(Glyph(px), None)

    def bang(g):
        i = g("i").glyph
        return Letter(Glyph({(x, i.top - y): col for (x, y), col in i.px.items()}), None)

    def O_tilde(g):
        top, sx, bar = tee(g)
        px = {}
        for y in range(top + 1, 0):
            px[(0, y)] = px[(4, y)] = SLOGAN_INK
        for x in (1, 2, 3):
            px[(x, top)] = px[(x, 0)] = SLOGAN_INK
        for x, dy in ((0, 2), (1, 3), (2, 3), (3, 2), (4, 3)):  # a one-pixel ~ over the O, a row above it
            px[(x, top - dy)] = SLOGAN_INK
        return Letter(Glyph(px), None)

    def m(g):
        # en's u upside down (its stems and round), twice: three stems, two arches, 1 px strokes as u
        px = {(x, y): SLOGAN_INK for x in (0, 3, 6) for y in range(-3, 1)}
        px.update({(x, -4): SLOGAN_INK for x in (0, 1, 2, 4, 5)})
        return Letter(Glyph(px), None)

    def a(g):
        # en's o closed on the right by a full stem with u's foot tail: the single-storey a of the wordmark
        o = g("o").glyph
        px = dict(o.px)
        px.update({(o.w - 1, y): SLOGAN_INK for y in range(-4, 1)})
        px[(o.w, 0)] = SLOGAN_INK
        return Letter(Glyph(px), None)

    def gee(g):
        # en's o with its right side run down two rows below the line and turned back under it
        o = g("o").glyph
        px = dict(o.px)
        px.update({(o.w - 1, y): SLOGAN_INK for y in range(-4, 2)})
        px.update({(x, 2): SLOGAN_INK for x in range(1, o.w - 1)})
        return Letter(Glyph(px), None)

    return Alphabet([c("i", 44, 45), c("u", 55, 61), c("s", 62, 67), c("T", 74, 81, 168), c("e", 102, 107),
                     c("o", 38, 43, 170), c(".", 68, 69)],
                    build={"L": ("en's T's stem with 4 px of its bar at the foot", L),
                           "t": ("en's T's stem as tall as en's i, crossed by 3 px of T's bar", t),
                           "!": ("en's i upside down", bang),
                           "Õ": ("an O of en's T's stem and bar pieces, with a one-pixel ~ above", O_tilde),
                           "m": ("en's u upside down, twice: three stems and two arches", m),
                           "a": ("en's o closed by a full right stem with u's foot tail", a),
                           "g": ("en's o with its right side run two rows below the line and turned under", gee)},
                    derive=False)


RECIPES.append(Recipe(
    "Maps/MovieTheaterJoja_TileSheet@27,138,90,39",
    TextArea("e2-joja-slogan", JOJA_SHEET, (27, 165, 118, 178), 176, "Liitu! Õitse!", slogan_alphabet(),
             spacing=1, space=4, context=(22, 133, 122, 181)),
    [Option("Liitu meiega. Õitse.", note="the game text's tagline; m, g and a built from the board's u and o",
            superseded=JOJA_TAGLINE),
     Option("Liitu. Õitse.", note="the agreed tagline (data/phrases.json joja-tagline)", superseded=JOJA_J),
     Option("Liitu! Õitse!", note="the earlier render", superseded=JOJA_TAGLINE),
     Option("Liitu. Õitse.", {"space": 11, "centre": 67.5},
            note="owner (2026-12-09): Liitu. ends left of the j's tail and Õitse. starts right of it (the j is "
                 "x 61-69 of the sheet)", room=((27, 168, 118, 180), (27, 165, 60, 168), (70, 165, 118, 168)))],
    room=((27, 168, 118, 180), (27, 165, 60, 168), (72, 165, 118, 168)),
    note="the Joja wordmark and sparkle stay (a brand); only the slogan is new. g's tail takes two rows of the flat "
         "blue under the line (the board goes on below the inventory rect)",
    review=Review(revised="owner (2026-12-08): the agreed Joja tagline Liitu. Õitse. everywhere, as on the other "
                          "Joja images")))


# --- Crate THIS SIDE UP / FRAGILE -> SEE POOL ÜLES / HABRAS (desert_festival_tilesheet): tiny stamped capitals
# (2-3 px wide, 4-5 rows, bouncing a row up or down) in a darker wood brown, and FRAGILE mirrored on the label in a
# lighter brown. Top line from en (T H I S D E U P); O: en's U with its top row closed by U's bottom row; L: en's U's
# left stem and bottom row; Ü: en's U with two dots a row above it. The label keeps its mirror writing: HABRAS is set
# backwards with every letter mirrored; A R from en's FRAGILE (cut mirrored, as drawn); H S from the top line,
# mirrored and in the label colour; B: en's D with E's middle bar, mirrored.
CRATE_SHEET = "Maps/desert_festival_tilesheet"
STAMP, LABEL = (150, 78, 6, 255), (198, 112, 5, 255)


def crate_top() -> Alphabet:
    s = src(CRATE_SHEET, "en", (169, 308, 207, 313), "THIS SIDE UP", 311, (STAMP,))

    def big_o(g):
        u = g("U").glyph
        px = {p: c for p, c in u.px.items() if p[1] != u.top}
        for (x, y), c in u.px.items():
            if y == u.bottom:
                px[(x, u.top)] = c
        return Letter(Glyph(px), None)

    def L(g):
        u = g("U").glyph
        return Letter(Glyph({p: c for p, c in u.px.items() if p[0] == 0 or p[1] == u.bottom}), None)

    def U_dots(g):
        u = g("U").glyph
        px = dict(u.px)
        px[(0, u.top - 2)] = px[(u.w - 1, u.top - 2)] = STAMP
        return Letter(Glyph(px), None)

    return Alphabet([s], build={"O": ("en's U closed at the top with U's bottom row", big_o),
                                "L": ("en's U's left stem and bottom row", L),
                                "Ü": ("en's U with two dots a row above it", U_dots)}, derive=False)


def crate_label() -> Alphabet:
    """The label's letters as drawn (mirrored): A R from en's FRAGILE (cut at their columns: the stamp breaks
    some letters); H S D from the top line, mirrored and in
    the label colour; B: the top line's D with a middle bar like its top row, mirrored."""
    from image_e2 import recoloured
    top = src(CRATE_SHEET, "en", (169, 308, 207, 313), "THIS SIDE UP", 311, (STAMP,))
    lab = src(CRATE_SHEET, "en", (178, 317, 206, 323), "ELIGARF", 322, (LABEL,))  # stamped: some letters broken

    def flipped(ch):
        def f(g):
            m = mirror(recoloured(g(ch), {STAMP: LABEL}))
            return Letter(m.glyph.moved(-m.glyph.bottom), None)  # on the label's bottom row (the top line bounces)
        return f

    def B(g):
        d = recoloured(g("D"), {STAMP: LABEL}).glyph
        bar = {(x, (d.top + d.bottom) // 2): c for (x, y), c in d.px.items() if y == d.top}
        return mirror(Letter(Glyph({**d.px, **bar}), None))

    return Alphabet([Cols("A", lab, 194, 197), Cols("R", lab, 198, 201), top], build={"H": ("en's H, mirrored, in the label colour", flipped("H")),
                                       "S": ("en's S, mirrored, in the label colour", flipped("S")),
                                       "B": ("en's D with a middle bar like its top row, mirrored", B)},
                    derive=False)


class CrateAlphabet(Alphabet):
    """The top line's letters; a lower-case letter is the label's (mirrored) capital: the label line is written
    backwards in lower case ("sarbah" draws HABRAS in mirror writing)."""

    def __init__(self):
        top = crate_top()
        super().__init__(top.words, top.build, derive=False)
        self.label = crate_label()

    def get(self, cut, ch, _stack=()):
        if ch.islower():
            r = self.label.get(cut, ch.upper())
            return None if r is None else (r[0], "label: " + r[1])
        return super().get(cut, ch, _stack)


CRATE_LINES = ((311, None), (322, 192))
RECIPES.append(Recipe(
    "Maps/desert_festival_tilesheet@171,308,34,16",
    TextArea("e2-crate", CRATE_SHEET, (169, 306, 207, 324), 311, "SEE POOL ÜLES / sarbah", CrateAlphabet(),
             spacing=1, space=2, lines=CRATE_LINES, context=(164, 301, 211, 328)),
    [Option("ÜLES POOLE / sarbah", note="owner's text; label: HABRAS in mirror writing (typed backwards in lower "
                                        "case)"),
     Option("ÜLES / sarbah", note="UP alone; label: HABRAS in mirror writing"),
     Option("SEE POOL ÜLES / sarbah", note="the earlier proposal")],
    room=((171, 306, 207, 314), (180, 317, 205, 323)),
    note="the arrow left of the top line stays; the top line has the 36 columns right of it",
    review=Review(revised="owner asked for ÜLES POOLE: now the first option")))


# --- Free / Cactus -> Tasuta / kaktus (desert_festival_tilesheet_text): a thin hand-lettered green (with a grey-
# green end pixel on some strokes) on the transparent sheet, two lines. Cut from en at their columns: F (Free),
# a t s (Cactus). Built: T = F's top bar over F's stem moved under its middle; u = a's two sides closed by a's
# crossbar at the foot; k = t's stem run up to t's top with a's right side joined at its middle. Only zh-CN has a
# variant (Chinese); the international sheet has a picture instead (the owner's other option).
CACTUS_SHEET = "Maps/desert_festival_tilesheet_text"
CACTUS_INKS = ((78, 128, 66, 255), (150, 150, 114, 255))


def cactus_alphabet() -> Alphabet:
    line1 = src(CACTUS_SHEET, "en", (48, 4, 80, 14), "?", 12, CACTUS_INKS)
    line2 = src(CACTUS_SHEET, "en", (48, 14, 80, 23), "?", 21, CACTUS_INKS)
    ink = CACTUS_INKS[0]

    def T(g):
        f = g("F").glyph
        top = f.top
        bar = {p: c for p, c in f.px.items() if p[1] == top}
        stem = {(1, y): c for (x, y), c in f.px.items() if x == 0 and y > top}
        return Letter(Glyph({**bar, **stem}), None)

    def u(g):
        a = g("a").glyph
        sides = {p: c for p, c in a.px.items() if p[1] > a.top and p[0] in (0, a.w - 1)}
        foot = {(x, a.bottom): ink for x in range(a.w)}
        return Letter(Glyph({**sides, **foot}), None)

    def k(g):
        t, a = g("t").glyph, g("a").glyph
        px = {(0, y): ink for y in range(t.top - 2, t.bottom + 1)}
        mid = (a.top + a.bottom) // 2
        for (x, y), c in a.px.items():
            if x == a.w - 1 and y >= mid - 1:
                px[(x, y)] = c
        px[(1, mid)] = ink
        return Letter(Glyph(px), None)

    return Alphabet([Cols("F", line1, 52, 56), Cols("a", line2, 57, 60), Cols("t", line2, 65, 68),
                     Cols("s", line2, 71, 75)],
                    build={"T": ("en's F's top bar over its stem moved under the middle", T),
                           "u": ("en's a's sides closed by its crossbar at the foot", u),
                           "k": ("a stem as tall as en's t with en's a's right side joined at the middle", k)},
                    derive=False)


RECIPES.append(Recipe(
    "Maps/desert_festival_tilesheet_text@48,0,32,30",
    TextArea("e2-cactus", CACTUS_SHEET, (48, 0, 80, 30), 21, "Tasuta / kaktus", cactus_alphabet(), spacing=1,
             lines=((12, 62), (21, 63)), context=(44, 0, 84, 30)),
    [Option("Tasuta / kaktus")],
    note="two lines as en; the owner's other option is the international picture sheet (no text)",
    review=Review(approved="Tasuta / kaktus")))
