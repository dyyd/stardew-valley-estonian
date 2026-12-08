"""Phase E step 2 text recipes (tools/image_e2.py) for the Joja signs and shop signs of the seasonal town sheets
(tools/image_clean_townjoja.py): the JojaMart slogan, the 'terminated' notice of the closed mart, the Joja Cola
billboard, the 'Join us' and CLOSED sandwich boards, and the summer ICE sign.

The four seasons draw the same art at the same places in other colours (spring and summer alike, fall and winter
tinted), and every season has the official variants. Letters are cut once, from the fall sheets (``FALL``), and
each season's alphabet swaps the fall colours for its own (``SEASON_SWAP``, read off the sheets pixel by pixel).

Brands stay as drawn: JOJAMART on the name plate and "Joja Cola" on the billboard are painted back from the
English art (``TextArea.moves``; the clean bases removed them with the rest of the plate's letters)."""

from __future__ import annotations

from image_e2 import Alphabet, Cols, Option, Recipe, Review, base_image
from image_text import Letter, Src, TextArea, mirror, union
from make_textures import Glyph

SEASONS = ("spring", "summer", "fall", "winter")
FALL = "Maps/fall_town"

# fall colour -> the colour at the same pixel of that season's sheet (letters, shades and outlines of these signs)
_SPRING = {
    (107, 138, 204, 255): (115, 153, 206, 255),   # JojaMart slogan
    (95, 53, 148, 255): (104, 69, 151, 255), (193, 156, 238, 255): (200, 170, 239, 255),   # Join us
    (13, 207, 238, 255): (21, 222, 255, 255), (151, 117, 228, 255): (159, 132, 230, 255),  # Joja Cola
    (250, 235, 214, 255): (255, 247, 213, 255), (7, 128, 238, 255): (15, 143, 255, 255),
    (1, 77, 193, 255): (10, 93, 196, 255), (185, 242, 240, 255): (191, 255, 255, 255),
    (248, 152, 228, 255): (255, 166, 229, 255), (250, 213, 241, 255): (255, 225, 255, 255),
    (250, 243, 241, 255): (255, 255, 255, 255), (0, 48, 125, 255): (9, 65, 129, 255),
    (134, 65, 195, 255): (142, 80, 197, 255),
}
_WINTER = {
    (107, 138, 204, 255): (97, 135, 188, 255),
    (95, 53, 148, 255): (87, 52, 134, 255), (193, 156, 238, 255): (181, 151, 220, 255),
    (13, 207, 238, 255): (2, 203, 255, 255), (151, 117, 228, 255): (140, 113, 211, 255),
    (250, 235, 214, 255): (255, 228, 194, 255), (7, 128, 238, 255): (0, 125, 252, 255),
    (1, 77, 193, 255): (0, 76, 179, 255), (185, 242, 240, 255): (171, 255, 255, 255),
    (248, 152, 228, 255): (255, 147, 210, 255), (250, 213, 241, 255): (255, 205, 236, 255),
    (250, 243, 241, 255): (244, 255, 255, 255), (0, 48, 125, 255): (0, 48, 112, 255),
    (134, 65, 195, 255): (124, 62, 179, 255),
}
SEASON_SWAP = {"spring": _SPRING, "summer": _SPRING, "fall": {}, "winter": _WINTER}


def region(season: str, rect: str) -> str:
    return f"Maps/{season}_town@{rect}"


def src(lang: str, box, base: int, inks, word: str = "?") -> Src:
    """Letters of one colour set on the fall sheet of ``lang``: every pixel of ``inks`` in ``box``."""
    return Src(FALL, lang, box, word, base, plain=True, inks=tuple(inks))


# --- glyph transforms for build rules -------------------------------------------------------------------------


def flip_v(letter: Letter, k: int) -> Letter:
    """Upside down: row y goes to ``k - y`` (a b's bowl stays on the x-height rows as a p's)."""
    return Letter(Glyph({(x, k - y): c for (x, y), c in letter.glyph.px.items()}), letter.src)


def rot180(letter: Letter, k: int) -> Letter:
    """Turned half round: (x, y) -> (w-1-x, k-y) (an n becomes a u, a d a p)."""
    w = letter.glyph.w
    return Letter(Glyph({(w - 1 - x, k - y): c for (x, y), c in letter.glyph.px.items()}), letter.src)


def shifted(letter: Letter, dy: int) -> Letter:
    return Letter(Glyph({(x, y + dy): c for (x, y), c in letter.glyph.px.items()}), letter.src)


def _rows(letter: Letter) -> dict[int, tuple[int, int]]:
    rows: dict = {}
    for x, y in letter.glyph.px:
        lo, hi = rows.get(y, (x, x))
        rows[y] = (min(lo, x), max(hi, x))
    return rows


def attach(letter: Letter, mark: Letter, side: str, gap: int = 1) -> Letter:
    """``mark`` set before (side "left") or after ("right") ``letter``, as close as ``gap`` free pixels in every row
    both have (the ornaments of a slanted line follow its letters' slant)."""
    lr, mr = _rows(letter), _rows(mark)
    shared = set(lr) & set(mr)
    if side == "left":
        d = min((lr[y][0] - mr[y][1] - gap - 1 for y in shared), default=-mark.glyph.w - gap)
        return union((letter, 0, 0), (mark, d, 0))
    d = max((lr[y][1] - mr[y][0] + gap + 1 for y in shared), default=letter.glyph.w + gap)
    return union((letter, 0, 0), (mark, d, 0))


def kern_rows(a: Letter, b: Letter, gap: int = 1, spacing: int = 1) -> int:
    """The kern that sets ``b`` after ``a`` with ``gap`` free pixels in the tightest row both have (instead of
    their boxes ``spacing`` apart): negative for slanted letters."""
    ar, br = _rows(a), _rows(b)
    shared = set(ar) & set(br)
    if not shared:
        return 0
    return max(ar[y][1] - a.glyph.w - br[y][0] for y in shared) + gap + 1 - spacing


def keep(letter: Letter, drop) -> Letter:
    """The letter without the pixels (x, y) for which ``drop(x, y)`` holds (a neighbour's pixels in its columns)."""
    return Letter(Glyph({(x, y): c for (x, y), c in letter.glyph.px.items() if not drop(x, y)}), letter.src)


def closed_round(c: Letter) -> Letter:
    """An o from a c: the c and its mirror image one column to the right (the c's open side closed)."""
    return union((c, 0, 0), (mirror(c), 1, 0))


class Lines(Alphabet):
    """Letters of one text whose lines are lettered in different styles (``styles[i]`` for line i, lines split at
    " / "). image_text.render asks for the letters line by line in reading order, so the letters function follows
    the text with a cursor. ``deco``: line -> (before, after): functions (cut, style, letter) -> letter that add a
    line's ornaments to its first and last letter (the billboard's = flanks, speed marks and >). ``clip``: line ->
    (asset, rect, centre, base, spacing, space, kern): letters of that line that fall inside ``rect`` (behind a notice
    pinned over them) take the clean base's pixels there, so they don't show and the layout stays the same; ``rect``
    may instead be a function (base colour, letter colour) -> colour (letters lettered darker over the board's shaded
    rows)."""

    def __init__(self, text: str, styles: list[Alphabet], deco: dict | None = None, clip: dict | None = None):
        super().__init__([])
        self.text, self.styles = text, styles
        self.deco, self.clip = deco or {}, clip or {}
        self.lines = [w.strip() for w in text.split(" / ")]
        self.seq = []
        for i, line in enumerate(self.lines):
            chars = [c for c in line if c != " "]
            for j, c in enumerate(chars):
                self.seq.append((i, j, c, j == len(chars) - 1))
        self.i = 0
        self._layout: dict = {}

    def _plain(self, cut, line: int, j: int, ch: str, last: bool) -> Letter:
        st = self.styles[line]
        letter = st(cut, ch)
        if line in self.deco:
            pre, suf = self.deco[line]
            if j == 0 and pre:
                letter = pre(cut, st, letter)
            if last and suf:
                letter = suf(cut, st, letter)
        return letter

    def __call__(self, cut, ch: str) -> Letter:
        line, j, want, last = self.seq[self.i % len(self.seq)]
        if want != ch:  # not part of the render (a probe for a placeholder): first style, cursor unchanged
            return self.styles[0](cut, ch)
        self.i += 1
        letter = self._plain(cut, line, j, ch, last)
        if line in self.clip:
            letter = self._clipped(cut, line, j, letter)
        return letter

    def _clipped(self, cut, line: int, j: int, letter: Letter) -> Letter:
        asset, rect, centre, base, spacing, space, kern = self.clip[line]
        if line not in self._layout:  # glyph x of every letter of the line, as image_text._set_line sets them
            word = self.lines[line]
            chars = [c for c in word if c != " "]
            ws = [self._plain(cut, line, k, c, k == len(chars) - 1).glyph.w for k, c in enumerate(chars)]
            xs, x, prev, k = [], 0, None, 0
            for c in word:
                if c == " ":
                    x += space
                    prev = None
                    continue
                if prev is not None:
                    x += spacing + kern.get((prev, c), 0)
                xs.append(x)
                x += ws[k]
                k += 1
                prev = c
            left = round(centre - x / 2)
            self._layout[line] = ([left + gx for gx in xs], base_image(cut.content, asset).load())
        xs, bpx = self._layout[line]
        x0 = xs[j]
        px = {}
        for (x, y), c in letter.glyph.px.items():
            ax, ay = x0 + x, base + y
            if callable(rect):
                px[(x, y)] = rect(bpx[ax, ay], c)
                continue
            inside = rect[0] <= ax < rect[2] and rect[1] <= ay < rect[3]
            px[(x, y)] = bpx[ax, ay] if inside else c
        return Letter(Glyph(px), letter.src)

    def source(self, cut, ch: str) -> str:
        for st in self.styles:
            s = st.source(cut, ch)
            if s != "missing" and not s.startswith("error"):
                return s
        return "missing"


# --- JojaMart slogan: 1 px handwriting on the wall above the door ------------------------------------------------
# One light blue (the plate's colour); x-height 4-5 rows, letters 1 px apart, a space is 3 px. Under "Joja" a small
# swoosh (rows +3, +4 under the baseline) is part of the slogan: it stays under the Joja of "Jojaga" (it is glued
# to the J, and the next letter kerned back by the swoosh's width). en gives J o j a e r . and b (for p), es the n
# (for n and u), it-IT the g (migliore), pt-BR m and l (melhor).
SLOGAN_INK = ((107, 138, 204, 255),)
SLOGAN_BOX = (54, 926, 140, 941)
_EN_S = src("en", SLOGAN_BOX, 935, SLOGAN_INK, "Life's better with Joja.")
_SWOOSH = src("en", (123, 937, 129, 941), 935, SLOGAN_INK, "swoosh")
_PT_S = src("pt-BR", SLOGAN_BOX, 935, SLOGAN_INK, "A vida é melhor com Joja.")
_ES_S = src("es-ES", SLOGAN_BOX, 936, SLOGAN_INK, "La vida es mejor con Joja.")
_IT_S = src("it-IT", SLOGAN_BOX, 935, SLOGAN_INK, "Con Joja la vita è migliore")
SLOGAN_WORDS = [Cols("L", _EN_S, 58, 61), Cols("\x01", _EN_S, 114, 118), Cols("~", _SWOOSH, 123, 129), Cols("o", _EN_S, 119, 123),
                Cols("j", _EN_S, 125, 128), Cols("a", _EN_S, 129, 134), Cols(".", _EN_S, 136, 137),
                Cols("e", _EN_S, 81, 84), Cols("r", _EN_S, 93, 96), Cols("b", _EN_S, 77, 80),
                Cols("m", _PT_S, 82, 87), Cols("l", _PT_S, 92, 93), Cols("n", _ES_S, 120, 123),
                Cols("g", _IT_S, 121, 125), Cols("t", _EN_S, 84, 87), Cols("s", _EN_S, 71, 75)]
def _cap_e(g) -> Letter:
    l_ = g("L")  # en's capital L of "Life's": a 6-row stem and a 3 px foot
    top = l_.glyph.top
    ink = l_.glyph.px[(0, top)]
    return Letter(Glyph({**l_.glyph.px, (1, top): ink, (2, top): ink, (1, top + 2): ink}), l_.src)


SLOGAN_BUILD = {
    "E": ("en capital L (Life's) with a top bar as long as its foot and a short middle bar", _cap_e),
    "J": ("en J with the swoosh that runs under 'Joja' (rows +3, +4)",
          lambda g: union((g("\x01"), 0, 0), (g("~"), 9, 0))),
    "p": ("en b upside down (its bowl stays on the x-height)", lambda g: flip_v(g("b"), -3)),
    "u": ("es n turned half round", lambda g: rot180(g("n"), -4)),
    "k": ("pt-BR l's stem with a 1 px arm and leg off its x-height", lambda g: _slogan_k(g)),
}


def _slogan_k(g) -> Letter:
    l_ = g("l")  # a 1 px stem as tall as the ascenders
    ink = next(iter(l_.glyph.px.values()))
    return Letter(Glyph({**l_.glyph.px, (2, -3): ink, (1, -2): ink, (2, -1): ink, (2, 0): ink}), l_.src)


SLOGAN_KERN = {("J", "o"): -11}  # the J's glyph is 15 px wide with the swoosh: the o goes 1 px after the J itself
# Owner review: the closed mart's notice is a pun on the slogan (it covers the middle, so the slogan's start, the
# notice and "Joja." read as one sentence). Every official variant keeps the brand whole right of the notice (en,
# fr, es, pt-BR: "... Joja."): only 23 px of slogan show there, room for "Joja." (21 px) but not "Jojaga." (32). So
# the slogan ends in the brand as a signature: "Elu on parem. Joja.", and the closed mart reads
# "Elu on" + notice + "Joja.".
SLOGAN_TEXT = "Elu on parem. Joja."  # pairs A and C (owner round 3)
SLOGAN_B = "Elu teeb paremaks Joja."  # pair B: the notice covers "b paremaks"
PAIR_ASK = ("JojaMart slogan and closed notice, which pair? A: 'Elu on parem. Joja.' / notice 'otsas' or 'läbi'; "
            "B: 'Elu teeb paremaks Joja.' / 'suletud' over 'b paremaks' (reads 'Elu tee suletud Joja'); "
            "C: 'Elu on parem. Joja.' / 'suletud' (reads 'Elu on suletud Joja')")
PAIR_RECOMMEND = ("A with 'otsas': both signs fit and 'Elu on otsas' is the everyday 'life is over', the English "
                  "pun; B doesn't fit (the open slogan is 91 px for 86, and 'Elu tee' runs 2 px under the notice); "
                  "C fits but 'suletud' says only that the shop is shut")


def slogan_alphabet(season: str) -> Alphabet:
    return Alphabet(SLOGAN_WORDS, SLOGAN_BUILD, derive=False, swap=SEASON_SWAP[season])


def mart(season: str, rect: str) -> Recipe:
    area = TextArea(f"e2-mart-{season}", f"Maps/{season}_town", (54, 909, 140, 941), 935, SLOGAN_TEXT,
                    slogan_alphabet(season), spacing=1, space=3, centre=97.5, kern=SLOGAN_KERN,
                    moves=(((68, 910, 124, 920), 0, 0),), context=(50, 902, 145, 945))
    return Recipe(region(season, rect), area,
                  [Option(SLOGAN_TEXT, note="pairs A and C: the brand as a signature, so the closed mart's notice "
                                            "can make the pun"),
                   Option(SLOGAN_B, note="pair B: 91 px for the slogan's 86 (en's letters, 1 px apart, 3 px "
                                         "spaces): it doesn't fit")],
                  room=((54, 927, 140, 941), (68, 910, 124, 920)),
                  note="JOJAMART (the brand) is painted back as drawn; only the slogan is Estonian. The swoosh "
                       "under 'Joja' stays under the J.",
                  review=Review(revised="round 3: the slogans of pairs A/C and B (t and s cut from en's 'better' and "
                                        "'Life's', k built) side by side with the closed mart's notices",
                                ask=PAIR_ASK, recommend=PAIR_RECOMMEND))


# --- the closed JojaMart: the red notice pinned over the slogan ----------------------------------------------------
# Black 1 px lowercase handwriting on red paper, written uphill (the English baseline climbs 2 rows over the word);
# every letter is cut on its own baseline and set on one row (the slant is not kept). en gives t e r i n d, es a (en's
# a is closed like an o), hu s, pt-BR l, es c (an o is the c and its mirror), tr-TR a K (its stem a row shorter, for
# k); p is en d turned half round, u en n turned half round. The slogan behind it (seen left and right of the notice)
# is the mart's Estonian slogan; its letters under the notice are hidden by the notice (Lines.clip).
BLACK = ((0, 0, 0, 255),)
NOTICE_BOX = (394, 925, 438, 939)


def _n(lang: str, base: int) -> Src:
    return src(lang, NOTICE_BOX, base, BLACK, "notice")


NOTICE_WORDS = [Cols("t", _n("en", 935), 398, 401), Cols("e", _n("en", 935), 401, 404),
                Cols("r", _n("en", 935), 405, 407), Cols("i", _n("en", 934), 414, 415),
                Cols("a", _n("es-ES", 934), 401, 404),
                Cols("n", _n("en", 934), 416, 419),
                Cols("d", _n("en", 933), 431, 434), Cols("s", _n("hu-HU", 933), 414, 417),
                Cols("l", _n("pt-BR", 934), 410, 411), Cols("c", _n("es-ES", 933), 409, 412),
                Cols("K", _n("tr-TR", 936), 400, 404)]
def _a_dots(g) -> Letter:
    a = g("a")
    top, ink = a.glyph.top, BLACK[0]
    return Letter(Glyph({**a.glyph.px, (0, top - 2): ink, (a.glyph.w - 1, top - 2): ink}), a.src)


NOTICE_BUILD = {
    "b": ("en d mirrored", lambda g: mirror(g("d"))),
    "ä": ("es a with two dots a row above it, in the 1 px pen", _a_dots),
    "p": ("en d turned half round", lambda g: rot180(g("d"), -3)),
    "u": ("en n turned half round", lambda g: rot180(g("n"), -4)),
    "o": ("es c and its mirror image", lambda g: closed_round(g("c"))),
    "k": ("tr-TR K with its stem a row shorter", lambda g: Letter(Glyph(
        {p: c for p, c in g("K").glyph.px.items() if p[1] > g("K").glyph.top}), None)),
}
NOTICE_ALPHABET = Alphabet(NOTICE_WORDS, NOTICE_BUILD, derive=False)
NOTICE_PAPER = ((396, 926, 437, 937), (395, 937, 405, 938))  # its bottom left corner hangs a row lower
DX = 320  # the closed mart is the open one 320 px to the right


# The closed mart's slogan line: "Elu on" ends at x 394 (left of the notice), "Joja." starts at x 437 (right of it);
# the hidden middle "parem." gets two spaces before it and four after, so the brand lands right of the notice.
CLOSED_SLOGAN = "Elu on  parem.    Joja."
CLOSED_CENTRE = 416.0  # the line is 84 px wide: it starts at x 374
# pair B: "Elu tee" (23 px) from x 374, then the hidden "b paremaks" (not set: it would be under the notice), then
# "Joja." from x 439: 14 spaces of 3 px; the line is 86 px wide
CLOSED_B = "Elu tee" + " " * 14 + "Joja."
CLOSED_B_CENTRE = 417.0


def terminated(season: str) -> Recipe:
    asset = f"Maps/{season}_town"
    slogan = slogan_alphabet("spring")  # the closed mart's slogan has spring's blue in every season
    def opt(word: str, note: str = "", line: str = CLOSED_SLOGAN, centre: float = CLOSED_CENTRE) -> Option:
        text = f"{line} / {word}"
        cl = {0: (asset, (395, 924, 438, 938), centre, 935, 1, 3, SLOGAN_KERN)}
        return Option(text, {"letters": Lines(text, [slogan, NOTICE_ALPHABET], clip=cl),
                             "lines": ((935, centre), (934, 416.0))}, note=note)
    area = TextArea(f"e2-terminated-{season}", asset, (374, 909, 460, 941), 935, CLOSED_SLOGAN, slogan, spacing=1,
                    space=3, kern=SLOGAN_KERN, lines=((935, CLOSED_CENTRE), (934, 416.0)),
                    moves=(((68 + DX, 910, 124 + DX, 920), 0, 0),), context=(370, 902, 465, 945))
    # the slogan shows left, right and under the notice (its descenders, rows 938-940)
    room = ((374, 927, 395, 941), (437, 927, 460, 941), (395, 938, 437, 941), *NOTICE_PAPER,
            (68 + DX, 910, 124 + DX, 920))
    return Recipe(region(season, "373,906,88,34"), area,
                  [opt("otsas", "A: reads 'Elu on otsas Joja.' (life is over)"),
                   opt("läbi", "A: reads 'Elu on läbi Joja.' (life is done)"),
                   opt("suletud", "B: reads 'Elu tee suletud Joja.'; 'b paremaks' is under the notice. 'Elu tee' is "
                       "23 px for the 21 left of the notice: its last e runs 2 px under the notice's edge (the fit "
                       "check can't see hidden letters): it doesn't fit", CLOSED_B, CLOSED_B_CENTRE),
                   opt("suletud", "C: reads 'Elu on suletud Joja.'")],
                  room=room,
                  note="JOJAMART is painted back; behind the notice the mart's slogan 'Elu on parem. Joja.' with "
                       "'parem.' hidden, as the English hides 'better with'. The English notice is written uphill; "
                       "the Estonian word sits on one row.",
                  review=Review(revised="round 3: the pairs A (otsas, läbi), B (suletud over 'b paremaks') and C "
                                        "(suletud) side by side",
                                ask=PAIR_ASK, recommend=PAIR_RECOMMEND))


# --- CLOSED sandwich board: 1 px capitals, 9 rows, letters 1 px apart, pink anti-alias at the corners --------------
# SULETUD needs 7 letters in the 25 px of paper (en CLOSED uses 23): only with the narrowest forms the variants have
# (pt-BR's 2 px E, en's 2 px L, a 3 px U built from pt's O), edge to edge. KINNI ("shut") is shorter.
CL_INKS = ((145, 77, 102, 255), (211, 179, 192, 255))
CL_BOX = (436, 973, 463, 986)


def _cl(lang: str, base: int = 983) -> Src:
    return src(lang, CL_BOX, base, CL_INKS, "board")


CLOSED_WORDS = [Cols("S", _cl("en"), 450, 453), Cols("L", _cl("en"), 442, 444), Cols("D", _cl("en"), 458, 461),
                Cols("E", _cl("pt-BR"), 440, 442), Cols("O", _cl("pt-BR"), 458, 461),
                Cols("H", _cl("pt-BR"), 446, 449), Cols("T", _cl("ru-RU"), 459, 462),
                Cols("I", _cl("it-IT"), 446, 447), Cols("K", _cl("tr-TR", 982), 439, 442)]


def _u_from_o(g) -> Letter:
    o = g("O")
    top = o.glyph.top
    px = {p: c for p, c in o.glyph.px.items() if p[1] != top}
    px.update({(x, top): c for (x, y), c in o.glyph.px.items() if y == top + 1})
    return Letter(Glyph(px), o.src)


def _n_from_h(g) -> Letter:
    h = g("H")
    ink = CL_INKS[0]
    top, bottom = h.glyph.top, h.glyph.bottom
    px = {(0, y): ink for y in range(top, bottom + 1)} | {(3, y): ink for y in range(top, bottom + 1)}
    mid = (top + bottom) // 2
    px.update({(1, mid - 2): ink, (1, mid - 1): ink, (2, mid): ink, (2, mid + 1): ink})
    return Letter(Glyph(px), h.src)


CLOSED_BUILD = {
    "D": ("en D without the board's corner pixel under it", lambda g: keep(g("D"), lambda x, y: y > 0)),
    "K": ("tr-TR K with its arm carried up to the top row (tr's top row is the stem alone: it read as a k)",
          lambda g: Letter(Glyph({**g("K").glyph.px, (2, g("K").glyph.top): CL_INKS[0]}), g("K").src)),
    "U": ("pt-BR O with its top bar opened", _u_from_o),
    "N": ("pt-BR H's stems 4 px apart, its bar turned into a 2-step diagonal", _n_from_h),
}
CLOSED_ALPHABET = Alphabet(CLOSED_WORDS, CLOSED_BUILD, derive=False)


class RowDropped(Alphabet):
    """The letters of ``inner`` one row shorter: glyph row ``row`` (a straight stretch of every letter's stems) is
    left out and the rows above it move down. Not a scale: strokes, widths and corners stay as drawn."""

    def __init__(self, inner: Alphabet, row: int):
        super().__init__(inner.words, inner.build, inner.derive, swap=inner.swap)
        self.inner, self.row = inner, row

    def get(self, cut, ch: str, _stack: tuple = ()):
        got = self.inner.get(cut, ch, _stack)
        if got is None:
            return None
        px = {(x, y + (1 if y < self.row else 0)): c for (x, y), c in got[0].glyph.px.items() if y != self.row}
        return Letter(Glyph(px), got[0].src), f"{got[1]}; one straight row shorter"


# 8 rows instead of the English 9 (about 11 % lower): row -6 is a straight stem row in every letter (S's top
# stroke, N's diagonal starts below it)
CLOSED_SMALL = RowDropped(CLOSED_ALPHABET, -6)


def closed(season: str) -> Recipe:
    area = TextArea(f"e2-closed-{season}", f"Maps/{season}_town", (437, 974, 462, 984), 983, "KINNI",
                    CLOSED_SMALL, spacing=1, centre=449.5, context=(432, 968, 467, 990))
    small = "8 rows (the English 9): every letter one straight stem row shorter"
    return Recipe(region(season, "432,968,31,24"), area,
                  [Option("SULETUD", note=small + "; edge to edge on the paper (no margin; en has 1 px each side)"),
                   Option("KINNI", note=small),
                   Option("SULETUD", {"letters": CLOSED_ALPHABET}, note="the English 9 rows, for comparison")],
                  review=Review(approved="SULETUD",
                                revised="owner approved SULETUD (round 3), in the 8-row letters (the English 9)"))


# --- Joja Cola billboard: three lines in three styles ---------------------------------------------------------
# "Joja Cola" and its logo stay (painted back). Line 1: cyan capitals with a blue outline (7 rows); line 2 cream
# capitals between = flanks; line 3 slanted pink capitals with speed marks before and a > after. The bubbles beside
# en's FUEL go (tr-TR's and pt-BR's line 1 fills the board too).
# Line 1 TANGI: T A I from tr-TR (HAYATI), G pt-BR (GÁS), N built from tr-TR's H. Line 2 ELU: E L from hu-HU
# (ÉLET), U tr-TR (DOLU), flanks en. Line 3 TÄIS: T ru-RU (line 1 there is in this style), A pt-BR (VIDA) with two
# dots, I en, S built from en's E; speed marks and > en.
CYAN = ((7, 128, 238, 255), (185, 242, 240, 255), (13, 207, 238, 255))
CREAM = ((250, 235, 214, 255), (250, 243, 241, 255), (151, 117, 228, 255))
PINK = ((151, 117, 228, 255), (250, 213, 241, 255), (248, 152, 228, 255))
COLA_X = (257, 299)


def _cola(lang: str, rows, base: int, inks) -> Src:
    return src(lang, (COLA_X[0], rows[0], COLA_X[1], rows[1]), base, inks, "billboard")


def _l1(lang: str, base: int = 937) -> Src:
    return _cola(lang, (base - 7, base + 1), base, CYAN)


def _l2(lang: str) -> Src:
    return _cola(lang, (939, 947), 946, CREAM)


def _l3(lang: str, base: int = 955) -> Src:
    return _cola(lang, (base - 7, base + 1), base, PINK)


def _cola_n(g) -> Letter:
    """N: the H's stems one column further apart, its bar (one row) a diagonal down the gap in the bar's colours."""
    h = g("H")
    top = h.glyph.top
    bar = next(y for (x, y) in h.glyph.px if x == 3)  # the row where the bar crosses the gap
    face, low = h.glyph.px[(1, top)], h.glyph.px[(3, bar)]
    px = {(x if x < 3 else x + 1, y): c for (x, y), c in h.glyph.px.items() if not (x == 3 and y == bar)}
    if (4, bar) in h.glyph.px:  # the bar crosses the right stem's outline: put the outline back
        px[(5, bar)] = h.glyph.px[(4, top)]
    px.update({(3, top + 1): face, (3, top + 2): face, (4, top + 3): low, (4, top + 4): low})
    return Letter(Glyph(px), h.src)


COLA_1 = Alphabet(
    [Cols("T", _l1("tr-TR"), 283, 289), Cols("A", _l1("tr-TR"), 277, 283), Cols("I", _l1("tr-TR"), 289, 295),
     Cols("H", _l1("tr-TR"), 259, 265), Cols("G", _l1("pt-BR", 936), 278, 284)],
    {"N": ("tr-TR H's stems a column further apart, its bar turned into a diagonal", _cola_n)}, derive=False)
def _cola_t(g) -> Letter:
    """t: es i's stem (outline, face, shade by row) carried up two rows, with a bar on the x-height's top row in
    the stroke's colours (outline left, face right), as es e's top row."""
    i = g("i")
    col = {y: (i.glyph.px[(0, y)], i.glyph.px[(1, y)]) for y in range(-3, 1)}
    px = {}
    for y in range(-6, 1):
        out, face = col.get(y, col[-3 if y % 2 else -2])
        px[(1, y)], px[(2, y)] = out, face
    out, face = col[-3]
    px.update({(0, -4): out, (1, -4): face, (2, -4): face, (3, -4): face})
    return Letter(Glyph(px), i.src)


_ES1 = _cola("es-ES", (927, 939), 935, CYAN)
# es-ES sets line 1 ("Energía") in a smaller lowercase of the same style: x-height 5 rows (the capitals 7),
# letters sharing their outline column (spacing 0)
COLA_1S = Alphabet(
    [Cols("n", _ES1, 267, 272), Cols("g", _ES1, 282, 289), Cols("í", _ES1, 288, 291), Cols("a", _ES1, 291, 296)],
    {"a": ("es a (Energía)", lambda g: keep(g("a"), lambda x, y: y < -4)),
     "i": ("es í without its accent", lambda g: keep(g("í"), lambda x, y: y < -4)),
     "t": ("es i's stem two rows taller with a bar on the x-height's top row", _cola_t)}, derive=False)
_EN1 = _l1("en")
COLA_1L = Alphabet(
    [Cols("E", _EN1, 279, 284), Cols("L", _EN1, 284, 290), Cols("A", _l1("tr-TR"), 277, 283)], derive=False)
def _cream_n(g) -> Letter:
    """N: tr-TR U's two stems (their straight rows carried to the top and bottom rows), the right one a column
    further out, with a diagonal in the stems' face colour (shade under each step) between them."""
    u = g("U").glyph.px
    face, shade = u[(1, -2)], u[(1, -5)]
    px = {}
    for y in range(-6, 1):
        src_y = min(max(y, -5), -1)
        for x in range(0, 3):
            if (x, src_y) in u:
                px[(x, y)] = u[(x, src_y)]
        for x in range(4, 6):
            if (x, src_y) in u:
                px[(x + 1, y)] = u[(x, src_y)]
    for x, y in ((3, -5), (3, -4), (4, -3), (4, -2)):
        px[(x, y)] = face
    px[(3, -3)] = px.get((3, -3), shade)
    px[(4, -1)] = shade
    return Letter(Glyph(px), g("U").src)


COLA_2 = Alphabet(
    [Cols("D", _l2("tr-TR"), 266, 273), Cols("E", _l2("hu-HU"), 278, 283), Cols("L", _l2("hu-HU"), 272, 278), Cols("U", _l2("tr-TR"), 283, 289),
     Cols("<", _l2("en"), 260, 265), Cols(">", _l2("en"), 290, 295)],
    {"N": ("tr-TR U's stems set a column apart with a diagonal between them", _cream_n)}, derive=False)


def _t3(g) -> Letter:
    """ru-RU's T without the speed marks that touch its stem (rows -4, -1) and the next letter's shades."""
    return keep(g("T"), lambda x, y: (y == -4 and x < 3) or (y == -1 and x < 2) or (y >= -3 and x > 4))


def _a_umlaut(g) -> Letter:
    """pt-BR's A (VIDA) without the D's bowl in its first column, with two light dots on the row above the gap
    over its top."""
    a = keep(g("A"), lambda x, y: x == 0 and y < 0)
    top = a.glyph.top
    xs = sorted(x for x, y in a.glyph.px if y == top)
    light = a.glyph.px[(xs[0], top)]
    return Letter(Glyph(a.glyph.px | {(xs[0], top - 2): light, (xs[-1], top - 2): light}), a.src)


def _s_from_e(g) -> Letter:
    """S: en's E (without the > after it and the F's bar end before it) with its stroke below the middle bar moved
    to the bar's right end."""
    e = keep(g("E"), lambda x, y: (x >= 8 and y >= -4) or (x <= 1 and y == -6))
    bar = -3
    lower = {(x, y): c for (x, y), c in e.glyph.px.items() if bar < y < 0}
    px = {p: c for p, c in e.glyph.px.items() if p not in lower}
    bar_right = max(x for x, y in e.glyph.px if y == bar)
    stroke = {(x, y): c for (x, y), c in lower.items() if c != PINK[0]}  # the stroke, not its shade
    dx = bar_right - max(x for x, _ in stroke)
    px.update({(x + dx, y): c for (x, y), c in stroke.items()})
    return Letter(Glyph(px), e.src)


COLA_3 = Alphabet(
    [Cols("T", _l3("ru-RU", 936), 260, 268), Cols("A", _l3("pt-BR"), 285, 295), Cols("I", _l3("en"), 270, 278),
     Cols("E", _l3("en"), 284, 294), Cols("<", src("en", (261, 951, 264, 955), 955, PINK, "speed marks"), 261, 264),
     Cols(">", _l3("en"), 292, 299)],
    {"T": ("ru-RU Т without the speed marks at its stem", _t3),
     "Ä": ("pt-BR A (VIDA) with two dots in its light pink, a row above it", _a_umlaut),
     "I": ("en I", lambda g: keep(g("I"), lambda x, y: y in (-3, 0) and x >= 6)),
     ">": ("en >", lambda g: keep(g(">"), lambda x, y: y < -4)),
     "S": ("en E with its lower stroke moved to the middle bar's right end", _s_from_e),
     # en's upper mark is 4 px, its last pixel in the L's column (not cut)
     "<": ("en speed marks", lambda g: union((g("<"), 0, 0), (Letter(Glyph({(0, -4): PINK[0]}), None), 3, 0)))},
    derive=False)


# For the comparison text TANGI / OMA / ELU (owner round 3): the cream O and A come from tr-TR (DOLU) and pt-BR
# (À SUA); the cream M is tr U upside down with a third stem down its gap; the pink L is en's (LIFE) and the pink U
# that L with a second stem as slanted, at the foot's right end.
def _cream_m(g) -> Letter:
    u = g("U")
    top, bottom = u.glyph.top, max(y for _, y in u.glyph.px)
    arch = flip_v(u, top + bottom)
    face = u.glyph.px[(1, -2)]
    mid = {(3, y): face for y in range(top, top + 4)}
    return Letter(Glyph({**arch.glyph.px, **mid}), u.src)


def _pink_u(g) -> Letter:
    l_ = g("L")
    foot = max(y for _, y in l_.glyph.px)
    stem = {(x + 3, y): c for (x, y), c in l_.glyph.px.items() if y < foot}
    return Letter(Glyph({**stem, **l_.glyph.px}), l_.src)


COLA_2C = Alphabet(COLA_2.words + [Cols("O", _l2("tr-TR"), 273, 279), Cols("A", _l2("pt-BR"), 286, 293)],
                   {**COLA_2.build, "M": ("tr-TR U upside down with a third stem down its gap", _cream_m)},
                   derive=False)
COLA_3C = Alphabet(COLA_3.words + [Cols("L", _l3("en"), 264, 270)],
                   {**COLA_3.build, "U": ("en L (LIFE) with a second stem as slanted at its foot's right end",
                                          _pink_u)}, derive=False)


def _flank(side: str, gap: int = 1):
    ch = "<" if side == "left" else ">"
    return lambda cut, st, letter: attach(letter, st(cut, ch), side, gap)


COLA_DECO = {1: (_flank("left"), _flank("right")), 2: (_flank("left", 0), _flank("right", 0))}
COLA_TEXT = "TANGI / ELU / TÄIS"
# slanted letters set by their rows, 1 px apart where they come closest (kern_rows of the letters above)
COLA_KERN = {("T", "Ä"): -4, ("Ä", "I"): -1, ("I", "S"): -2, ("L", "U"): -1}


# en's bubbles beside FUEL (line 1), painted back from the English art when line 1 leaves room for them
COLA_BUBBLES = (((258, 930, 265, 938), 0, 0), ((291, 930, 299, 938), 0, 0))
COLA_BRAND = ((258, 914, 299, 930), 0, 0)


def cola(season: str, rect: str) -> Recipe:
    swap = SEASON_SWAP[season]

    def sw(a: Alphabet) -> Alphabet:
        return Alphabet(a.words, a.build, derive=False, swap=swap)
    caps, small, caps_l, cream, pink = (sw(a) for a in (COLA_1, COLA_1S, COLA_1L, COLA_2, COLA_3))
    cream_c, pink_c = sw(COLA_2C), sw(COLA_3C)
    # line 3 a row lower than en's: Ä's dots get a free row above them and one below line 2
    lines = ((937, 278.0), (946, 278.0), (956, 278.0))

    def opt(text: str, line1: Alphabet, note: str = "", base1: int = 937, bubbles: bool = True,
            spacing1: bool = False, more: bool = False) -> Option:
        styles = [line1, cream_c, pink_c] if more else [line1, cream, pink]
        over = {"letters": Lines(text, styles, deco=COLA_DECO),
                "lines": ((base1, 277.5 if bubbles else 278.0),) + lines[1:],
                "moves": (COLA_BRAND, *(COLA_BUBBLES if bubbles else ()))}
        if spacing1:  # es's lowercase shares its outline column: no gap (kern -1 between every pair of line 1)
            over["kern"] = {**COLA_KERN, **{(x, y): -1 for x in "tangi" for y in "tangi"}}
        return Option(text, over, note=note)
    area = TextArea(f"e2-cola-{season}", f"Maps/{season}_town", (258, 914, 299, 957), 946, COLA_TEXT, cream,
                    spacing=1, space=3, kern=COLA_KERN, lines=lines,
                    moves=(COLA_BRAND,), context=(254, 910, 304, 961))
    return Recipe(region(season, rect), area, [
        opt("LAE / ELU / TÄIS", caps_l, "owner approved: 'charge life full'. L E en (FUEL), A tr-TR"),
        opt("TANGI / OMA / ELU", caps, "for comparison: 'fuel your life', the English order; TANGI fills line 1 "
            "(no room for the bubbles). Cream O tr-TR, A pt-BR, M built; pink L en, U built", bubbles=False,
            more=True),
        opt("tangi / OMA / ELU", small, "for comparison, line 1 in es's smaller lowercase so the bubbles fit",
            base1=936, spacing1=True, more=True)],
                  room=((258, 930, 299, 957), (258, 914, 299, 930)),
                  review=Review(approved="LAE / ELU / TÄIS",
                                revised="owner approved LAE / ELU / TÄIS (round 3); TANGI OMA ELU rendered for "
                                        "comparison"))


# --- ICE (summer): red capitals on a plank, 6 rows, 1 px strokes ------------------------------------------------
# A letter pixel over the plank's shaded rows is darker (202,71,57) than over the plank (255,104,85). JÄÄTIS fits
# at the variants' 3 px caps: A T I from it-IT (GELATI), S from pt-BR (SORVETE, its capital), J built from it's T
# (a pixel left of its stem's foot), Ä it's A with two dots. The line goes a row lower than en's so the dots have
# a free row under them (on the shaded row under the plank's edge).
ICE_INK, ICE_DARK = (255, 104, 85, 255), (202, 71, 57, 255)
ICE_SHADE = (124, 58, 39, 255)
ICE_BOX = (437, 629, 462, 637)


def _ice(lang: str) -> Src:
    return Src("Maps/summer_town", lang, ICE_BOX, "sign", 635, plain=True, inks=(ICE_INK, ICE_DARK))


def _j_from_t(g) -> Letter:
    t = g("T")
    stem = next(x for (x, y) in t.glyph.px if y == 0)
    return Letter(Glyph(t.glyph.px | {(stem - 1, 0): t.glyph.px[(stem, 0)]}), t.src)


def _dots(g) -> Letter:
    a = g("A")
    top = a.glyph.top
    return Letter(Glyph(a.glyph.px | {(0, top - 2): ICE_INK, (a.glyph.w - 1, top - 2): ICE_INK}), a.src)


ICE_ALPHABET = Alphabet(
    [Cols("A", _ice("it-IT"), 448, 451), Cols("T", _ice("it-IT"), 452, 455), Cols("I", _ice("it-IT"), 456, 459),
     Cols("S", _ice("pt-BR"), 438, 441)],
    {"J": ("it-IT T with a pixel left of its stem's foot", _j_from_t),
     "Ä": ("it-IT A with two dots a row above it", _dots)}, derive=False)


def _ice_shade(bg, c):
    return ICE_DARK if bg == ICE_SHADE else ICE_INK


def ice() -> Recipe:
    asset = "Maps/summer_town"
    lines = ((636, 449.5),)

    def opt(text: str, note: str = "") -> Option:
        clip = {0: (asset, _ice_shade, 449.5, 636, 1, 3, {})}
        return Option(text, {"letters": Lines(text, [ICE_ALPHABET], clip=clip), "lines": lines}, note=note)
    area = TextArea("e2-ice", asset, ICE_BOX, 636, "JÄÄTIS", ICE_ALPHABET, spacing=1, space=3, lines=lines,
                    context=(430, 622, 469, 642))
    return Recipe(region("summer", "438,629,25,8"), area,
                  [opt("JÄÄTIS", "the variants' 3 px capitals, a row lower than en's ICE (room for the dots)")],
                  room=(ICE_BOX,))


# --- Join us board: purple letters with a lilac edge, two sizes ----------------------------------------------------
# Line 1 is the small hand of "Join us." (caps 4 rows, x-height 3), line 2 the bigger one of "Thrive." (5 rows).
# Line 1: i u from en, L from tr-TR's KATILIN (4-row capitals), t from tr's T (bar a row lower), ! from pt-BR
# (a row shorter). Line 2: i e from en, s from fr-FR (nous), t from en's T (bar a row lower), ! pt-BR; Õ is an O
# built from en's e (its stem, top and bottom bars, closed with the stem's mirror) with a tilde in its stroke.
# A 5-row Õ with its tilde and a gap needs 8 rows under line 1 and the paper has 7: line 2 goes one row lower than
# en's (onto the paper's last row) and the tilde sits right on the O.
JOIN_INKS = ((95, 53, 148, 255), (193, 156, 238, 255))


def _j(lang: str, base: int) -> Src:
    """The line of the board around ``base`` (line 1 ends at 977-978, line 2 at 982-983)."""
    rows = (972, 979) if base <= 978 else (978, 985)
    return src(lang, (116, rows[0], 143, rows[1]), base, JOIN_INKS, "board")


def _t_from_T(g) -> Letter:
    t = g("T")
    top = t.glyph.top
    stem = next(x for (x, y) in t.glyph.px if y == t.glyph.bottom)
    px = {(x, y + 1): c for (x, y), c in t.glyph.px.items() if y + 1 <= 0}
    px[(stem, top)] = t.glyph.px[(stem, top + 1)]
    return Letter(Glyph(px), t.src)


def _shorter(letter: Letter, row: int) -> Letter:
    """Without one row (relative to the baseline): the rows above it move down one."""
    return Letter(Glyph({(x, y + 1 if y < row else y): c for (x, y), c in letter.glyph.px.items() if y != row}),
                  letter.src)


def _o_from_e(g) -> Letter:
    e = g("e")
    top, bottom = e.glyph.top, e.glyph.bottom
    stem = {(0, y): e.glyph.px[(0, y)] for y in range(top, bottom + 1) if (0, y) in e.glyph.px}
    w = e.glyph.w
    px = {p: c for p, c in e.glyph.px.items() if p[1] in (top, bottom)} | stem
    px |= {(w - 1, y): c for (_, y), c in stem.items()}
    return Letter(Glyph(px), e.src)


JOIN_SMALL = Alphabet(
    [Cols("i", _j("en", 977), 126, 127), Cols("u", _j("en", 977), 133, 136), Cols("s", _j("en", 977), 137, 139),
     Cols("o", _j("en", 977), 122, 125), Cols("n", _j("en", 977), 128, 131), Cols("J", _j("en", 977), 118, 121),
     Cols("L", _j("tr-TR", 982), 131, 133), Cols("T", _j("tr-TR", 982), 125, 128),
     Cols("!", _j("pt-BR", 983), 137, 138), Cols(".", _j("en", 977), 140, 141)],
    {"t": ("tr-TR T with its bar a row lower", _t_from_T),
     "!": ("pt-BR ! a row shorter", lambda g: _shorter(g("!"), -3))},
    derive=False)
def _o_tilde(g) -> Letter:
    """Õ: the O with a 4 px tilde wave in its own stroke colour directly on top (no gap row: the board has none
    to spare)."""
    o = g("O")
    top = o.glyph.top
    ink = o.glyph.px[(0, top + 1)]
    px = dict(o.glyph.px)
    px.update({(1, top - 2): ink, (3, top - 2): ink, (0, top - 1): ink, (2, top - 1): ink})
    return Letter(Glyph(px), o.src)


def _o_tilde_gap(g) -> Letter:
    """Õ with an empty row between the O and its tilde (room left of line 1 once the lines are set apart)."""
    o = g("O")
    top = o.glyph.top
    ink = o.glyph.px[(0, top + 1)]
    px = dict(o.glyph.px)
    px.update({(1, top - 3): ink, (3, top - 3): ink, (0, top - 2): ink, (2, top - 2): ink})
    return Letter(Glyph(px), o.src)


JOIN_BIG = Alphabet(
    [Cols("i", _j("en", 983), 130, 131), Cols("e", _j("en", 983), 136, 139), Cols("T", _j("en", 983), 118, 121),
     Cols("h", _j("en", 983), 122, 125), Cols("r", _j("en", 983), 126, 129), Cols(".", _j("en", 983), 140, 141),
     Cols("s", _j("fr-FR", 982), 135, 137), Cols("!", _j("pt-BR", 983), 137, 138)],
    {"t": ("en T with its bar a row lower", _t_from_T),
     "O": ("en e's stem, top and bottom bars, closed by the stem's mirror", _o_from_e),
     "Õ": ("that O with a tilde wave in its stroke right on top", _o_tilde)})
JOIN_GAP = Alphabet(JOIN_BIG.words, {**JOIN_BIG.build, "Õ": ("that O with a tilde wave in its stroke, a row above "
                                                                "it", _o_tilde_gap)})
JOIN_TEXT = "Liitu. / Õitse."  # owner round 3 ("Liitu. Õitse."); the game text has "Liitu meiega. Õitse."


def join_us(season: str, rect: str) -> Recipe:
    swap = SEASON_SWAP[season]
    small = Alphabet(JOIN_SMALL.words, JOIN_SMALL.build, derive=False, swap=swap)
    big = Alphabet(JOIN_BIG.words, JOIN_BIG.build, swap=swap)
    gap = Alphabet(JOIN_GAP.words, JOIN_GAP.build, swap=swap)

    def opt(text: str, note: str = "", lines=((977, 129.5), (984, 129.5)), second=big) -> Option:
        return Option(text, {"letters": Lines(text, [small, second]), "lines": lines}, note=note)
    area = TextArea(f"e2-join-{season}", f"Maps/{season}_town", (117, 974, 142, 984), 983, JOIN_TEXT, big,
                    spacing=1, space=3, lines=((977, 129.5), (983, 129.5)), context=(110, 966, 148, 992))
    # line 1 (16 px) against the paper's right edge (x 125-140), line 2 (19 px) against its left (x 118-136): Õ
    # (x 118-121) is clear of line 1, so its tilde goes beside line 1's last row with a gap row under it
    apart = ((977, 133.0), (983, 127.5))
    return Recipe(region(season, rect), area, [
        opt(JOIN_TEXT, "the owner's 'Liitu. Õitse.'; lines set apart (line 1 right, line 2 left), Õ's tilde with "
                       "a gap row; the full stops are en's (Join us. / Thrive.)", apart, gap),
        opt("Liitu meiega. / Õitse.", "the game text's tagline: 'Liitu meiega.' is about 42 px in line 1's hand "
                                      "for the paper's 23, and the hand has no m, e, g or a: it doesn't fit",
            apart, gap),
        opt("Liitu! / Õitse!", "round 2's text, for comparison", apart, gap)],
                  room=((118, 974, 141, 985),),  # the paper inside its corner pins
                  review=Review(revised="round 3: the owner's 'Liitu. Õitse.' (lines set apart as asked in round 2)",
                                ask="Joja tagline: the game text (Joja catalogue) has 'Liitu meiega. Õitse.', which "
                                    "can't fit this board; the board says 'Liitu. Õitse.'. Change the text's tagline "
                                    "to 'Liitu. Õitse.' so text and images match?",
                                recommend="yes: 'Liitu. Õitse.' everywhere (text and images); it is as short as the "
                                          "English and fits every Joja image"))


RECIPES: list = [
    *(mart(s, r) for s, r in (("spring", "53,900,92,49"), ("summer", "53,906,88,43"), ("fall", "53,906,88,34"),
                              ("winter", "53,906,88,43"))),
    *(terminated(s) for s in SEASONS),
    *(join_us(s, r) for s, r in (("spring", "113,957,31,35"), ("summer", "113,957,31,35"),
                                 ("fall", "113,956,31,36"), ("winter", "113,956,31,36"))),
    *(closed(s) for s in SEASONS),
    *(cola(s, "259,917,58,41") for s in SEASONS),
    ice(),
]
