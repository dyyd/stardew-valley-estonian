"""Phase E step 2 text recipes (tools/image_e2.py) for the Joja Community Development form (JojaCDForm) and
Pierre's seed poster on the calendar (Billboard)."""

from __future__ import annotations

from image_e2 import Alphabet, Option, Recipe, Review, recoloured
from image_text import Cutter, Letter, Src, TextArea, part, union
from make_textures import Glyph

# --- Joja form lines ----------------------------------------------------------------------------------------------
# One-colour pixel font (as the shipped Minecarts -> Rööpakärud, image_areas_b): capitals and ascenders 10 rows,
# x-height 6, letters 2 columns apart, left-aligned at x 24 (left column) / 173 (right column), a dotted leader
# (every 3rd column) up to the price. Letters from en (Bus, Bridge, Greenhouse, Panning), tr-TR (Köprü: K and p;
# Sera: S) and hu-HU (Üvegház: v). The form has no l: it is the stem of en's h (9 rows, as tall as h).
# The clean bases of Bridge and Panning also removed their prices (25000g, 20000g); they are put back from the
# English art (``moves``), unchanged.

JOJA_FORM = "LooseSprites/JojaCDForm"
FORM_INK = (93, 90, 158, 255)


def _form(lang: str, box, word: str, base: int) -> Src:
    return Src(JOJA_FORM, lang, box, word, base, plain=True, inks=(FORM_INK,))


FORM = Alphabet(
    [_form("en", (23, 57, 47, 72), "Bus", 68),
     _form("en", (23, 87, 66, 102), "Bridge", 98),
     _form("en", (172, 87, 247, 102), "Greenhouse", 98),
     _form("en", (23, 117, 71, 132), "Panning", 128),
     _form("tr-TR", (23, 87, 60, 102), "Köprü", 98),
     _form("tr-TR", (172, 87, 203, 102), "Sera", 98),
     _form("hu-HU", (172, 87, 225, 102), "Üvegház", 98)],
    build={"l": ("the stem of en's h (Greenhouse)", lambda g: part(g("h"), cols=(0, 1)))},
    derive=False)


def form_line(region: str, box, base: int, left: int, leader, texts: list[str], price=None, note: str = "") -> Recipe:
    moves = ((price, 0, 0),) if price else ()
    x0, y0, x1, y1 = box
    area = TextArea("e2-form-" + texts[0].lower(), JOJA_FORM, box, base, texts[0], FORM, spacing=2, left=left,
                    leader=leader, moves=moves, context=(x0 - 4, y0 - 4, x1 + 46 if not price else x1 + 4, y1 + 4))
    return Recipe(region, area, [Option(t) for t in texts], note=note)


PRICE_NOTE = "the price (removed with the leader by the clean base) is put back from the English art"

FORM_RECIPES = [
    form_line("LooseSprites/JojaCDForm@23,56,54,16", (23, 57, 102, 72), 68, 24, (68, 3, 100), ["Buss"]),
    form_line("LooseSprites/JojaCDForm@172,87,80,15", (172, 87, 272, 102), 98, 173, (98, 3, 269), ["Kasvuhoone"]),
    form_line("LooseSprites/JojaCDForm@24,89,122,13", (23, 87, 146, 102), 98, 24, (98, 3, 101), ["Sild"],
              price=(104, 89, 146, 102), note=PRICE_NOTE),
    form_line("LooseSprites/JojaCDForm@23,116,122,24", (23, 117, 146, 132), 128, 24, (128, 3, 99), ["Kullapesu"],
              price=(102, 119, 146, 132), note=PRICE_NOTE),
]


# --- Pierre's seed poster (Billboard) -------------------------------------------------------------------------------
# Hand lettering on the pale paper (x 291-326; x 327 is its darker edge). The variants letter it in several sizes;
# the size used here is the small grey capitals of HIGH, ONLY and AT (5 rows, 3-5 columns, 1 column apart, light
# brown corner pixels), with K V L I from hu-HU (KIVÁLÓ), S O L D A from it-IT (SOLO, DA). Built from them: E (L with
# its foot as top and middle bars), U (O with its top row turned into stems), M (V upside down between the stems of
# H), P and R (D's top and an H's legs), ! and the hyphen (T's stem, L's foot).
# PIERRE'IS is set in the poster's multicoloured capitals (6 rows): P I E R R E from en, each in its own colour, the
# apostrophe from tr-TR (PIERRE'DE), the second I is en's I, the S es-ES's (PIERRES) in the next colour of the cycle.
# The paper is 36 px wide: 7 small capitals at most, so KVALITEETSED (12) can't be one line at the true size.

BILLBOARD = "LooseSprites/Billboard"
GREY = ((87, 87, 87, 255), (201, 149, 100, 255))
GREEN, TEAL, PURPLE = (47, 119, 33, 255), (33, 111, 119, 255), (81, 33, 119, 255)
COLOURS = ((167, 81, 33, 255), GREEN, (190, 145, 40, 255), PURPLE, TEAL, (119, 33, 72, 255))


def _poster(lang: str, box, word: str, base: int, inks=GREY, splits=()) -> Src:
    return Src(BILLBOARD, lang, box, word, base, plain=True, inks=inks, splits=splits)


SMALL = Alphabet(
    [_poster("en", (293, 139, 317, 146), "HIGH", 144),
     _poster("en", (295, 174, 316, 181), "ONLY", 179, splits=(310,)),
     _poster("en", (293, 182, 302, 189), "AT", 187),
     _poster("hu-HU", (292, 137, 320, 146), "KIVÁLÓ", 144),
     _poster("it-IT", (296, 173, 318, 180), "SOLO", 178),
     _poster("it-IT", (292, 181, 303, 188), "DA", 186),
     _poster("tr-TR", (315, 166, 316, 170), "'", 173, inks=COLOURS)],
    build={
        "E": ("hu's L with its foot (2 px) as the middle bar and its whole foot as the top bar",
              lambda g: union((g("L"), 0, 0), (part(g("L"), rows=(0, 1)), 0, -4),
                              (part(g("L"), rows=(0, 1), cols=(0, 2)), 0, -2))),
        "U": ("it's O with its top row replaced by its side columns",
              lambda g: union((part(g("O"), rows=(-3, 1)), 0, 0), (part(g("O"), rows=(-3, -2)), 0, -1))),
        "M": ("hu's V turned upside down between the two stems of en's H",
              lambda g: union((Letter(Glyph({(x, -4 - y): c for (x, y), c in g("V").glyph.px.items()}), None), 0, 0),
                              (part(g("H"), cols=(0, 1)), 0, 0), (part(g("H"), cols=(3, 4)), 1, 0))),
        "P": ("it's D's top bar and upper bowl, the bar repeated as the bowl's foot, on L's stem", lambda g: _p(g)),
        "R": ("P (see P) on en's H legs", lambda g: union((_p(g), 0, 0), (part(g("H"), rows=(-1, 1), cols=(3, 4)), 0, 0))),
        "!": ("en's T stem cut into a 3-row stroke and a dot",
              lambda g: union((part(g("T"), cols=(1, 2), rows=(-3, 0)), 0, -1), (part(g("T"), cols=(1, 2), rows=(0, 1)), 0, 0))),
        "-": ("hu's L foot (2 px) on the middle row", lambda g: union((part(g("L"), rows=(0, 1), cols=(0, 2)), 0, -2))),
    },
    derive=False)


def _p(g) -> Letter:
    """P: D's top bar and the upper half of its bowl, the bar repeated as the bowl's foot, on a full stem."""
    d = g("D")
    top = part(d, rows=(-4, -2))                          # ###. / #..#
    foot = part(d, rows=(-4, -3), cols=(0, 3))            # ###
    stem = part(g("L"), cols=(0, 1))                      # the 5-row stem
    return union((top, 0, 0), (foot, 0, 2), (stem, 0, 0))


EN_PIERRE = _poster("en", (303, 182, 326, 189), "PIERRE", 188, inks=COLOURS)
TR_PIERRE = _poster("tr-TR", (292, 166, 327, 174), "?", 173, inks=COLOURS)
ES_PIERRES = _poster("es-ES", (300, 181, 328, 189), "?", 187, inks=COLOURS)


def pierre_is(cut: Cutter) -> list[tuple[Letter, str]]:
    """The multicoloured PIERRE'IS, letter by letter (repeated letters keep their own colour)."""
    p, i, e1, r1, r2, e2 = (cut.letter(EN_PIERRE, ch, n) for ch, n in
                            (("P", 0), ("I", 0), ("E", 0), ("R", 0), ("R", 1), ("E", 1)))
    apo = cut.columns(TR_PIERRE, 315, 316, 166, 170)
    s = recoloured(cut.columns(ES_PIERRES, 323, 327), {GREEN: PURPLE})
    return [(p, "P en"), (i, "I en"), (e1, "E en"), (r1, "R en"), (r2, "R en"), (e2, "E en"),
            (apo, "' tr-TR PIERRE'DE"), (Letter(i.glyph, i.src), "I en"), (s, "S es-ES PIERRES (purple)")]


class PosterLetters:
    """Letters for one option of the poster: grey small capitals, and the last line, PIERRE'IS, in the coloured
    letters (by position, so its two Rs, Es and Is keep their own colours). The render asks for the letters in
    text order; any other call gets the grey letter."""

    def __init__(self, text: str):
        lines = text.split(" / ")
        self.queue: list[tuple[str, int]] = []
        for k, line in enumerate(lines):
            coloured = k == len(lines) - 1 and line == "PIERRE'IS"
            n = 0
            for ch in line:
                if ch == " ":
                    continue
                self.queue.append((ch, n if coloured else -1))
                n += 1

    def __call__(self, cut: Cutter, ch: str) -> Letter:
        if self.queue and self.queue[0][0] == ch:
            _, n = self.queue.pop(0)
            if n >= 0:
                return pierre_is(cut)[n][0]
        return SMALL(cut, ch)


POSTER_BOX = (291, 136, 327, 189)
POSTER_CENTRE = 309


def poster_option(text: str, bases: tuple[int, ...], note: str = "") -> Option:
    lines = tuple((b, POSTER_CENTRE) for b in bases)
    return Option(text, {"lines": lines, "letters": PosterLetters(text)}, note=note)


POSTER_SOURCES = ("grey capitals cut from en HIGH, ONLY, AT, hu-HU KIVÁLÓ, it-IT SOLO, DA; built: E, U, M, P, R, !, - "
                  "(see the recipe); PIERRE'IS from en PIERRE, tr-TR ' , es-ES S")

POSTER = Recipe(
    "LooseSprites/Billboard@275,114,53,76",
    TextArea("e2-seed-poster", BILLBOARD, POSTER_BOX, 187, "KVALITEETSED", SMALL, spacing=1, space=3,
             context=(281, 118, 333, 194)),
    [poster_option("KVALITEETSED / SEEMNED! / AINULT / PIERRE'IS", (147, 159, 171, 188),
                   "the owner's text: KVALITEETSED is 12 capitals, the paper holds 7"),
     poster_option("KVALI- / TEETSED / SEEMNED! / AINULT / PIERRE'IS", (144, 153, 162, 171, 188),
                   "the owner's text with KVALITEETSED broken over two lines"),
     poster_option("HEAD / SEEMNED! / AINULT / PIERRE'IS", (147, 159, 171, 188)),
     poster_option("SEEMNED! / AINULT / PIERRE'IS", (150, 165, 188)),
     poster_option("PARIMAD / SEEMNED! / PIERRE'IS", (150, 165, 188))],
    room=((291, 136, 327, 189),),
    note="Owner's casing is sentence case; the poster letters in capitals, so the lines are in capitals. "
         + POSTER_SOURCES,
    review=Review(deferred="needs style-matched lettering: cut and built capitals lose the poster's hand-lettered "
                           "whimsy (owner, after review)"))


RECIPES = FORM_RECIPES + [POSTER]
