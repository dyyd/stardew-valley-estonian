"""Phase E step 2 text recipes (tools/image_e2.py) for the Minigames sheets: the Joja office (jojacorps) and the
Xbox profile button.

The office's wall slogans are not painted in a colour: their letters brighten the lamp-lit wall under them (the
English letters are the wall plus about 22 grey levels, the slogan on the panel the wall plus (4, 23, 54)), and the
wall is a smooth gradient. Their letters are cut as masks (pixels clearly brighter than their neighbourhood) and
drawn back the same way, brightening the clean wall where they land (``LitArea``). The blue Joja wordmark in the
slogans is a brand and stays as drawn: the clean base of these two areas took it out, so it is put back from the
English art, as the letter-like token ``Ｊ`` (the wordmark with its full stop) or ``ｊ`` (without it, for a case
ending after it, "Jojaga").
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from statistics import median

import image_clean
import image_text as it
from image_e2 import Alphabet, Cols, Option, Recipe, Review, recoloured
from image_text import Letter, Src, TextArea, part, union
from make_textures import Glyph, TextureError, segment
from PIL import Image

JOJA = "Minigames/jojacorps"
XB1 = "Minigames/Xb1ProfileButton"


def flipped(letter: Letter) -> Letter:
    """The letter turned upside down about its own rows."""
    g = letter.glyph
    top, bottom = g.top, g.bottom
    return Letter(Glyph({(x, top + bottom - y): c for (x, y), c in g.px.items()}), letter.src)


def shifted(letter: Letter, dx: int = 0, dy: int = 0) -> tuple[Letter, int, int]:
    return (letter, dx, dy)


# --- the fired worker's sticker "Terminated" (pink note, hand-scrawled black lowercase) ---------------------------
# One-pixel scrawl, x-height 5, ascenders 7; the letters drift upwards along the word, so every letter is cut with
# its own baseline and set on one. Only the T is a capital: the variants give lowercase only (no capital V, A or D),
# so the owner's VALLANDATUD is set in the sticker's lowercase.

INK = (0, 0, 0, 255)
FR_INK = (0, 12, 22, 255)  # fr-FR's viré is drawn in a near-black


def note_src(lang: str, word: str, base: int) -> Src:
    return Src(JOJA, lang, (505, 746, 560, 764), word, base, plain=True, inks=(INK, FR_INK))


def _l(g) -> Letter:
    return union((part(g("d"), cols=(2, 3)), -2, 0))  # d's stem, moved to column 0


NOTE_LETTERS = Alphabet([
    Cols("a", note_src("en", "Terminated", 759), 537, 541),
    Cols("n", note_src("en", "Terminated", 759), 533, 536),
    Cols("i", note_src("en", "Terminated", 759), 531, 532),
    Cols("t", note_src("en", "Terminated", 758), 541, 544),
    Cols("e", note_src("en", "Terminated", 758), 544, 547),
    Cols("d", note_src("en", "Terminated", 758), 548, 551),
    Cols("v", note_src("fr-FR", "viré", 758), 522, 526),
    Cols("s", note_src("es-ES", "despedido", 758), 525, 528),
    Cols("p", note_src("es-ES", "despedido", 758), 529, 532),
    Cols("o", note_src("pt-BR", "Terminado", 756), 549, 552),
], build={
    "l": ("l: the stem of en's d", _l),
    "u": ("u: en's n turned upside down", lambda g: flipped(g("n"))),
    "h": ("h: d's stem (as l) with the arch of en's n", lambda g: union((_l(g), 0, 0), (part(g("n"), cols=(1, 3)), 0, 0))),
    "ä": ("ä: en's a with two dots of en's i over its bowl",
          lambda g: union((g("a"), 0, 0), (part(g("i"), rows=(-6, -5)), 0, 0), (part(g("i"), rows=(-6, -5)), 2, 0))),
    "k": ("k: d's stem (as l) with two one-pixel strokes of the scrawl meeting it", lambda g: _k(g)),
    "õ": ("õ: pt Terminado's o with a four-pixel zigzag of the scrawl over it", lambda g: _o_tilde(g)),
}, derive=False, swap={FR_INK: INK})


def _px(g, pts) -> Letter:
    return Letter(Glyph({p: INK for p in pts}), g("d").src)


def _k(g) -> Letter:
    return union((_l(g), 0, 0), (_px(g, [(0, -2), (1, -2), (2, -3), (3, -4), (2, -1), (3, 0)]), 0, 0))


def _o_tilde(g) -> Letter:
    o = g("o")
    top = o.glyph.top
    return union((o, 0, 0), (_px(g, [(0, top - 2), (1, top - 3), (2, top - 2), (3, top - 3)]), 0, 0))


NOTE_ROOM = ((514, 750, 552, 761),)


@dataclass
class Curved(TextArea):
    """The word set flat, then every letter (cut at the empty columns of the scrawl) moved up or down to the
    baseline the sticker has under its centre: ``curve`` is (first column, baseline row) steps, left to right."""
    curve: tuple = ()

    def draw(self, cut, word=None, img=None, strict=True):
        flat = it.render(cut, self, word, img, strict)
        if not self.curve:
            return flat
        ref = img if img is not None else it.render(cut, self, "", None, strict=False)
        a, b = flat.load(), ref.load()
        x0, y0, x1, y1 = self.box
        text = {(x, y): a[x, y] for y in range(y0 - 4, y1 + 4) for x in range(x0 - 4, x1 + 4) if a[x, y] != b[x, y]}
        out = ref.copy()
        px = out.load()
        cols = sorted({x for x, _ in text})
        groups: list[list[int]] = []
        for x in cols:
            if groups and x == groups[-1][-1] + 1:
                groups[-1].append(x)
            else:
                groups.append([x])
        for g in groups:
            centre = (g[0] + g[-1]) / 2
            base = next((b_ for start, b_ in reversed(self.curve) if centre >= start), self.curve[0][1])
            dy = base - self.base
            for (x, y), c in text.items():
                if g[0] <= x <= g[-1]:
                    px[x, y + dy] = c
        return out


# The sticker's bottom edge rises in steps along the word (its last pink row is 762 up to x 520, 761 to 525, 760 to
# 539, 759 beyond): owner (2026-12-08) asked the text to follow it, so each letter sits two rows above that edge.
NOTE_CURVE = ((0, 760), (521, 759), (526, 758), (540, 757))
TERMINATED = Recipe(
    "Minigames/jojacorps@509,743,82,25",
    Curved("e2-terminated", JOJA, (514, 750, 552, 761), 759, "lõpetatud", NOTE_LETTERS, spacing=1,
           centre=533, context=(503, 741, 594, 770)),
    [Option("koondatud", note="made redundant: the corporate euphemism (owner's choice)",
            superseded="owner (2026-12-08): the text should curve with the sticker (last option)"),
     Option("lõpetatud", note="ended, as a contract or an account: the cold, final ring of the English"),
     Option("lahkunud", note="left: the company, or this world (the scene's dark joke)"),
     Option("otsas", note="used up, done for: ru-RU's burnt out"),
     Option("vallandatud", note="the first proposal: fired"),
     Option("koondatud", {"curve": NOTE_CURVE},
            note="owner: curved with the sticker: each letter two rows above its bottom edge, rising to the right")],
    room=NOTE_ROOM,
    review=Review(approved="koondatud",
                  revised="owner approved koondatud; round 2: the letters follow the sticker's curve (last option)"),
    note="Scrawled lowercase: letters from en Terminated, fr viré (v), es despedido (s, p), pt Terminado (o); "
         "l, u, h, ä, k, õ built from them.")


# --- the wall panel's lamp labels "work" (white, green lamp) / "rest" (dark grey, red lamp) -----------------------
# A small pixel font, x-height 5. Every letter takes its label's colour: the white ones are recoloured where a
# letter only exists in the other label's colour.

WHITE_L, DARK_L = (216, 216, 216, 255), (84, 84, 84, 255)
TO_DARK, TO_WHITE = {WHITE_L: DARK_L}, {DARK_L: WHITE_L}


def label_src(lang: str, word: str, base: int) -> Src:
    return Src(JOJA, lang, (200, 82, 269, 95), word, base, plain=True, inks=(WHITE_L, DARK_L))


def _dot(g) -> Letter:
    return part(g("j"), rows=(-5, -4))


LABEL_LETTERS = Alphabet([
    Cols("o", label_src("en", "work", 91), 208, 212),
    Cols("k", label_src("en", "work", 91), 217, 221),
    Cols("t", label_src("en", "rest", 90), 257, 260),
    Cols("s", label_src("en", "rest", 90), 253, 256),
    Cols("p", label_src("fr-FR", "repos", 91), 255, 259),
    Cols("u", label_src("hu-HU", "munka", 91), 212, 218),
    Cols("h", label_src("pt-BR", "Trabalho", 91), 226, 229),
    Cols("a", label_src("pt-BR", "Trabalho", 91), 212, 215),
    Cols("j", label_src("es-ES", "Trabajo", 91), 224, 226),
], build={
    # the green lamp's word is white, the red lamp's dark
    "t": ("t: en rest's t in the white of the green lamp's label", lambda g: recoloured(g("t"), TO_WHITE)),
    "ö": ("ö: en work's o with two dots like es Trabajo's j dot",
          lambda g: union((g("o"), 0, 0), (_dot(g), 0, -1), (_dot(g), 3, -1))),
    "u": ("u: hu munka's u in the dark label colour", lambda g: recoloured(g("u"), TO_DARK)),
    "h": ("h: pt Trabalho's h in the dark label colour", lambda g: recoloured(g("h"), TO_DARK)),
    "k": ("k: en work's k in the dark label colour", lambda g: recoloured(g("k"), TO_DARK)),
    "a": ("a: pt Trabalho's a in the dark label colour", lambda g: recoloured(g("a"), TO_DARK)),
}, derive=False)

LABELS_ROOM = ((203, 83, 233, 94), (245, 83, 269, 94))


def labels(right: str, centre: float) -> Option:
    return Option(f"töö / {right}", over={"lines": ((91, 213), (90, centre))})


LAMP_LABELS = Recipe(
    "Minigames/jojacorps@182,38,87,70",
    TextArea("e2-lamp-labels", JOJA, (203, 83, 269, 93), 91, "töö / paus", LABEL_LETTERS, spacing=1, space=3,
             lines=((91, 213), (90, 256)), context=(180, 78, 272, 96)),
    [labels("paus", 256)],
    room=LABELS_ROOM, review=Review(approved="töö / paus", revised="owner chose paus"),
    note="The lamp labels of the wall panel (its slogan is the next row): work -> töö (white), rest -> puhkus "
         "(dark). The dark label has 24 px between the red lamp and the panel's edge.")

# the green lamp on and off, with the first letter of "work" cut off by the plate's edge: now töö's t
LAMP_TILES = Recipe(
    "Minigames/jojacorps@426,582,32,14",
    TextArea("e2-lamp-tiles", JOJA, (437, 584, 440, 593), 591, "t", LABEL_LETTERS, left=437, copies=((18, 0),),
             context=(424, 580, 462, 597)),
    [Option("t", note="the first letter of töö, as the wall label (the plate cuts the rest off)")],
    room=((437, 584, 440, 593), (455, 584, 458, 593)))


# --- the desktop: folder label TMP and the taskbar tab NOTE (tiny pixel capitals) -------------------------------
TMP_INK = (77, 112, 109, 255)
TMP_SRC = Src(JOJA, "en", (236, 255, 254, 261), "TMP", 259, plain=True, inks=(TMP_INK,))
TMP_LETTERS = Alphabet([TMP_SRC], build={
    # A: T's bar over the sides of P's bowl, twice; U: the sides of P's bowl over T's bar
    "A": ("A: T's top bar and the open row of P's bowl, stacked",
          lambda g: union((part(g("T"), rows=(-3, -2)), 0, 0), (part(g("P"), rows=(-2, -1)), 0, 0),
                          (part(g("T"), rows=(-3, -2)), 0, 2), (part(g("P"), rows=(-2, -1)), 0, 2))),
    "U": ("U: the open row of P's bowl three times over T's top bar",
          lambda g: union((part(g("P"), rows=(-2, -1)), 0, -1), (part(g("P"), rows=(-2, -1)), 0, 0),
                          (part(g("P"), rows=(-2, -1)), 0, 1), (part(g("T"), rows=(-3, -2)), 0, 3))),
    # J: U with the top of its left stem cut off (the owner's hint)
    "J": ("J: the built U without the top two pixels of its left stem", lambda g: _j(g)),
}, derive=False)


def _j(g) -> Letter:
    u = g("U")
    top = u.glyph.top
    return Letter(Glyph({p: c for p, c in u.glyph.px.items() if not (p[0] == 0 and p[1] < top + 2)}), u.src)
TMP = Recipe(
    "Minigames/jojacorps@238,256,16,5",
    TextArea("e2-tmp", JOJA, (236, 255, 256, 261), 259, "AJUT", TMP_LETTERS, spacing=1, centre=245,
             context=(230, 250, 262, 264)),
    [Option("AJUT", note="short for ajutine (temporary)"), Option("keep TMP")],
    room=((236, 255, 256, 261),),
    review=Review(approved="AJUT", revised="J built by cutting the built U, as the owner said: AJUT fits"),
    note="A 3x4 pixel font with only T, M and P in the art (ru-RU's label is a taller font); A and U are put "
         "together from rows of T and P.")

NOTE_TAB_INK = (104, 104, 104, 255)
def _tab_m(g) -> Letter:
    m = g("M")  # TMP's 4-row M: its top three rows make a 3-row M
    return Letter(Glyph({(x, y + 1): NOTE_TAB_INK for (x, y) in m.glyph.px if y < 0}), m.src)


NOTE_TAB_LETTERS = Alphabet([Src(JOJA, "en", (119, 266, 140, 270), "NOTE", 269, plain=True, inks=(NOTE_TAB_INK,)),
                             Cols("M", TMP_SRC, 243, 248)],
                            build={"M": ("M: the top three rows of the TMP folder label's M, in the tab's grey",
                                         _tab_m)},
                            derive=True)
NOTE_TAB = Recipe(
    "Minigames/jojacorps@121,266,30,5",
    TextArea("e2-note-tab", JOJA, (119, 266, 140, 270), 269, "MÄRGE", NOTE_TAB_LETTERS, spacing=1, left=120,
             context=(112, 262, 156, 274)),
    [Option("MEMO", note="memo: a short note (M from the TMP label's M, its top three rows)"),
     Option("MÄRGE", note="Ä, R and G are drawn by no variant of this 3-row font: red boxes"),
     Option("keep NOTE")],
    review=Review(approved="MEMO", revised="MEMO: a word this tab can set (M from the TMP label)"),
    room=((120, 266, 140, 270),),
    note="A 3-row pixel font: the art has N, O, T, E only (ru-RU's Блокнот adds Cyrillic letters, none of M Ä R G).")


# --- Xbox profile button: SWITCH PROFILE on the wooden sign, normal and (58 rows lower) hover ---------------------
PROFILE = ((206, 82, 82, 255), (219, 128, 83, 255))
PROFILE_HOVER = ((239, 115, 115, 255), (255, 168, 123, 255))
TO_HOVER = dict(zip(PROFILE, PROFILE_HOVER))


def xb(lang: str, word: str, rows: tuple[int, int], base: int) -> Src:
    return Src(XB1, lang, (8, rows[0], 64, rows[1]), word, base, plain=True, inks=PROFILE)


XB_L1, XB_L2 = (196, 210), (211, 225)
XB_COLS = [
    Cols("S", xb("en", "SWITCH", XB_L1, 208), 8, 17), Cols("W", xb("en", "SWITCH", XB_L1, 208), 18, 29),
    Cols("I", xb("en", "SWITCH", XB_L1, 208), 32, 34), Cols("T", xb("en", "SWITCH", XB_L1, 208), 36, 42),
    Cols("C", xb("en", "SWITCH", XB_L1, 208), 44, 52), Cols("H", xb("en", "SWITCH", XB_L1, 208), 54, 63),
    Cols("P", xb("en", "PROFILE", XB_L2, 223), 9, 15), Cols("R", xb("en", "PROFILE", XB_L2, 223), 17, 25),
    Cols("O", xb("en", "PROFILE", XB_L2, 223), 27, 35), Cols("F", xb("en", "PROFILE", XB_L2, 223), 37, 44),
    Cols("L", xb("en", "PROFILE", XB_L2, 223), 50, 56), Cols("E", xb("en", "PROFILE", XB_L2, 223), 57, 63),
    Cols("V", xb("hu-HU", "VÁLTÁSA", (211, 227), 225), 8, 17),
    Cols("A", xb("fr-FR", "CHANGER", XB_L1, 208), 24, 31),
]
# the hover sign: the same letters in its lighter colours, written in lowercase in the option texts
XB_LETTERS = Alphabet(XB_COLS, build={
    c.lower(): (f"{c.lower()}: {c} in the hover colours", lambda g, c=c: recoloured(g(c), TO_HOVER))
    for c in "VAHETPROFIL"}, derive=False)
XB_ROOM = ((8, 196, 65, 225), (8, 254, 65, 283))


def xb_lines(c1: float = 35.5, c2: float = 35.5):
    return ((208, c1), (223, c2), (266, c1), (281, c2))


XB = Recipe(
    "Minigames/Xb1ProfileButton@0,187,74,116",
    TextArea("e2-xb1", XB1, (8, 196, 65, 283), 208, "", XB_LETTERS, spacing=2, space=5, lines=xb_lines(),
             context=(0, 187, 74, 290)),
    [Option("VAHETA / PROFIILI / vaheta / profiili",
            note="lower case = the same letters on the hover sign below, in its lighter colours")],
    room=XB_ROOM,
    note="Letters from en SWITCH PROFILE, V from hu VÁLTÁSA, A from fr CHANGER.")


# --- the lit wall slogans -----------------------------------------------------------------------------------------
WALL_MARK = (255, 255, 255, 255)   # a letter pixel that brightens the wall (LitArea.lit)


@dataclass(frozen=True)
class Lit:
    """A word in a lit slogan: its letters are the pixels of ``box`` (in variant ``lang``) at least ``thr`` brighter
    (channel ``ch``) than the median of their 7x7 neighbourhood; ``skip_blue``: not the bluish wordmark;
    ``splits``: extra absolute x where touching letters are cut apart."""
    lang: str
    box: tuple
    word: str
    base: int
    ch: int = 0
    thr: int = 8
    skip_blue: bool = True
    splits: tuple = ()
    max0: int = 999  # at most this much brighter in red (the panel's wordmark is brighter than its slogan)
    asset: str = JOJA


def lit_pixels(content: it.Content, w: Lit) -> set:
    im = content.image(w.asset, w.lang).load()
    x0, y0, x1, y1 = w.box
    out = set()
    for y in range(y0, y1):
        for x in range(x0, x1):
            win = [im[a, b] for a in range(x - 3, x + 4) for b in range(y - 3, y + 4)]
            m = [median(p[i] for p in win) for i in range(3)]
            d = [im[x, y][i] - m[i] for i in range(3)]
            if d[w.ch] >= w.thr and d[0] <= w.max0 and not (w.skip_blue and d[2] - d[0] > 4):
                out.add((x, y))
    return out


@dataclass(frozen=True)
class Mark:
    """The wordmark as drawn in English: the pixels of ``box`` that the clean base changed, kept as their exact
    brightening (alpha 254), up to column ``last`` (to leave its full stop out)."""
    token: str
    box: tuple
    base: int
    last: int


class LitAlphabet(Alphabet):
    """Letters of the lit slogans: ``Lit`` words cut into masks (WALL_MARK pixels) and ``Mark`` wordmark tokens."""

    def __init__(self, words, marks=(), build=None):
        super().__init__([], build, derive=True)
        self.lit_words, self.marks = list(words), list(marks)

    def _cut(self, cut: it.Cutter):
        memo = self._cache.setdefault(id(cut), {})
        if "\0cut" in memo:
            return memo["\0cut"]
        got: dict = {}
        for w in self.lit_words:
            px = {(x - w.box[0], y - w.base): WALL_MARK for x, y in lit_pixels(cut.content, w)}
            gs = segment(px, tuple(s - w.box[0] for s in w.splits))
            want = [c for c in w.word if not c.isspace()]
            if len(gs) != len(want):
                raise TextureError(f"{w.lang} {w.word!r}: {len(gs)} glyphs {[g.w for g in gs]} for {len(want)}")
            for ch, g in zip(want, gs):
                got.setdefault(ch, (Letter(g, None), f"{w.lang} {w.word}"))
        en = cut.content.image(JOJA, "en").load()
        cl = image_clean.clean_sheet(cut.content, JOJA).load()
        for m in self.marks:
            x0, y0, x1, y1 = m.box
            px = {(x - x0, y - m.base): tuple(en[x, y][i] - cl[x, y][i] for i in range(3)) + (254,)
                  for y in range(y0, y1) for x in range(x0, min(x1, m.last + 1)) if en[x, y] != cl[x, y]}
            got[m.token] = (Letter(Glyph(px), None), "the Joja wordmark as drawn (a brand: kept)")
        memo["\0cut"] = got
        return got


@dataclass
class LitArea(TextArea):
    """A TextArea whose WALL_MARK pixels brighten the wall: by ``lit`` (an RGB tuple), or with "wall" by the
    English slogans' own amount (22-24 grey levels, a little less where the wall is lighter); pixels with alpha 254
    add their own RGB; other pixels are painted as they are."""
    lit: object = "wall"


def _lit(bg: tuple, lit) -> tuple:
    if lit == "wall":
        d = max(20, min(25, round(24 - (bg[0] - 72) / 8)))
        return (d, d, d)
    return lit


def _draw_lit(area: "LitArea", cut, word=None, img=None, strict=True):
    """image_text.render, with the letters brightening the wall instead of being painted (image_e2.draw)."""
    base = (img if img is not None else image_clean.clean_sheet(cut.content, area.asset)).copy()
    plain = TextArea(**{f.name: getattr(area, f.name) for f in fields(TextArea)})
    canvas = Image.new("RGBA", base.size, (0, 0, 0, 0))
    drawn = it.render(cut, replace(plain, on_clean=True), word, canvas, strict)
    d, b = drawn.load(), base.load()
    x0, y0, x1, y1 = area.box
    for y in range(max(0, y0 - 20), min(base.height, y1 + 20)):
        for x in range(max(0, x0 - 60), min(base.width, x1 + 60)):
            c = d[x, y]
            if c[3] == 0:
                continue
            bg = b[x, y]
            if c == WALL_MARK or c[3] == 254:
                add = _lit(bg, area.lit) if c == WALL_MARK else c[:3]
                b[x, y] = tuple(max(0, min(255, bg[i] + add[i])) for i in range(3)) + (bg[3],)
            else:
                b[x, y] = c
    return base


LitArea.draw = _draw_lit

# The big slogans on the office wall: one pixel font (caps 9 rows, x-height 7).
WALL_WORDS = [
    Lit("en", (270, 609, 312, 621), "Smile.", 619),
    Lit("en", (300, 626, 372, 640), "You're with", 637, splits=(311,)),
    Lit("en", (800, 616, 904, 631), "Life's better with", 628, splits=(820, 853, 858)),
    Lit("es-ES", (775, 615, 965, 633), "La vida es mejor con", 628, splits=(867,)),
    Lit("pt-BR", (775, 615, 965, 633), "A vida é melhor com", 628),
    Lit("hu-HU", (262, 608, 400, 625), "Mosolyogj.", 619),
    Lit("ru-RU", (775, 615, 965, 633), "Живи ярче с", 628),
]
WALL_MARKS = [Mark("Ｊ", (370, 626, 412, 646), 637, 411), Mark("ｊ", (370, 626, 412, 646), 637, 400)]


def _O(g) -> Letter:
    return g("o")


def _n(g) -> Letter:
    # hu's M: stems in columns 0 and 8, its left diagonal runs from the top of column 1 to the foot of column 4
    m = g("M")
    return union((part(m, cols=(0, 5)), 0, 0), (part(m, cols=(8, 9)), -3, 0))


def _wall_px(g, base: str, pts) -> Letter:
    ink = next(iter(g(base).glyph.px.values()))
    return Letter(Glyph({p: ink for p in pts}), g(base).src)


def _wall_E(g) -> Letter:  # en L with a top bar as long as its foot and a shorter middle bar
    return union((g("L"), 0, 0), (_wall_px(g, "L", [(x, -8) for x in range(1, 5)] + [(x, -4) for x in range(1, 4)]),
                                  0, 0))


def _wall_k(g) -> Letter:  # en h's stem, an arm up to the x-height and a leg down to the line
    h = g("h")
    return union((part(h, cols=(0, 1)), 0, 0),
                 (_wall_px(g, "h", [(4, -6), (3, -5), (2, -4), (1, -3), (2, -2), (3, -1), (4, 0)]), 0, 0))


WALL_LETTERS = LitAlphabet(WALL_WORDS, WALL_MARKS, build={
    "E": ("E: en L with a top bar and a middle bar", _wall_E),
    "k": ("k: en h's stem with an arm and a leg", _wall_k),
    "p": ("p: ru ярче's р (the same shape as a Latin p)", lambda g: g("р")),
    "N": ("N: hu Mosolyogj's M, its left stem and diagonal with its right stem moved in", _n),
})

SMILE = Recipe(
    "Minigames/jojacorps@267,609,191,36",
    LitArea("e2-smile", JOJA, (267, 609, 458, 645), 637, "", WALL_LETTERS, spacing=1, space=4,
            lines=((619, 291), (637, 356)), context=(262, 604, 462, 648)),
    [Option("Naerata. / Sa oled ｊga.", note="ｊ = the blue Joja wordmark without its full stop, then -ga."),
     Option("Naerata. / Sinuga on Ｊ", note="'Joja is with you': the wordmark (Ｊ) stays whole, full stop and all")],
    room=((267, 606, 458, 646),),
    note="Letters brighten the lit wall as the English ones do; the Joja wordmark is the English one, kept.")

LIFE = Recipe(
    "Minigames/jojacorps@779,617,187,18",
    LitArea("e2-life", JOJA, (779, 617, 966, 635), 628, "", WALL_LETTERS, spacing=1, space=4, centre=870,
            context=(775, 612, 970, 638)),
    [Option("ｊga on elu parem.", note="ｊ = the Joja wordmark without its full stop"),
     Option("Elu on parem. Ｊ", note="A: the JojaMart slogan 'Elu on parem. Joja.' (Ｊ = the whole wordmark)"),
     Option("Elu teeb paremaks Ｊ", note="B: 'Elu teeb paremaks Joja.' (Ｊ = the whole wordmark)")],
    room=((779, 612, 966, 640),),
    review=Review(ask="Office wall slogan: A 'Elu on parem. Joja.' or B 'Elu teeb paremaks Joja.' (the same pick as the "
                      "JojaMart sign and its closed notice), or the earlier 'Jojaga on elu parem.'?",
                  recommend="the same as the JojaMart pick, so the slogan reads the same everywhere"),
    note="Letters brighten the lit wall as the English ones do; the Joja wordmark is the English one, kept.")

# the panel's slogan under the wordmark (smaller x-height, tinted (4, 23, 54) brighter)
PANEL_WORDS = [
    Lit("en", (182, 68, 264, 78), "Join us. Thrive.", 76, ch=2, thr=20, skip_blue=False, max0=15, splits=(189, 218)),
]
def _panel_ink(g):
    return next(iter(g("T").glyph.px.values()))


def _panel_px(g, pts) -> Letter:
    ink = _panel_ink(g)
    return Letter(Glyph({p: ink for p in pts}), g("T").src)


def _clean(ch, rows=None, drop=()):
    """The cut letter without the pixels of the art above the slogan (row -8 over o, s and .) or a tail."""
    def f(g):
        px = {p: c for p, c in g(ch).glyph.px.items() if (rows is None or rows[0] <= p[1] <= rows[1]) and p not in drop}
        return Letter(Glyph(px), g(ch).src)
    return f


def _panel_L(g):  # T's stem with a foot as long as J's top bar
    return _panel_px(g, [(0, y) for y in range(-8, 1)] + [(x, 0) for x in range(1, 5)])


def _panel_t(g):  # i's stem, as tall as h's ascender is not: the i's height with a bar and a turned foot
    return _panel_px(g, [(1, y) for y in range(-6, 0)] + [(0, -4), (2, -4), (2, 0)])


def _panel_m(g):  # n with its arch repeated
    n = g("n")
    return union((n, 0, 0), (part(n, cols=(1, 5)), 4, 0))


def _panel_a(g):  # o's bowl with the right stem of u and its top row of e
    return _panel_px(g, [(1, -4), (2, -4), (3, -4), (4, -3), (1, -2), (2, -2), (3, -2), (4, -2), (0, -1), (4, -1),
                         (1, 0), (2, 0), (3, 0), (4, 0)])


def _panel_g(g):  # o's bowl, its right side carried down below the line and turned back (2 rows of descender)
    o = g("o")
    return union((o, 0, 0), _panel_px_t(g, [(4, 1), (4, 2), (3, 3), (2, 3), (1, 3), (0, 2)]))


def _panel_px_t(g, pts):
    return (_panel_px(g, pts), 0, 0)


def _panel_O_tilde(g):  # a capital O two rows shorter than T (7 rows), a 4-pixel tilde above a free row
    ring = [(1, -6), (2, -6), (3, -6), (1, 0), (2, 0), (3, 0)] + [(x, y) for x in (0, 4) for y in range(-5, 0)]
    return _panel_px(g, ring + [(0, -8), (1, -9), (2, -9), (3, -8), (4, -9)])  # a wave: down, up, down, up


PANEL_LETTERS = LitAlphabet(PANEL_WORDS, build={
    "o": ("en o without the art above it", _clean("o", rows=(-4, 0))),
    "s": ("en s without the art above it", _clean("s", rows=(-4, 0))),
    ".": ("en full stop without the art above it", lambda g: Letter(Glyph({(0, 0): _panel_ink(g)}), g("T").src)),
    "u": ("en u without its joining tail", _clean("u", drop=((5, 0),))),
    "L": ("T's stem with a foot as long as J's top bar", _panel_L),
    "t": ("i's stem with a bar and a turned foot", _panel_t),
    "m": ("en n with its arch repeated", _panel_m),
    "a": ("o's bowl with a stem, e's top row as its shoulder", _panel_a),
    "g": ("en o with its right side carried below the line", _panel_g),
    "Õ": ("an O 7 rows tall (2 shorter than T) with a 5-pixel tilde over a free row", _panel_O_tilde),
})
PANEL = Recipe(
    "Minigames/jojacorps@182,38,87,70",
    LitArea("e2-panel", JOJA, (182, 67, 269, 79), 76, "", PANEL_LETTERS, spacing=1, space=3, lit=(4, 23, 54),
            centre=225.5, context=(178, 34, 272, 96)),
    [Option("Liitu meiega. Õitse.",
            note="the game text's tagline (data/phrases.json joja-tagline), centred, word spaces 3 px: edge to edge",
            superseded="owner (2026-12-08): the agreed tagline is Liitu. Õitse., as on the other Joja images"),
     Option("Liitu. Õitse.", note="the owner's agreed tagline (data/phrases.json joja-tagline)",
            superseded="owner (2026-12-09): Liitu. and Õitse. on either side of the j (the option after this)"),
     Option("Liitu. Õitse.", {"space": 12, "centre": 219.5},
            note="owner (2026-12-09): Liitu. ends left of the j's tail and Õitse. starts right of it (the j is "
                 "x 212-221)")],
    room=((182, 66, 269, 81),),
    review=Review(revised="owner: the slogan is the agreed tagline Liitu. Õitse. (the lamp labels töö / paus stay)",
                  approved="Liitu. Õitse."),
    note="The slogan under the Joja wordmark (which stays); the lamp labels are the previous row. Letters are "
         "en's Join us. Thrive. with the art above it trimmed away; L, t, m, a, g and Õ are built in that hand.")

RECIPES = [PANEL, LAMP_LABELS, TMP, NOTE_TAB, LAMP_TILES, SMILE, LIFE, TERMINATED, XB]
