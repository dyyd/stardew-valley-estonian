"""Phase E step 2 text recipes (tools/image_e2.py) for Cursors (bundle banner, fishing tutorial, HIT!, hat shop), the
mobile fishing board and the controller maps."""

from __future__ import annotations

from dataclasses import dataclass

import image_text as it

from image_clean_cursors import HAT_INKS
from image_e2 import Alphabet, Auto, Cols, Option, Recipe, Review, accent, recoloured, without
from image_text import Letter, Src, TextArea, part, union
from make_textures import Glyph

# --- ControllerMaps: five maps of labels around a controller, lettered in SmallFont -----------------------------
# One dark brown ink on the tan paper (tools/image_clean_cursors.CM_INK). Letters are cut from the English labels of
# the first map; the ones English has not (capitals K L P V E, ä ö ü) come from SmallFont itself (the font the
# labels are set in, same size), so they are the game's own glyphs. Glyph boxes 2 px apart, a word space 7 px, as
# the art sets them. Each label is placed by hand: centred on the English label, or for the labels right of the
# controller starting where the English one starts (its leader line ends there); a label too wide for its place
# wraps onto a second (third) row 14 px below or above, as the art wraps "Move Cursor / In Menu". The auto
# setter (image_candidates.font_render) can't be used: it finds a false "Menu" inside "Cancel/Menu" and clears
# round its letters with the paper colour, cutting the separator lines.

CM = "LooseSprites/ControllerMaps"
CM_INK = (52, 41, 27, 255)
CM_SPACING, CM_SPACE, CM_PITCH = 2, 7, 14
# SmallFont advance widths (1x) of the letters used, for placing labels by their left edge
SMALLFONT_W = {"/": 5, "E": 7, "K": 6, "L": 6, "M": 9, "P": 7, "T": 7, "V": 7, "a": 6, "b": 5, "d": 6, "e": 5,
               "g": 5, "h": 5, "i": 1, "k": 4, "m": 9, "n": 5, "o": 5, "r": 5, "s": 5, "t": 4, "u": 6, "v": 5,
               "ä": 6, "ö": 5, "ü": 6, "l": 2, "y": 5, "c": 5, "f": 4, "p": 5, "j": 3}


def sf_width(text: str) -> int:
    w, prev = 0, False
    for ch in text:
        if ch == " ":
            w += CM_SPACE
            prev = False
            continue
        w += SMALLFONT_W[ch] + (CM_SPACING if prev else 0)
        prev = True
    return w


def _cm_word(word: str, box, base: int) -> Src:
    return Src(CM, "en", box, word, base, plain=True, inks=(CM_INK,))


CM_LETTERS = Alphabet([
    _cm_word("Swap Tool", (31, 29, 98, 44), 40),
    _cm_word("Shift Toolbar", (399, 60, 487, 75), 71),
    _cm_word("Journal", (193, 17, 242, 32), 28),
    _cm_word("Crafting", (420, 79, 475, 94), 90),
    _cm_word("Cancel/Menu", (403, 98, 487, 113), 109),
    _cm_word("Check", (423, 180, 461, 195), 191),
    _cm_word("Emote Menu", (258, 208, 338, 223), 219),
    _cm_word("Scroll Up/Down", (250, 249, 350, 264), 260),
], derive=False, font="SmallFont")


def C(rows: list[str], bases: list[int], x: float) -> list[tuple[str, int, float]]:
    """A label centred on column ``x``, one row per base."""
    return [(r, b, x) for r, b in zip(rows, bases)]


def L(rows: list[str], bases: list[int], x: int) -> list[tuple[str, int, float]]:
    """A label starting at column ``x`` (the labels right of the controller start where their leader ends)."""
    return [(r, b, x + sf_width(r) / 2) for r, b in zip(rows, bases)]


def without_box(room, hole) -> tuple:
    """The rect ``room`` as rects around the rect ``hole`` (art the labels must not touch)."""
    x0, y0, x1, y1 = room
    hx0, hy0, hx1, hy1 = hole
    return ((x0, y0, x1, hy0), (x0, hy1, x1, y1), (x0, hy0, hx0, hy1), (hx1, hy0, x1, hy1))


CM_PAPER = (237, 187, 122, 255)
CM_BAND_LANGS = ("de-DE", "fr-FR", "ru-RU")  # variants whose labels leave the border decoration whole


@dataclass
class BorderFilled(TextArea):
    """A controller map whose English label ran into the border decoration (the speckled band inside the frame):
    the clean base left a blank gap there. ``fill`` rects are drawn back from the variants that keep the band whole
    (where they all agree), before the labels."""
    fill: tuple = ()

    def draw(self, cut, word=None, img=None, strict=True):
        out = it.render(cut, self, word, img, strict)
        donors = [cut.content.image(self.asset, lang) for lang in CM_BAND_LANGS]
        px = out.load()
        for x0, y0, x1, y1 in self.fill:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    got = {d.getpixel((x, y)) for d in donors}
                    if px[x, y] == CM_PAPER and len(got) == 1 and CM_PAPER not in got:
                        px[x, y] = got.pop()
        return out


def cm_recipe(region: str, room, labels: list, shorter: dict, hole=None, fill=(), shorter_first=False) -> Recipe:
    """``labels``: lists of (row, base, centre) per label; ``shorter``: label index -> the label in the shorter
    wording (labels that don't fit their place in full); ``shorter_first``: the owner approved that wording, it is
    the first option; ``fill``: rects of the border decoration to draw back (BorderFilled)."""
    def option(labs):
        rows = [r for lab in labs for r in lab]
        return " / ".join(r for r, _, _ in rows), tuple((b, c) for _, b, c in rows)
    full = option(labels)
    short = option([shorter.get(i, lab) for i, lab in enumerate(labels)]) if shorter else None
    text, lines = short if shorter_first else full
    kw = dict(spacing=CM_SPACING, space=CM_SPACE, lines=lines)
    area = (BorderFilled("e2-controller", CM, room, lines[0][0], text, CM_LETTERS, fill=fill, **kw) if fill
            else TextArea("e2-controller", CM, room, lines[0][0], text, CM_LETTERS, **kw))
    opts = [Option(text)]
    if shorter:
        other = full if shorter_first else short
        names = ", ".join(r for i in shorter for r, _, _ in shorter[i])
        opts.append(Option(other[0], {"lines": other[1]},
                           note="the full labels (they don't fit)" if shorter_first else
                           "shorter wording for the labels that don't fit: " + names))
    revised = ("round 3: labels kept apart (each centred on its own leader line), Keri tööriistariba moved up and "
               "right off its leader" + ("; the border decoration drawn back where the English label cut it"
                                         if fill else "")
               + ("; the owner's shorter labels Loobu/Menüü, Kasuta, Kursor first" if shorter_first else ""))
    return Recipe(region, area, opts, room=without_box(room, hole) if hole else (room,),
                  note="labels set in SmallFont, each placed by hand at its English label",
                  review=Review(revised=revised, approved=text))


SWAP, SHIFT, JOURNAL, MENU = "Vaheta tööriista", "Keri tööriistariba", "Päevik", "Menüü"
# owner approved "Meisterda" (Meisterdamine is too wide)
CRAFT, CANCEL, MOVE, USE, CHECK = "Meisterda", "Tühista/Menüü", "Liigu", "Kasuta tööriista", "Vaata"
EMOTE, CURSOR, SCROLL = "Emotsioonid", "Liiguta kursorit", "Keri menüüd"

CONTROLLER = [
    # Xbox controller
    cm_recipe("LooseSprites/ControllerMaps@17,10,477,269", (25, 14, 488, 279), [
        C([JOURNAL], [28], 217.5), C([MENU], [30], 294.5),
        C(["Vaheta", "tööriista"], [33, 47], 64.5), L(["Vaheta", "tööriista"], [31, 45], 421),
        L(["Keri", "tööriistariba"], [61, 75], 405), C(["Keri", "tööriistariba"], [67, 81], 71),
        L([CRAFT], [92], 422), C([MOVE], [105], 63), L(["Tühista/", "Menüü"], [111, 125], 405),
        C(["Liiguta", "kursorit", "menüüs"], [126, 140, 154], 63), L(["Kasuta", "tööriista"], [154, 168], 424),
        L([CHECK], [191], 425), C([EMOTE], [219], 298), C([MOVE], [238], 208), C([CURSOR], [239], 300),
        C(["Keri", "menüüd"], [260, 274], 300),
    ], {}),
    # PlayStation controller
    cm_recipe("LooseSprites/ControllerMaps@21,298,479,269", (26, 302, 490, 567), [
        C(["Vaheta", "tööriista"], [316, 330], 68.5), L(["Vaheta", "tööriista"], [317, 331], 411),
        C([JOURNAL], [325], 216.5), C([MENU], [327], 293.5),
        C(["Keri", "tööriistariba"], [348, 362], 72), L(["Keri", "tööriistariba"], [355, 369], 402),
        L([CRAFT], [392], 423), L(["Tühista/", "Menüü"], [413, 427], 407), C([MOVE], [414], 62),
        L(["Kasuta", "tööriista"], [454, 468], 427), L([CHECK], [491], 428), C([EMOTE], [507], 301),
        C([CURSOR], [526], 298), C([MOVE], [527], 197), C(["Keri", "menüüd"], [547, 561], 304),
        C(["Liiguta kursorit", "menüüs"], [548, 562], 200),
    ], {}, hole=(349, 514, 380, 530)),  # the right grip beside the middle labels
    # Switch: left Joy-Con
    cm_recipe("LooseSprites/ControllerMaps@13,583,233,249", (20, 586, 246, 832), [
        C([SWAP], [597], 137), C([JOURNAL], [611], 210), C(["Keri", "tööriistariba"], [612, 626], 61),
        C([MOVE], [665], 50.5), C(["Liiguta", "kursorit", "menüüs"], [685, 699, 714], 50),
    ], {}),
    # Switch: right Joy-Con (its menu scroll label is "Menu Scroll")
    cm_recipe("LooseSprites/ControllerMaps@248,583,250,249", (248, 586, 488, 832), [
        C([MENU], [611], 274), C([SWAP], [597], 348), L(["Keri", "tööriistariba"], [619, 633], 395),
        L([CRAFT], [658], 407), L([CHECK], [678], 393), L([CANCEL], [703], 404), L([USE], [719], 405),
        L([CURSOR], [744], 401), L([SCROLL], [765], 406), L([EMOTE], [785], 404),
    ], {5: L(["Loobu/Menüü"], [703], 404), 6: L(["Kasuta"], [719], 405),
        7: L(["Kursor"], [744], 401)}, shorter_first=True),
    # Xbox controller, second style
    cm_recipe("LooseSprites/ControllerMaps@21,874,481,269", (26, 878, 501, 1143), [
        C(["Vaheta", "tööriista"], [892, 906], 68.5), L(["Vaheta", "tööriista"], [893, 907], 411),
        C([JOURNAL], [901], 216.5), C([MENU], [903], 293.5),
        C(["Keri", "tööriistariba"], [924, 938], 72), L(["Keri", "tööriistariba"], [931, 945], 402),
        L([CRAFT], [968], 423), L([CHECK], [988], 411), C([MOVE], [990], 62),
        L(["Kasuta", "tööriista"], [1030, 1044], 427), L(["Tühista/", "Menüü"], [1066, 1080], 420),
        C([EMOTE], [1083], 299), C([CURSOR], [1102], 298), C([MOVE], [1103], 197),
        C(["Keri", "menüüd"], [1123, 1137], 304), C(["Liiguta kursorit", "menüüs"], [1124, 1138], 200),
    ], {}, hole=(349, 1090, 380, 1106), fill=((488, 1052, 502, 1076),)),  # "Cancel/Menu" ran into the border
]


# --- the fishing tutorial board (Cursors) and its mobile copy (MobileAtlas) ----------------------------------------
# Three instructions in a tiny pixel hand (capitals 7 rows, x-height 4, letters 3 px wide, 1 px apart), pale grey
# letters with dark corner pixels on the navy board; the third instruction is green; a dark rule under each
# instruction. Only hu-HU letters it at the same size (de, fr, tr, ru and the others use a smaller or a plain hand),
# so letters come from en and hu-HU. The rules went with the letters in the clean base (every variant draws them
# under its own lines); they are drawn back from the English art (TextArea.moves) where English has them, and the
# last instruction sits a row higher than English so the descender of "taga" clears its rule.
# The mobile board is the same art 465 px left and 1330 px up, with "Press to" on its first row.

FISH_W, FISH_G = (208, 210, 216, 255), (130, 229, 0, 255)  # white and green letter ink
FISH_INKS = (FISH_W, FISH_G, (57, 64, 78, 255), (97, 103, 116, 255))
FISH_RULES = ((651, 1352, 684, 1353), (650, 1372, 685, 1373), (650, 1393, 686, 1394))


class Staged(Alphabet):
    """The letters of ``inner`` for one text, the first ``white`` letters (in reading order, spaces and line breaks
    left out) in the white ink, the rest green: TextArea draws all lines with one letters function, so it follows
    the text letter by letter."""

    def __init__(self, inner: Alphabet, text: str, white: int):
        super().__init__([], derive=False)
        self.inner = inner
        self.order = [ch for line in text.split(" / ") for ch in line if ch != " "]
        self.white = white
        self.i = 0

    def __call__(self, cut, ch: str) -> Letter:
        k = self.i
        if self.order[k] != ch:  # not a letter of the text (a red box measuring a capital): no step
            return self.inner(cut, ch)
        self.i = (self.i + 1) % len(self.order)
        letter = self.inner(cut, ch)
        return recoloured(letter, {FISH_G: FISH_W} if k < self.white else {FISH_W: FISH_G})

    def source(self, cut, ch: str) -> str:
        return self.inner.source(cut, ch)


def fish_alphabet(asset: str, dx: int, dy: int, first_en: str) -> Alphabet:
    def src(lang, word, x0, y0, x1, y1, base):
        return Src(asset, lang, (x0 + dx, y0 + dy, x1 + dx, y1 + dy), word, base + dy, plain=True, inks=FISH_INKS)
    words = [
        src("en", first_en, 649, 1335, 688, 1344, 1342),
        src("en", "raise bar", 649, 1344, 688, 1352, 1350),
        src("en", "Release to", 649, 1355, 688, 1364, 1362),
        src("en", "lower bar", 649, 1364, 688, 1372, 1370),
        src("en", "Keep bar", 649, 1375, 688, 1385, 1382),
        src("en", "behind fish", 649, 1385, 688, 1393, 1391),
        src("hu-HU", "Elenged:", 649, 1355, 688, 1365, 1361),
        src("hu-HU", "lecsökkent", 649, 1365, 688, 1372, 1371),
        src("hu-HU", "Tartsd a", 649, 1376, 688, 1384, 1382),
    ]
    g_src = src("hu-HU", "?", 651, 1344, 688, 1353, 1349)  # megnövel: its g runs through a gap in the rule
    alpha = Alphabet(words, build={
        # H: E's stem twice with E's middle bar between them (a 3 px capital, as K and E are)
        "H": ("H from hu E: its stem on both sides and its middle bar",
              lambda g: union((part(g("E"), cols=(0, 1)), 0, 0), (part(g("E"), cols=(0, 1)), 2, 0),
                              (part(g("E"), cols=(1, 2), rows=(-3, -2)), 0, 0))),
        "V": ("V from hu K's stem on both sides down to the point of v",
              lambda g: union((part(g("K"), cols=(0, 1), rows=(-6, 0)), 0, 0),
                              (part(g("K"), cols=(0, 1), rows=(-6, 0)), 2, 0),
                              (part(g("v"), cols=(1, 2), rows=(0, 1)), 0, 0))),
        # no variant of this size has a u: en's n turned upside down (x-height rows -3..0), as this hand draws them
        "u": ("u: en n turned upside down", lambda g: Letter(Glyph({(x, -3 - y): c for (x, y), c in
                                                                     g("n").glyph.px.items()}), g("n").src)),
        "ü": ("ü: that u with the dots of hu ö", lambda g: accent(g("u"), g("ö"))),
        # õ: no variant of this size has one; the tilde is a 1 px zigzag in the letter ink, one row clear of the o
        "õ": ("õ: o with a 1 px zigzag tilde in its ink",
              lambda g: union((g("o"), 0, 0), (Letter(Glyph({(0, -5): FISH_W, (1, -6): FISH_W, (2, -5): FISH_W,
                                                             (3, -6): FISH_W}), None), 0, 0))),
        # j: a short hook (the i's stem one row below the baseline, then one pixel left): g's deep descender reached
        # into the next instruction and sat over its letters like two dots (Vajuta over "riba")
        "j": ("j: i's dot and stem, one row longer, with a one-pixel foot to the left",
              lambda g: union((g("i"), 1, 0), (part(g("i"), rows=(0, 1)), 1, 1), (part(g("i"), rows=(0, 1)), 0, 2))),
    })
    alpha.g_src = g_src
    return alpha


class FishAlphabet(Alphabet):
    """fish_alphabet plus g and v cut by columns from hu's megnövel (its g runs through a gap in the rule)."""

    def __init__(self, asset: str, dx: int, dy: int, first_en: str):
        base = fish_alphabet(asset, dx, dy, first_en)
        super().__init__(base.words, base.build, derive=True)
        self.dx, self.dy, self.g_src = dx, dy, base.g_src

    def _make(self, cut, ch, stack):
        if ch in "gv":  # megnövel's g (through a gap in the rule) and v
            x = {"g": 662, "v": 674}[ch] + self.dx
            return cut.columns(self.g_src, x, x + 3), "hu-HU megnövel"
        return super()._make(cut, ch, stack)


def fish_recipe(region: str, asset: str, dx: int, dy: int, first_en: str, texts: list[str],
                review: Review | None = None, superseded: dict | None = None) -> Recipe:
    alpha = FishAlphabet(asset, dx, dy, first_en)
    bases = (1342, 1350, 1362, 1370, 1381, 1389)
    lines = tuple((b + dy, 668 + dx) for b in bases)
    rules = tuple(((x0 + dx, y0 + dy, x1 + dx, y1 + dy), 0, 0) for x0, y0, x1, y1 in FISH_RULES)
    box = (648 + dx, 1334 + dy, 688 + dx, 1395 + dy)
    area = TextArea("e2-fishing", asset, box, lines[0][0], texts[0], alpha, spacing=1, space=3, lines=lines,
                    moves=rules, context=(box[0] - 4, box[1] - 4, box[2] + 4, box[3] + 4))

    def opt(t):
        white = sum(1 for line in t.split(" / ")[:4] for ch in line if ch != " ")
        return Option(t, {"letters": Staged(alpha, t, white)}, superseded=(superseded or {}).get(t, ""))
    return Recipe(region, area, [opt(t) for t in texts],
                  note="two rows per instruction as in English; the rules under them drawn back from the English art",
                  review=review)


# One text for every copy of the board (owner, 2026-12-08: the action is holding the button, so "Vajuta", and all
# similar images use the same translation). The game has two copies: the PC board in Cursors and the mobile one
# in MobileAtlas; no controller variant of it exists (gamepads use the same Cursors board).
FISH_TEXT = "Vajuta: / riba üles / Lase lahti: / riba alla / Hoia riba / kala taga"
FISH_OLD = "Klõpsa: / riba üles / Lase lahti: / riba alla / Hoia riba / kala taga"
FISHING = [
    fish_recipe("LooseSprites/Cursors@645,1331,46,67", "LooseSprites/Cursors", 0, 0, "Click to",
                [FISH_OLD, FISH_TEXT],
                Review(revised="owner: Vajuta, not Klõpsa (the button is held); the same text as the mobile board",
                       approved=FISH_TEXT),
                superseded={FISH_OLD: "owner (2026-12-08): Vajuta, the button is held"}),
    fish_recipe("LooseSprites/MobileAtlas_manually_made@181,2,45,65", "LooseSprites/MobileAtlas_manually_made",
                -465, -1330, "Press to", [FISH_TEXT],
                Review(revised="owner: vajuta (Puuduta dropped); the same text as the PC board", approved=FISH_TEXT)),
]


# --- fishing HIT! -----------------------------------------------------------------------------------------------
# Big outlined capitals (dark brown outline, orange fill, pale yellow highlight) on the transparent sheet. The
# variants use four faces: en, ja, it and hu a tall italic, tr an upright one as tall as en's (30 rows), fr a smaller
# upright one, de a serif, pt/ru/es a compact italic. No face has N, K, B, V, S, H or (tr's) "!", and the italic
# faces' letters share columns, so the words are set in tr's upright face (OLTADA): O, L, T, A, D are cut from it;
# every other letter is drawn (owner, 2026-12-07: missing letters may be generated) in that face's stroke: a 2 px
# core (orange, the pale highlight on its right column and on the top row of bars) inside a 1 px brown outline, on
# the face's 30 rows. Õ and Ä are O and A five straight rows shorter, with the tilde or dots in the same stroke.
HIT = "LooseSprites/Cursors"
HIT_SRC = Src(HIT, "tr-TR", (610, 1912, 690, 1944), "OLTADA", 1943, plain=True)
HIT_A, HIT_B, HIT_C, HIT_D = (136, 65, 0, 255), (220, 123, 5, 255), (255, 198, 0, 255), (255, 255, 140, 255)
TOP, BOT = -29, -2  # core rows (the outline adds -30 and -1)


def _stem(x, y0=TOP, y1=BOT):
    return {(x + i, y) for i in (0, 1) for y in range(y0, y1 + 1)}


def _bar(x0, x1, y):
    return {(x, y + j) for j in (0, 1) for x in range(x0, x1 + 1)}


def _diag(x0, y0, x1, y1):
    """A 2 px wide stroke from (x0, y0) to (x1, y1), one row at a time, no gaps between rows."""
    out, prev = set(), None
    for y in range(min(y0, y1), max(y0, y1) + 1):
        t = (y - y0) / (y1 - y0)
        x = round(x0 + (x1 - x0) * t)
        out |= {(x, y), (x + 1, y)}
        if prev is not None and abs(x - prev) > 1:  # keep the stroke joined
            step = 1 if x > prev else -1
            out |= {(xx, y) for xx in range(prev, x, step)}
        prev = x
    return out


def _painted(core: set) -> Letter:
    """The face's stroke round a core: brown outline (8 neighbours), pale highlight on the core's right edge and on
    the top row of its bars, orange elsewhere."""
    px = {}
    for x, y in core:
        right_edge = (x + 1, y) not in core and (x - 1, y) in core
        bar_top = (x, y - 1) not in core and (x, y + 1) in core and (x - 1, y) in core and (x + 1, y) in core
        px[(x, y)] = HIT_D if right_edge or bar_top else HIT_C
    for x, y in core:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                q = (x + dx, y + dy)
                if q not in core:
                    px[q] = HIT_A
    return Letter(Glyph(px), None)


def _shorter(letter: Letter, rows=(-20, -16), by=5) -> Letter:
    """The letter without the straight rows ``rows`` (its top moved down to close the gap): room for an accent."""
    px = {}
    for (x, y), c in letter.glyph.px.items():
        if rows[0] <= y < rows[0] + by:
            continue
        px[(x, y + by if y < rows[0] else y)] = c
    return Letter(Glyph(px), letter.src)


def _with(letter: Letter, mark: set) -> Letter:
    return union((letter, 0, 0), (_painted(mark), 0, 0))


HIT_DRAWN = {  # cores, x from 1 (the outline is column 0)
    "I": _stem(1),
    "H": _stem(1) | _stem(9) | _bar(1, 10, -15),
    "N": _stem(1) | _stem(9) | _diag(2, TOP, 8, BOT),
    "K": _stem(1) | _diag(3, -15, 9, TOP) | _diag(3, -15, 9, BOT),
    "V": _diag(1, TOP, 5, BOT) | _diag(9, TOP, 5, BOT),
    "B": (_stem(1) | _bar(1, 7, TOP) | _bar(1, 7, -16) | _bar(1, 7, BOT - 1) | _stem(8, -27, -18)
          | _stem(9, -14, -4)),
    "S": (_bar(3, 9, TOP) | _stem(9, -27, -25) | _stem(1, -27, -18) | {(2, -28), (2, -17)} | _bar(3, 8, -16)
          | _stem(9, -14, -5) | {(8, -14), (8, -4)} | _bar(2, 8, BOT - 1) | _stem(1, -6, -4)),
    "R": (_stem(1) | _bar(1, 7, TOP) | _bar(1, 7, -16) | _stem(8, -27, -18) | _diag(4, -14, 9, BOT)),
    "!": _stem(1, TOP, -9) | _bar(1, 2, -4) | {(1, -2), (2, -2)},
}


def _hit_cut(g, ch, drop):
    return without(g(ch), drop)


HIT_LETTERS = Alphabet(
    [Cols("O", HIT_SRC, 612, 626), Cols("l", HIT_SRC, 627, 637), Cols("t", HIT_SRC, 634, 646),
     Cols("D", HIT_SRC, 659, 673), Cols("A", HIT_SRC, 674, 686)],
    build={
        # L's foot reaches under T's bar: cut each by its own rows
        "L": ("tr L (without T's bar end)", lambda g: Letter(Glyph({p: c for p, c in g("l").glyph.px.items()
                                                                   if p[0] < 7 or p[1] > -27}), g("l").src)),
        "T": ("tr T (without L's foot)", lambda g: Letter(Glyph({(x, y): c for (x, y), c in g("t").glyph.px.items()
                                                                  if not (x < 3 and y > -27) and not (x > 8 and y > -27)}), g("t").src)),
        **{ch: (f"drawn in tr's stroke ({ch})", (lambda core: lambda g: _painted(core))(core))
           for ch, core in HIT_DRAWN.items()},
        "U": ("tr O's lower half, its sides carried up", lambda g: union(
            (_painted(_stem(1, TOP, TOP) | _stem(11, TOP, TOP)), 0, 0),  # the stems' top ends, under the stems
            (part(g("O"), rows=(-23, 0)), 0, 0),
            *[(part(g("O"), rows=(-22, -21)), 0, dy) for dy in range(-7, 0)])),
        "Õ": ("tr O five rows shorter, a tilde drawn in its stroke", lambda g: _with(
            _shorter(g("O")), {(3, -28), (4, -29), (5, -29), (6, -28), (7, -28), (8, -29), (9, -29), (10, -28),
                               (3, -27), (6, -27), (7, -27), (10, -27)})),
        "Ä": ("tr A five rows shorter, two dots drawn in its stroke", lambda g: _with(
            _shorter(g("A"), rows=(-12, -8)), {(2, -29), (3, -29), (2, -28), (3, -28),
                                               (8, -29), (9, -29), (8, -28), (9, -28)})),
    }, derive=False)

# --- HIT round 4 (owner, Images tab 2026-12-08, on NÄKKAB!): every letter as tall as Ä's body (25 rows: the cut
# letters lose 5 of their straight rows, the drawn ones are drawn on 25 rows), Ä's dots one column right so they
# sit centred over it, and the line slanted like the English italic. VÕTAB! the same, with Õ's tilde redrawn: its
# left end now curves down (low, up over a hump, down, then up at the right end) where the old one rose from the
# left like an upturned wave.
HIT_TOP = -24  # core rows of the shorter letters: HIT_TOP..BOT (the outline adds one row above and below)


def _row_map(y: int) -> int:
    """A core row of the 30-row face on the 25-row one (the bottom row stays)."""
    return BOT - round((BOT - y) * (BOT - HIT_TOP) / (BOT - TOP))


def _squashed(letter: Letter, by: int = 5) -> Letter:
    """The letter ``by`` rows shorter: one row at a time is taken out of the longest run of identical rows (straight
    stems), the rows above it moved down."""
    px = dict(letter.glyph.px)
    for _ in range(by):
        ys = sorted({y for _, y in px})
        rows = {y: tuple(sorted((x, c) for (x, yy), c in px.items() if yy == y)) for y in ys}
        best, run, start = (0, None), 1, ys[0]
        for a, b in zip(ys, ys[1:]):
            if b == a + 1 and rows[a] == rows[b]:
                run += 1
            else:
                run, start = 1, b
            if run > best[0]:
                best = (run, b)  # (length, its lowest row)
        if best[1] is None:
            raise ValueError("no straight rows to take out")
        cut = best[1]
        px = {(x, y + 1 if y < cut else y): c for (x, y), c in px.items() if y != cut}
    return Letter(Glyph(px), letter.src)


def _drawn_short(ch: str) -> set:
    f = _row_map
    t = HIT_TOP
    mid = f(-15)
    return {
        "I": _stem(1, t),
        "H": _stem(1, t) | _stem(9, t) | _bar(1, 10, mid),
        "N": _stem(1, t) | _stem(9, t) | _diag(2, t, 8, BOT),
        "K": _stem(1, t) | _diag(3, mid, 9, t) | _diag(3, mid, 9, BOT),
        "V": _diag(1, t, 5, BOT) | _diag(9, t, 5, BOT),
        "B": (_stem(1, t) | _bar(1, 7, t) | _bar(1, 7, f(-16)) | _bar(1, 7, BOT - 1) | _stem(8, f(-27), f(-18))
              | _stem(9, f(-14), f(-4))),
        "S": (_bar(3, 9, t) | _stem(9, f(-27), f(-25)) | _stem(1, f(-27), f(-18)) | {(2, f(-28)), (2, f(-17))}
              | _bar(3, 8, f(-16)) | _stem(9, f(-14), f(-5)) | {(8, f(-14)), (8, f(-4))} | _bar(2, 8, BOT - 1)
              | _stem(1, f(-6), f(-4))),
        "R": (_stem(1, t) | _bar(1, 7, t) | _bar(1, 7, f(-16)) | _stem(8, f(-27), f(-18)) | _diag(4, f(-14), 9, BOT)),
        "!": _stem(1, t, f(-9)) | _bar(1, 2, -4) | {(1, -2), (2, -2)},
    }[ch]


def _hit_short(g, ch: str) -> Letter:
    if ch in "IHNKVBSR!":
        return _painted(_drawn_short(ch))
    if ch == "Ä":  # HIT_LETTERS' Ä (already 5 rows shorter) with its dots one column right
        a = g("Ä")
        acc, body, _ = a.glyph.split_accent()
        return Letter(Glyph({**body.px, **{(x + 1, y): c for (x, y), c in acc.px.items()}}), a.src)
    if ch == "Õ":  # O 5 rows shorter, the tilde: left end low, a hump, a dip, the right end high
        # (one row higher than the old tilde: an empty row between it and the O, as over Ä)
        return _with(_shorter(g("O")), {(x, y - 1) for x, y in (
            (2, -27), (3, -28), (3, -27), (4, -29), (4, -28), (5, -29), (6, -29), (6, -28), (7, -28), (7, -27),
            (8, -27), (8, -28), (9, -28), (10, -29), (10, -28), (11, -29))})
    return _squashed(g(ch))


class HitShort(Alphabet):
    """HIT_LETTERS on 25 rows (see above)."""

    def __init__(self):
        super().__init__([], derive=False)

    def get(self, cut, ch, _stack=()):
        try:
            return _hit_short(lambda c: HIT_LETTERS(cut, c), ch), "25 rows: " + HIT_LETTERS.source(cut, ch)
        except Exception as e:  # noqa: BLE001
            raise it.TextureError(str(e)) from e


@dataclass
class Slanted(TextArea):
    """The text set upright, then slanted: a row ``k`` rows above the baseline moves one column right (the English
    HIT! leans one column every 3 rows); the line stays centred."""
    slant: int = 0  # 0: upright (the options before round 4)
    outline: tuple | None = None  # the letters' outline colour: redrawn round the slanted cores

    def draw(self, cut, word=None, img=None, strict=True):
        if not self.slant:
            return it.render(cut, self, word, img, strict)
        base = img.copy() if img is not None else None
        up = it.render(cut, self, word, img, strict=False)
        ref = base if base is not None else it.render(cut, self, "", None, strict=False)
        a, b = up.load(), ref.load()
        x0, y0, x1, y1 = self.box
        pad = 20
        text = {(x, y): a[x, y] for y in range(max(0, y0 - pad), min(up.height, y1 + pad))
                for x in range(max(0, x0 - pad), min(up.width, x1 + pad)) if a[x, y] != b[x, y]}
        if not text:
            return up
        top = min(y for _, y in text)
        shift = (self.base - top) // self.slant // 2
        if self.outline:  # slant the letters' cores, then draw the outline round them again (no broken steps)
            core = {(x + (self.base - y) // self.slant - shift, y): c for (x, y), c in text.items()
                    if c != self.outline}
            moved = dict(core)
            for x, y in core:
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        moved.setdefault((x + dx, y + dy), self.outline)
        else:
            moved = {(x + (self.base - y) // self.slant - shift, y): c for (x, y), c in text.items()}
        out = ref.copy()
        px = out.load()
        for (x, y), c in moved.items():
            if 0 <= x < out.width and 0 <= y < out.height:
                px[x, y] = c
        if strict and any(not (x0 <= x < x1 and y0 <= y < y1) for x, y in moved):
            raise it.TextureError(f"{self.id}: {word!r} does not fit slanted")
        return out


HIT_SHORT = HitShort()

HIT_WORDS = {  # word -> its drawn letters (the rest are cut from tr-TR); the owner picks between the two
    "NÄKKAB!": "N, K, B, ! and Ä's dots drawn", "VÕTAB!": "V, B, ! and Õ's tilde drawn",
}
HIT_REDO = "owner (2026-12-08): letters as tall as Ä, Ä's dots centred, slanted like HIT! (round 4 below)"


def _hit4(word: str, spacing: int, slant: int, note: str) -> Option:
    return Option(word, {"letters": HIT_SHORT, "spacing": spacing, "slant": slant, "outline": HIT_A},
                  note=f"round 4: {HIT_WORDS[word]}; 25-row letters, " + note)


HIT_ROUND4 = [
    _hit4("NÄKKAB!", -1, 4, "outlines shared (each letter's outline column overlaps the next one's), slanted one "
                            "column per 4 rows (the English leans one per 3: that is 2 px too wide)"),
    _hit4("NÄKKAB!", -1, 3, "outlines shared, slanted as steeply as the English (one column per 3 rows)"),
    _hit4("VÕTAB!", 0, 3, "outlines touching, slanted as steeply as the English; õ's tilde redrawn (left end "
                          "curving down)"),
    _hit4("VÕTAB!", 1, 3, "1 px gaps as in tr-TR, slanted as the English; õ's tilde redrawn"),
]
HIT_RECIPE = Recipe("LooseSprites/Cursors@610,1912,76,32",
                    Slanted("e2-hit", HIT, (610, 1912, 686, 1944), 1943, "NÄKKAB!", HIT_LETTERS, spacing=1,
                             centre=648, context=(600, 1906, 696, 1948)),
                    [Option("NÄKKAB!", {"spacing": 0}, note=HIT_WORDS["NÄKKAB!"] + "; letters' outlines touching "
                                                                "(82 px at tr's 1 px gap, room 76)",
                            superseded=HIT_REDO),
                     Option("VÕTAB!", note=HIT_WORDS["VÕTAB!"], superseded=HIT_REDO),
                     *HIT_ROUND4],
                    note="tr-TR's upright face (as tall as en's italic); O L T A D cut, the rest drawn in its stroke "
                         "(the drawn letters approved as a style)",
                    review=Review(revised="round 4 (owner picked NÄKKAB!): letters as tall as Ä's body, Ä's dots "
                                          "centred, slanted like the English; VÕTAB! the same with a new õ tilde",
                                  ask="which slant and spacing (NÄKKAB! picked; VÕTAB! for comparison)?",
                                  recommend="NÄKKAB!, slanted one column per 3 rows as the English"))

# --- hat shop banner HATS -------------------------------------------------------------------------------------
# Tiny 3 px wide capitals (red, pale red stroke ends) on a curved paper banner: each letter stands straight, the
# letters ride the banner's sag (lower in the middle). Each letter is its own "line" so it gets its own bottom row
# from the curve. Letters from hu-HU KALAP (the main banner): K, A, P; built from them: R (P's bowl + K's leg),
# B (P's bowl + its bowl rows again), D (P's stem and bowl side, closed by its bowl's foot), U (A's sides closed by
# A's top turned under), Ü (U with two dots drawn in the letter red, as de-DE's Ü sits under its dots).
# KÜBARAD (27 px) fits only tr-TR's long banner; on the others KÜBAR (19 px, singular) is offered.
HAT = "LooseSprites/Cursors"
HAT_RED = (201, 82, 82, 255)


def _hat(ch, box, word="KALAP"):
    return Cols(ch, Src(HAT, "hu-HU", box, word, box[3], plain=True, inks=HAT_INKS), box[0], box[2])


def _rows(letter, *rows):
    """Rows of the letter (glyph rows, top first) stacked from the letter's top row down."""
    top = min(y for _, y in letter.glyph.px)
    out = {}
    for i, r in enumerate(rows):
        for (x, y), c in letter.glyph.px.items():
            if y == top + r:
                out[(x, top + i)] = c
    return Letter(Glyph(out), letter.src)


def _hat_u(get):
    a = get("A")  # rows +#+ / #.# / ### / #.# / #.# / +.+
    return _rows(a, 1, 1, 1, 1, 1, 0)


HAT_LETTERS = Alphabet(
    [_hat("K", (606, 1970, 609, 1976)), _hat("A", (610, 1972, 613, 1978)), _hat("P", (622, 1970, 625, 1976))],
    build={
        "R": ("hu P's stem and bowl over K's leg", lambda get: union((_rows(get("P"), 0, 1, 2, 3), 0, 0),
                                                                    (part(get("K"), rows=(-2, 0)), 0, 0))),
        "B": ("hu P's bowl, then its bowl's lower half again", lambda get: _rows(get("P"), 0, 1, 2, 3, 1, 3)),
        "D": ("hu P's stem and bowl side, closed by the bowl's foot", lambda get: _rows(get("P"), 0, 1, 2, 2, 2, 3)),
        "U": ("hu A's sides, closed by A's top turned under", _hat_u),
        "Ü": ("U with two dots drawn in the letter red, a row above", lambda get: union(
            (get("U"), 0, 0), (Letter(Glyph({(0, -8): HAT_RED, (2, -8): HAT_RED}), None), 0, 0))),
    }, derive=False)

# The banner's sag: bottom row of a letter centred at x (from the variants' letters), per base
HAT_BANNERS = {
    "": (615, 1977, 5.5, (605, 1966, 627, 1982)),
    "it-IT banner, from x 602": (614, 1977, 5.5, (602, 1963, 627, 1982)),
    "ru-RU banner, from x 602": (614, 1977, 5.5, (602, 1964, 627, 1982)),
    "fr-FR banner, from x 600": (612, 1977, 5.5, (600, 1964, 627, 1982)),
    "tr-TR banner, from x 600": (615, 1977, 6.5, (600, 1962, 630, 1982)),
}


def hat_lines(text, base):
    """One line per letter: centre x and bottom row (+1, the glyph baseline) on the banner's curve."""
    mid, bottom, k, _ = HAT_BANNERS[base]
    n = len(text)
    lines = []
    for i in range(n):
        cx = mid + (i - (n - 1) / 2) * 4
        lines.append((bottom + 1 - round(((cx - mid) / k) ** 2), cx))
    return " / ".join(text), tuple(lines)


def hat_option(text, base, note=""):
    word, lines = hat_lines(text, base)
    room = HAT_BANNERS[base][3]
    return Option(word, {"lines": lines}, base=base, room=(room,), note=note)


HATS_RECIPE = Recipe(
    "LooseSprites/Cursors@600,1960,46,22",
    TextArea("e2-hats", HAT, (600, 1960, 646, 1982), 1978, "KÜBARAD", HAT_LETTERS, spacing=1,
             context=(596, 1956, 650, 1986)),
    [hat_option("KÜBARAD", "tr-TR banner, from x 600", "on tr-TR's long banner (owner's choice)"),
     hat_option("KÜBARAD", "", "the main banner: too short")],
    room=(HAT_BANNERS[""][3],),
    note="letters ride the banner's curve one by one; KÜBARAD needs the tr-TR banner",
    review=Review(revised="owner: KÜBARAD on the wider tr-TR banner (first option); the other banners dropped",
                  approved="KÜBARAD"))


RECIPES = [
    HIT_RECIPE,
    HATS_RECIPE,
    *FISHING,
    *CONTROLLER,
    Auto("LooseSprites/Cursors@128,1367,127,14", ["Pakk valmis!"],
         note="lettered in SmallFont (with its shade): set in that font"),
]
