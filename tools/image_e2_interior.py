"""Phase E step 2 text recipes (tools/image_e2.py) for the interior sheets: townInterior, coopTiles, samshowtiles,
springobjects."""

from __future__ import annotations

from dataclasses import replace

from image_e2 import Alphabet, Cols, Option, Recipe, Review, without
from make_textures import Glyph
from image_text import Letter
from image_text import Src, TextArea, mirror, part, union
import image_areas_e
from image_clean_interior import GOAT_INKS, IRIDIUM_INKS, MILK_INKS, SALE_INK

TOWN_INTERIOR = "Maps/townInterior"

# --- the shop's three aisle boards FISH / MILK / MEAT: 3x5 capitals 1 px apart, one ink per board --------------
FISH_INK, MILK_INK, MEAT_INK = (89, 124, 220, 255), (31, 131, 139, 255), (155, 37, 26, 255)
FISH_LIT = (159, 208, 249, 255)  # FISH's lighter pixels


def board(word: str, box, base: int, inks, lang: str = "en") -> Src:
    return Src(TOWN_INTERIOR, lang, box, word, base, plain=True, inks=tuple(inks))


BOARDS = [board("FISH", (196, 950, 222, 955), 954, (FISH_INK, FISH_LIT)),
          board("MILK", (196, 966, 222, 971), 970, (MILK_INK,)),
          board("MEAT", (196, 982, 222, 987), 986, (MEAT_INK,)),
          board("POISSON", (194, 950, 224, 955), 954, (FISH_INK, FISH_LIT), "fr-FR")]


def board_alphabet(ink) -> Alphabet:
    return Alphabet(BOARDS, swap={c: ink for c in (FISH_INK, FISH_LIT, MILK_INK, MEAT_INK) if c != ink})


def board_recipe(region: str, box, base: int, ink, texts: list[str], centred: float | None = None) -> Recipe:
    """``centred``: the aisle word centred on the plate (owner, Images tab 2026-12-09: the first render sat right of
    the middle); it is a new option after the first and replaces it."""
    area = TextArea("e2-" + texts[0].lower(), TOWN_INTERIOR, box, base, texts[0], board_alphabet(ink), spacing=1,
                    context=(box[0] - 6, box[1] - 5, box[2] + 6, box[3] + 5))
    opts = [Option(t) for t in texts]
    if centred is not None:
        opts[0].superseded = "owner (2026-12-09): not centred, too far right"
        opts.append(Option(texts[0], {"centre": centred}, note="centred on the plate"))
    return Recipe(region, area, opts)


RECIPES_BOARDS = [
    board_recipe("Maps/townInterior@192,946,32,12", (198, 950, 219, 955), 954, FISH_INK, ["KALA"]),
    board_recipe("Maps/townInterior@193,962,31,12", (198, 966, 220, 971), 970, MILK_INK, ["PIIM"], centred=209),
    board_recipe("Maps/townInterior@194,978,29,12", (198, 982, 220, 987), 986, MEAT_INK, ["LIHA"], centred=208.5),
]


# --- the coop's FRESH EGGS plate ----------------------------------------------------------------------------------
COOP = "Maps/coopTiles"
EGG_INKS = ((186, 85, 48, 255), (206, 124, 66, 255))


def egg(lang: str, word: str, splits=()) -> Src:
    return Src(COOP, lang, (4, 308, 58, 317), word, 315, plain=True, inks=EGG_INKS, splits=splits)


def rows(*pieces):
    """A letter stacked from rows of others: (letter, first row, end row, dy)."""
    return union(*((part(lt, rows=(a, b)), 0, dy) for lt, a, b, dy in pieces))


# es-ES, de-DE and tr-TR set the plate's lettering 3 px wide (en and ru 4 px): VÄRSKED MUNAD only fits so.
EGGS_NARROW = Alphabet(
    [egg("es-ES", "HUEVOS FRESCOS", ()), egg("de-DE", "FRISCHE EIER"),
     Cols("A", egg("tr-TR", "TAZE YUMURTA"), 9, 12), Cols("M", egg("tr-TR", "TAZE YUMURTA"), 33, 38)],
    swap={EGG_INKS[1]: EGG_INKS[0]},  # tr-TR draws A and M partly in the lighter red: one ink, as es and de
    build={
        "K": ("es H's stems, es R's and C's rows for the arms", lambda g: rows(
            (g("H"), -6, -4, 0), (g("R"), -6, -5, 2), (g("C"), -3, -2, 0), (g("R"), -3, -2, 1), (g("H"), -1, 1, 0))),
        "D": ("es R's top and middle rows round es V's stems", lambda g: rows(
            (g("R"), -6, -5, 0), (g("V"), -5, 0, 0), (g("R"), -3, -2, 3))),
        "N": ("ru-RU И mirrored (4 px, as ru's)", lambda g: mirror(g("И"))),
        # es's own U ends in a point and reads as V next to its V: the stems of es V over es E's bottom bar
        "U": ("es V's stems over es E's bottom bar", lambda g: rows((g("V"), -6, 0, 0), (g("E"), 0, 1, 0))),
    })
EGGS_NARROW.words.append(Cols("И", egg("ru-RU", "СВЕЖИЕ ЯЙЦА"), 25, 29))

# en's own 4 px letters, with ru-RU's (also 4 px) and tr-TR's 4 px U and 5 px M
EGGS_WIDE = Alphabet(
    [egg("en", "FRESH EGGS", (10,)), egg("hu-HU", "FRISS TOJÁS", (10,)), Cols("A", egg("ru-RU", "СВЕЖИЕ ЯЙЦА"), 54, 58),
     Cols("И", egg("ru-RU", "СВЕЖИЕ ЯЙЦА"), 25, 29), Cols("U", egg("tr-TR", "TAZE YUMURTA"), 28, 32),
     Cols("M", egg("tr-TR", "TAZE YUMURTA"), 33, 38)],
    build={
        "N": ("ru-RU И mirrored", lambda g: mirror(g("И"))),
        "D": ("hu O with its right corners cut (as en's R and S bowls)",
              lambda g: without(g("O"), [(3, -6), (3, 0)])),
    },
    swap={EGG_INKS[1]: EGG_INKS[0]})


# --- THE PIT board (samshowtiles): block capitals, 3 px strokes (blue edge, two pink), dark gaps between strokes;
# es-ES's second line HOYO is set at en's size (5 rows), so its H and O are the pieces
SAM = "Maps/samshowtiles"
PIT_INKS = ((63, 76, 51, 255), (255, 159, 201, 255), (102, 75, 198, 255))
PIT_ES = Src(SAM, "es-ES", (67, 173, 93, 178), "HOYO", 177, plain=True, inks=PIT_INKS)


def _k(g):
    h = g("H")  # boo#boo over 5 rows, its bar on row -2
    arm = part(h, cols=(0, 6))
    return union((part(h, rows=(-4, -3)), 0, 0), (part(arm, rows=(-3, -2)), 0, 0), (part(arm, rows=(-2, -1)), 0, 0),
                 (part(arm, rows=(-1, 0)), 0, 0), (part(h, rows=(0, 1)), 0, 0))


PIT = Alphabet(
    [Cols("H", PIT_ES, 67, 74), Cols("O", PIT_ES, 74, 80)],
    build={
        "A": ("es H with its bar on top as well (block A)", lambda g: union(
            (part(g("H"), rows=(-3, 1)), 0, 0), (part(g("H"), rows=(-2, -1)), 0, -2))),
        "U": ("es O open at the top (its second row on top)", lambda g: union(
            (part(g("O"), rows=(-3, 1)), 0, 0), (part(g("O"), rows=(-3, -2)), 0, -1))),
        "K": ("es H's stems with a short middle bar: the right stem cut back on the middle rows", _k),
    }, derive=False)


# --- FOR SALE on the shop wall: 3x5 purple capitals (corner pixels lighter), 1 px apart --------------------------
SALE_INKS = ((137, 117, 185, 255), (151, 146, 201, 255))
FLU_INK = (36, 11, 32, 255)  # the clinic poster's 3x5 capitals (image_areas_e.flu_letter): the same pixel font


def sale(lang: str, word: str) -> Src:
    return Src(TOWN_INTERIOR, lang, (369, 504, 399, 509), word, 508, plain=True, inks=SALE_INKS)


SALE = Alphabet(
    [sale("en", "FOR SALE"), Src(TOWN_INTERIOR, "fr-FR", (145, 435, 157, 440), "MAL", 439, plain=True,
                                 inks=(FLU_INK,))],
    build={"M": ("fr-FR MAL's M (its bottom row is hidden by the poster's picture: its stems run one row on)",
                 lambda g: union((g("M"), 0, 0), (part(g("M"), rows=(-1, 0)), 0, 1))),
           "U": ("en O with its top row opened (its second row on top)",
                 lambda g: union((part(g("O"), rows=(-3, 1)), 0, 0), (part(g("O"), rows=(-3, -2)), 0, -1)))},
    swap={FLU_INK: SALE_INKS[0]})


# --- COAL on the bin's plank: 3x4 dark capitals 1 px apart (en, de and tr draw the same) -------------------------
COAL_INK = (76, 21, 47, 255)
COAL = Alphabet(
    [Src(TOWN_INTERIOR, "en", (294, 776, 309, 780), "COAL", 779, plain=True, inks=(COAL_INK,))],
    build={
        "S": ("en C's top and bottom bars, its stem row and that row mirrored (a 4-row S)",
              lambda g: union((part(g("C"), rows=(-3, -1)), 0, 0), (part(g("C"), rows=(0, 1)), 0, 0),
                              (mirror(part(g("C"), rows=(-2, -1))), 0, 0))),
        "U": ("en O with its top row opened", lambda g: union(
            (part(g("O"), rows=(-2, 1)), 0, 0), (part(g("O"), rows=(-2, -1)), 0, -1))),
    })


# --- BULLETIN plate: small dark capitals, B and E 5 rows, the others 4, 1 px apart --------------------------------
BULL_INKS = ((65, 52, 61, 255), (48, 38, 45, 255))


def _d_from_b(g):
    b = g("B")  # 111 / 1.1 / 11. / 1.1 / 111
    return union((without(b, [(2, -4), (2, 0), (1, -2)]), 0, 0), (part(b, rows=(-3, -2)), 0, 1))


BULLETIN = Alphabet(
    [Src(TOWN_INTERIOR, "en", (106, 865, 135, 870), "BULLETIN", 869, plain=True, inks=BULL_INKS),
     Src(TOWN_INTERIOR, "it-IT", (106, 865, 135, 870), "BACHECA", 869, plain=True, inks=BULL_INKS)],
    build={"D": ("en B without its middle bar and right corners", _d_from_b)})


# --- FRESH 'n CHEAP banner: teal 2 px strokes, 9 rows, the letters bobbing a row up or down ---------------------
CHEAP_INK = (0, 157, 160, 255)


CHEAP_WORDS = {"en": "FRESH 'n CHEAP", "hu-HU": "FRISS ÉS OLCSÓ", "tr-TR": "TAZE & UCUZ"}


def cheap(lang: str, x0: int, x1: int) -> Src:
    return Src(TOWN_INTERIOR, lang, (x0, 1009, x1, 1021), CHEAP_WORDS[lang], 1019, plain=True, inks=(CHEAP_INK,))


def _shifted(letter: Letter, moves: dict) -> Letter:
    """Rows of a letter moved sideways: row -> dx (other rows stay)."""
    return Letter(Glyph({(x + moves.get(y, 0), y): c for (x, y), c in letter.glyph.px.items()}), letter.src)


def _v(g):
    u = g("U")  # tr U: ##...## stems, a ####### foot and a .#####. bottom row
    stems = part(u, rows=(-7, -2))
    left, right = part(stems, cols=(0, 2)), part(stems, cols=(5, 7))
    return union((left, 0, 0), (right, 0, 0), (part(left, rows=(-3, -2)), 1, 1), (part(right, rows=(-3, -2)), -1, 1),
                 (part(left, rows=(-3, -2)), 2, 2), (part(right, rows=(-3, -2)), -2, 2))


def _k(g):
    r = g("R")  # en R, italic: its stem and leg; the leg's 2 px stroke stepped up and right is the upper arm
    stem = part(r, cols=(0, 3))
    leg = part(r, cols=(3, 6), rows=(-3, 1))
    step = part(r, cols=(3, 5), rows=(-2, -1))
    arm = [(step, 0, -2), (step, 1, -3), (step, 1, -4), (step, 2, -5), (step, 2, -6)]
    return union((stem, 0, 0), (leg, 0, 0), *arm)


def _a_dots(g):
    a = g("A")
    dot = Letter(Glyph({(0, -10): CHEAP_INK, (1, -10): CHEAP_INK}), a.src)  # as wide as the strokes
    return union((a, 0, 0), (dot, 0, 0), (dot, a.glyph.w - 2, 0))


CHEAP = Alphabet(
    [Cols("F", cheap("en", 19, 24), 19, 24), Cols("R", cheap("en", 25, 31), 25, 31), Cols("E", cheap("en", 33, 38), 33, 38),
     Cols("S", cheap("en", 38, 44), 38, 44), Cols("H", cheap("en", 45, 52), 45, 52), Cols("C", cheap("en", 61, 67), 61, 67),
     Cols("A", cheap("en", 82, 87), 82, 87), Cols("P", cheap("en", 89, 94), 89, 94),
     Cols("O", cheap("hu-HU", 61, 68), 61, 68), Cols("L", cheap("hu-HU", 70, 74), 70, 74),
     Cols("Ó", cheap("hu-HU", 90, 95), 90, 95),
     Cols("T", cheap("tr-TR", 19, 25), 19, 25), Cols("Z", cheap("tr-TR", 33, 38), 33, 38),
     Cols("&", cheap("tr-TR", 51, 58), 51, 58), Cols("U", cheap("tr-TR", 62, 69), 62, 69)],
    build={
        "V": ("tr U's stems drawn together to a point instead of its foot", _v),
        "K": ("en R's stem and leg, the leg's stroke stepped up to the right as the upper arm", _k),
        "D": ("en E's stem with hu O's right side", lambda g: union((part(g("O"), cols=(2, 7)), 0, 0),
                                                                   (part(g("E"), cols=(0, 2)), 0, 0))),
        "J": ("hu L mirrored", lambda g: mirror(g("L"))),
        "Ä": ("en A with two dots of the strokes' 2 px, a row above it as hu Ó's accent", _a_dots),
    }, derive=False)


# --- Joja slogan panel: a tiny light-blue hand, x-height 4, capitals 6, 1 px apart ------------------------------
SLOGAN_INK = (104, 161, 226, 255)
SLOGAN_EN = Src(TOWN_INTERIOR, "en", (366, 1045, 418, 1053), "Join us. Thrive.", 1051, plain=True, inks=(SLOGAN_INK,))
SLOGAN_COLS = {"J": (368, 373), "o": (373, 377), "i": (377, 378), "n": (379, 382), "u": (384, 387), "s": (388, 390),
               ".": (391, 392), "T": (394, 397), "h": (398, 401), "r": (402, 404), "v": (407, 410), "e": (411, 414)}


def _flip(letter: Letter, axis: int) -> Letter:
    """Upside down around row ``axis`` (y -> axis - y)."""
    return Letter(Glyph({(x, axis - y): c for (x, y), c in letter.glyph.px.items()}), letter.src)


def _slogan_a(g):
    return union((part(g("o"), rows=(-3, -2)), 0, 0), (part(g("u"), rows=(-2, 1)), 0, 0))


def _slogan_o_cap(g):
    hook = part(g("J"), cols=(0, 4), rows=(-2, 1))  # 1..1 / 1..1 / .11.
    return union((hook, 0, 0), (_flip(hook, -5), 0, 0))


SLOGAN = Alphabet(
    [Cols(ch, SLOGAN_EN, a, b) for ch, (a, b) in SLOGAN_COLS.items()],
    build={
        "L": ("T's stem with a pixel of its bar as the foot", lambda g: union(
            (part(g("T"), cols=(1, 2)), -1, 0), (part(g("T"), cols=(2, 3), rows=(-5, -4)), -1, 5))),
        "t": ("h's stem crossed by a pixel of T's bar", lambda g: union(
            (part(g("h"), cols=(0, 1)), 0, 0), (part(g("T"), cols=(2, 3), rows=(-5, -4)), -1, 2))),
        "m": ("n with a second n arch", lambda g: union((g("n"), 0, 0), (part(g("n"), cols=(1, 3)), 2, 0))),
        "a": ("o's top row on u's lower rows", _slogan_a),
        "g": ("a (as above) with J's hook as the descender", lambda g: union(
            (_slogan_a(g), 0, 0), (part(g("J"), cols=(1, 4), rows=(-1, 1)), -1, 2))),
        "!": ("i upside down", lambda g: _flip(g("i"), -4)),
        "Õ": ("a capital O from J's hook and that hook upside down, with a tilde of four 1 px dots", lambda g: union(
            (_slogan_o_cap(g), 0, 0),
            (Letter(Glyph({(1, -8): SLOGAN_INK, (3, -8): SLOGAN_INK, (0, -7): SLOGAN_INK, (2, -7): SLOGAN_INK}),
                    g("J").src), 0, 0))),
    }, derive=False)


# --- ARCADE neon signs (three): ja-JP draws the unlit sign (the clean base) with lit tubes and their lilac halo -----
ARCADE_JA = Src(TOWN_INTERIOR, "ja-JP", (40, 689, 76, 701), "GAME", 700, plain=True, bg_at=(40, 692))


ARC_TUBE, ARC_LIT = (203, 199, 136, 255), (227, 254, 213, 255)  # ja's tube and its bright LED dots
ARC_HALO, ARC_HALO_LIT = (107, 84, 149, 255), (112, 95, 164, 255)  # the lilac halo, lighter beside a bright dot


def _led(strokes, src) -> Letter:
    """A neon letter from its tube pixels (cols 1.., rows -10..0) as ja paints GAME: tube colour with a bright dot
    every third pixel, a one-pixel halo round it (lighter beside a bright dot)."""
    px = {(x, y): ARC_LIT if (x + y) % 3 == 0 else ARC_TUBE for x, y in strokes}
    for (x, y), c in list(px.items()):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                q = (x + dx, y + dy)
                if q not in px and -11 <= q[1] <= 0:
                    px[q] = ARC_HALO
    for (x, y), c in list(px.items()):
        if c == ARC_LIT:
            for q in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if px.get(q) == ARC_HALO:
                    px[q] = ARC_HALO_LIT
    return Letter(Glyph(px), src)


def _arcade_n(g):
    # two tubes 4 px apart (as ja M's) and a diagonal stepping down from the top of the left one to the foot of the
    # right one, a third of the height per column
    stems = {(x, y) for x in (1, 5) for y in range(-10, 1)}
    diag = {(2, y) for y in range(-9, -6)} | {(3, y) for y in range(-6, -3)} | {(4, y) for y in range(-3, 0)}
    return _led(stems | diag, g("M").src)


def _arcade_u(g):
    # two tubes 4 px apart (as ja M's), joined by a foot rounded at both corners, as ja's G foot is
    tube = {(x, y) for x in (1, 5) for y in range(-10, 0)} | {(x, 0) for x in (2, 3, 4)}
    return _led(tube, g("A").src)


def _arcade_d(g):
    # ja's tube width (5 px as M), a straight stem, bars at top and foot and the right side rounded off by one
    # diagonal pixel at each corner, as ja's G and en's D are
    tube = ({(1, y) for y in range(-10, 1)} | {(x, y) for x in (2, 3) for y in (-10, 0)}
            | {(4, -9), (4, -1)} | {(5, y) for y in range(-8, -1)})
    return _led(tube, g("E").src)


def _arcade_a_dots(g):
    a = g("A")  # LED cells of 3 rows: drop one stem cell so two cells of dots fit inside the sign's 12 rows
    cell = part(a, cols=(0, 3), rows=(-3, 0))
    return union((part(a, rows=(-11, -5)), 0, 3), (part(a, rows=(-2, 1)), 0, 0),
                 (cell, 0, -8), (cell, 4, -8))


ARCADE = Alphabet(
    [Cols(ch, ARCADE_JA, a, b) for ch, (a, b) in {"G": (43, 50), "A": (50, 57), "M": (57, 64), "E": (64, 71)}.items()],
    build={"N": ("tubes as ja M's (5 px apart), a diagonal from top left to foot right, painted as ja's tubes",
                 _arcade_n),
           "U": ("ja's tube shape: two stems and a foot rounded at the corners", _arcade_u),
           "D": ("ja's tube shape: stem, bars and a right side rounded at the corners as ja G's", _arcade_d)})
def _drop_row(letter, y: int):
    """The letter one row shorter: row ``y`` (a straight stretch of every tube) taken out, the rows above moved down."""
    px = {(x, yy + (1 if yy < y else 0)): c for (x, yy), c in letter.glyph.px.items() if yy != y}
    return Letter(Glyph(px), letter.src)


def _arcade_dot(x: int, y: int) -> dict:
    """One bright LED pixel with its halo (a smaller umlaut dot than a whole tube cell)."""
    px = {(x + dx, y + dy): ARC_HALO_LIT if dx == 0 or dy == 0 else ARC_HALO for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    px[(x, y)] = ARC_LIT
    return px


def _short(fn):
    return lambda g: _drop_row(fn(g), -2)


def _arcade_a_dots_small(g):
    a = _drop_row(_drop_row(g("A"), -2), -3)  # two rows shorter than A: 9 rows, room for one-pixel dots above
    px = {**_arcade_dot(1, -10), **_arcade_dot(5, -10), **a.glyph.px}
    return Letter(Glyph(px), a.src)


# MÄNGUD with every letter one row shorter (10 rows) and Ä 9 rows under one-pixel dots: an even word
ARCADE_EVEN = Alphabet(ARCADE.words, build={
    "M": ("ja M one straight row shorter", _short(lambda g: g("M"))),
    "G": ("ja G one straight row shorter", _short(lambda g: g("G"))),
    "A": ("ja A one straight row shorter", _short(lambda g: g("A"))),
    "N": ("the built N one straight row shorter", _short(_arcade_n)),
    "U": ("the built U one straight row shorter", _short(_arcade_u)),
    "D": ("the built D one straight row shorter", _short(_arcade_d)),
    "Ä": ("ja A two straight rows shorter, one bright LED pixel with its halo for each dot", _arcade_a_dots_small)})
ARCADE_SHORT_Ä = Alphabet(ARCADE.words, build={**ARCADE.build, "Ä": (
    "ja A one LED cell shorter, two of its stem cells as dots", _arcade_a_dots)})




def _egg_n(g):
    """A 4 px N with a two-row diagonal from the top left to the bottom right (owner, 2026-12-09: ru-RU's И
    mirrored starts its diagonal in the last two rows, so the N read as two bars): stems, then ``##.#`` twice
    and ``#.##`` twice, in the lettering's ink."""
    ink = next(iter(g("U").glyph.px.values()))
    rows = ["#..#", "##.#", "##.#", "#.##", "#.##", "#..#", "#..#"]
    return Letter(Glyph({(x, y - 6): ink for y, r in enumerate(rows) for x, c in enumerate(r) if c == "#"}), None)


def _with_n(alphabet: Alphabet) -> Alphabet:
    """The alphabet with the new N (the older options keep rendering with the old one)."""
    return Alphabet(alphabet.words, {**alphabet.build, "N": ("a 4 px N, diagonal from the top left (see _egg_n)", _egg_n)},
                    derive=alphabet.derive, font=alphabet.font, swap=alphabet.swap)


EGGS_NARROW_N, EGGS_WIDE_N = _with_n(EGGS_NARROW), _with_n(EGGS_WIDE)
EGGS = TextArea("e2-eggs", COOP, (4, 307, 58, 317), 315, "VÄRSKED MUNAD", EGGS_NARROW, spacing=1, space=3,
                context=(0, 302, 62, 321))

# --- springobjects: the Large Milk pot's size letter (M for Milk -> P for piim) and the Movie Ticket's letter
# (T for Ticket -> P for pilet). Both P are pieces of the item's own letter, in its own per-column shading.
SPRING = "Maps/springobjects"
POT_INKS = ((152, 70, 0, 255), (169, 56, 56, 255), (211, 59, 59, 255), (158, 118, 50, 255))
POT_EN = Src(SPRING, "en", (294, 121, 299, 125), "M", 124, plain=True, inks=POT_INKS)


def _pot_p(g):
    m = g("M").glyph.px  # stems in cols 0 and 4, peaks in 1 and 3; dark red left, red middle, bright red right
    stem, mid = m[(0, -2)], m[(2, -2)]
    return Letter(Glyph({(0, -3): stem, (1, -3): m[(1, -3)], (2, -3): mid, (0, -2): stem, (3, -2): mid,
                         (0, -1): stem, (1, -1): mid, (2, -1): mid, (0, 0): stem}), g("M").src)


POT = Alphabet([POT_EN], build={"P": ("en M's left stem with a bowl in its middle and peak reds", _pot_p)},
               derive=False)

TICKET_INK = (105, 0, 0, 255)
TICKET_SHADE = (255, 180, 24, 255)  # en's orange under the T's bar ends and stem
TICKET_EN = Src(SPRING, "en", (277, 532, 283, 540), "T", 539, plain=True, inks=(TICKET_INK,))


def _ticket_p(g):
    t = g("T")  # a 6x2 bar over a 2 px stem in cols 2-3, 8 rows
    bar, stem = part(t, rows=(-7, -5)), part(t, cols=(2, 4), rows=(-5, 1))
    p = union((bar, 0, 0), (stem, -2, 0), (part(stem, rows=(-5, -3)), 2, 0), (bar, 0, 4))
    return _with_shade(p, TICKET_SHADE)


def _with_shade(letter, shade):
    """The letter with a one-pixel drop shade under every bottom edge, as en's T has (the clean base is plain)."""
    px = letter.glyph.px
    under = {(x, y + 1): shade for (x, y) in px if (x, y + 1) not in px}
    return Letter(Glyph({**under, **px}), letter.src)


TICKET = Alphabet([TICKET_EN], build={"P": ("en T's bar three times and its stem: a square bowl, en's orange shade under it", _ticket_p)},
                  derive=False)


# --- the clinic's FLU poster: no clean base, the phase E candidate (image_areas_e) clears its own letters ------
FLU = next(c for c in image_areas_e.CANDIDATES if c.region == "Maps/townInterior@145,434,12,6")
FLU_EN = Src(TOWN_INTERIOR, "en", (145, 435, 157, 440), "FLU", image_areas_e.FLU_BASE, plain=True, inks=(FLU_INK,))


def _flu_n(g):
    m = g("M")  # fr MAL's M (5 wide): its left half, the middle stroke carried down to the foot, 3 px as the hand
    return union((part(m, cols=(0, 3)), 0, 0), (part(m, cols=(2, 3), rows=(-2, -1)), 0, 1))


class _FluAlphabet(Alphabet):
    """The poster's mixed hand (en FLU, es TOS, ru НОС, fr MAL), as image_areas_e.flu_letter cuts it."""

    def _make(self, cut, ch, stack):
        if ch in "HOM":
            try:
                return image_areas_e.flu_letter(cut, ch), {"H": "ru-RU НОС", "O": "es-ES TOS", "M": "fr-FR MAL"}[ch]
            except Exception:  # noqa: BLE001
                return None
        return super()._make(cut, ch, stack)


NOHU = _FluAlphabet([FLU_EN], build={"N": ("fr M's left half, its middle stroke carried down to the foot",
                                           _flu_n)}, derive=False)


# A smaller hand for the poster (owner review 2026-12-08: "a smaller font so they fit better"): 3x4 capitals in
# the poster's ink on the paper rows only (435-438), so nothing runs onto the picture; Ö's dots on the paper's top
# row. Four 3 px letters fill the 12 px of paper only with no gap between them; I is one column, so GRIPP needs
# its two Ps 2 columns wide.
FLU_SMALL = {
    "N": ["##.", "#.#", "#.#", "#.#"], "O": [".#.", "#.#", "#.#", ".#."], "H": ["#.#", "###", "#.#", "#.#"],
    "U": ["#.#", "#.#", "#.#", "###"], "K": ["#.#", "##.", "#.#", "#.#"], "Ö": ["#.#", ".#.", "#.#", "#.#", ".#."],
    "A": [".#.", "#.#", "###", "#.#"], "G": [".##", "#..", "#.#", ".##"], "R": ["##.", "#.#", "##.", "#.#"],
    "I": ["#", "#", "#", "#"], "P": ["##", "##", "#.", "#."],
}


def flu_small(cut, ch: str) -> Letter:
    rows = FLU_SMALL[ch]
    h = len(rows)
    return Letter(Glyph({(x, y - h + 1): FLU_INK for y, row in enumerate(rows) for x, c in enumerate(row)
                         if c == "#"}), None)


FLU_NOTE = ("New clean base: the paper without letter pixels (owner review 2026-12-08). First the approved NOHU in "
            "the poster's own hand (U en, O es, H ru, N from fr's M), then the smaller 3x4 hand on the paper only.")
JOJA_TAGLINE = "owner (2026-12-08): the Joja tagline is Liitu. Õitse. everywhere (data/phrases.json joja-tagline)"

EGGS_SUP = "owner (2026-12-09): the letters one pixel lower, and the N's diagonal starts too low on the left"
COAL_SUP = "owner (2026-12-09): shift the text down a pixel, the umlaut of Ü reaches too high"

RECIPES = RECIPES_BOARDS + [
    Recipe(FLU.region, replace(FLU.area, word="NOHU", letters=NOHU),
           [Option("NOHU"), Option("NOHU", {"spacing": 1}),
            Option("NOHU", {"letters": flu_small, "base": 438}, note="smaller hand (3x4) on the paper only"),
            Option("KÖHA", {"letters": flu_small, "base": 438}, note="smaller hand (3x4)"),
            Option("GRIPP", {"letters": flu_small, "base": 438}, note="smaller hand (3x4), Ps 2 columns wide")],
           room=(FLU.area.box,), note=FLU_NOTE, decided="NOHU",
           review=Review(revised="new clean base, smaller-hand renders (owner review 2026-12-08)", approved="NOHU")),
    Recipe("Maps/springobjects@294,121,5,5",
           TextArea("e2-pot", SPRING, (294, 121, 299, 125), 124, "P", POT, centre=296.5,
                    context=(288, 112, 304, 128)),
           [Option("P")], room=((294, 121, 299, 125),), note="Large Milk: M(ilk) -> P(iim)"),
    Recipe("Maps/springobjects@276,531,8,10",
           TextArea("e2-ticket", SPRING, (277, 532, 283, 540), 539, "P", TICKET, centre=280,
                    context=(272, 528, 288, 544)),
           [Option("P")], room=((277, 532, 283, 541),),
           note="Movie Ticket: T(icket) -> P(ilet), on the ticket's plain yellow middle, with en's orange drop "
                "shade drawn under its bottom edges"),
    Recipe("Maps/coopTiles@0,305,61,15", EGGS,
           [Option("VÄRSKED MUNAD", note="es/de/tr's 3 px letters: in en's 4 px letters it is 63 px for 53",
                   superseded=EGGS_SUP),
            Option("MUNAD", {"letters": EGGS_WIDE}, note="en's 4 px letters", superseded=EGGS_SUP),
            Option("MUNAD", note="3 px letters", superseded=EGGS_SUP),
            Option("VÄRSKED MUNAD", {"base": 316, "letters": EGGS_NARROW_N},
                   note="one pixel lower; the N's diagonal starts at the top left"),
            Option("MUNAD", {"base": 316, "letters": EGGS_WIDE_N}, note="en's 4 px letters, one pixel lower, new N"),
            Option("MUNAD", {"base": 316, "letters": EGGS_NARROW_N}, note="3 px letters, one pixel lower, new N")],
           room=((4, 307, 58, 317),)),
    Recipe("Maps/samshowtiles@16,157,78,29",
           TextArea("e2-pit", SAM, (67, 164, 94, 178), 173, "AUK", PIT, spacing=0, centre=80.5,
                    context=(60, 155, 99, 184)),
           [Option("AUK"), Option("SÜGAVIK", note="7 block letters are about 45 px for the board's 27: no room, "
                                                  "and no S or G at this size in any variant")],
           note="One line of en's 5-row block letters (es-ES HOYO's size), centred on the board."),
    Recipe("Maps/townInterior@368,497,31,12",
           TextArea("e2-sale", TOWN_INTERIOR, (369, 502, 399, 509), 508, "MÜÜA", SALE, spacing=1,
                    context=(362, 492, 404, 512)),
           [Option("MÜÜA")],
           room=((369, 502, 399, 509),),
           note="M from the clinic poster's 3x5 capitals (fr-FR MAL), in the wall sign's purple"),
    Recipe("Maps/townInterior@288,770,32,14",
           TextArea("e2-coal", TOWN_INTERIOR, (290, 774, 310, 781), 779, "SÜSI", COAL, spacing=1,
                    centre=301.5, context=(284, 766, 324, 788)),
           [Option("SÜSI", superseded=COAL_SUP),
            Option("SÜSI", {"base": 780}, note="one pixel lower: the dots of Ü stay on the plank")],
           note="the coal lump right of the word stays"),
    Recipe("Maps/townInterior@97,864,50,11",
           TextArea("e2-bulletin", TOWN_INTERIOR, (105, 865, 139, 870), 869, "TEATED", BULLETIN, spacing=1,
                    context=(92, 859, 152, 878)),
           [Option("TEATED")]),
    Recipe("Maps/townInterior@10,1010,86,23",
           TextArea("e2-cheap", TOWN_INTERIOR, (8, 1006, 98, 1034), 1019, "VÄRSKE JA ODAV", CHEAP, spacing=2, space=5,
                    centre=56, moves=(((10, 1023, 96, 1033), 0, 0),), context=(4, 1002, 100, 1036)),
           [Option("VÄRSKE JA ODAV"), Option("VÄRSKE & ODAV"),
            Option("VÄRSKE & ODAV", {"spacing": 1}, note="letters 1 px apart instead of en's 2"),
            Option("VÄRSKE&ODAV", note="no spaces around the &"),
            Option("VÄRSKE&ODAV", {"spacing": 1}, note="no spaces, letters 1 px apart"),
            Option("VÄRSKE & ODAV", {"spacing": 1, "space": 3}, note="letters 1 px apart, narrower spaces"),
            Option("VÄRSKE & ODAV", {"spacing": 1, "space": 2}, note="letters 1 px apart, spaces of 2 px"),
            Option("ODAV JA HEA"), Option("ODAV")],
           room=((14, 1008, 95, 1021),),
           note="The aisle letters on the six tags below are put back as en draws them (they name the aisles). "
                "Smaller letters: fr-FR sets its text in a smaller hand and it-IT in narrow capitals, but each lacks "
                "several of V, Ä, K, O, D, so they would need building (a follow-up if none of these is liked).",
           review=Review(revised="tighter and & alternatives rendered (owner, round 3)",
                         ask="FRESH 'n CHEAP: which of the alternatives (VÄRSKE & ODAV tighter, VÄRSKE&ODAV, ODAV JA "
                             "HEA, ODAV)?",
                         recommend="VÄRSKE&ODAV with the letters 1 px apart: the only full text that fits (79 px of "
                                   "81). Its built V is close to U at this size; ODAV JA HEA if that bothers")),
    Recipe("Maps/townInterior@368,1042,48,13",
           TextArea("e2-slogan", TOWN_INTERIOR, (367, 1042, 417, 1055), 1051, "Liitu meiega. / Õitse.", SLOGAN,
                    spacing=1, space=3, lines=((1047, None), (1053, None)), context=(362, 1036, 422, 1060)),
           [Option("Liitu meiega. / Õitse.", superseded=JOJA_TAGLINE),
            Option("Liitu! Õitse!", {"lines": ()}, superseded=JOJA_TAGLINE),
            Option("Liitu meiega. Õitse.", {"lines": ()}, note="one line, as en", superseded=JOJA_TAGLINE),
            Option("Liitu. Õitse.", {"lines": ()}, note="the agreed tagline on one line, as en"),
            Option("Liitu. / Õitse.", note="the agreed tagline on two lines")],
           room=((367, 1042, 417, 1055),),
           note="en's letters only (no variant draws this hand at en's size); two lines as fr, it, tr and pt set it",
           review=Review(revised="owner (2026-12-08): the agreed Joja tagline Liitu. Õitse. everywhere (last two "
                                 "options)", ask="one line or two?")),
    Recipe("Maps/townInterior@17,672,158,32",
           TextArea("e2-arcade", TOWN_INTERIOR, (36, 689, 77, 701), 700, "MÄNGUD", ARCADE, spacing=0,
                    copies=((48, 0), (96, 0)), context=(17, 672, 175, 704)),
           [Option("MÄNGUD", {"spacing": -1, "letters": ARCADE_EVEN},
                   note="letters one row shorter, Ä one row shorter still under one-pixel dots (owner: smaller dots, "
                        "a taller Ä, an even word)"),
            Option("MÄNGUD", {"spacing": -1, "letters": ARCADE_SHORT_Ä},
                   note="before: Ä one LED cell shorter under whole-cell dots"),
            Option("MÄNGUD"), Option("keep ARCADE")],
           room=tuple((x0, 689, x0 + 41, 701) for x0 in (36, 84, 132)),
           note="three identical neon signs. Letters are ja-JP's GAME (the sign unlit, as the clean base); "
                "they fill the 12 rows inside the frame, so Ä's dots have no room",
           review=Review(revised="smaller Ä dots and a taller Ä, the other letters one row shorter so the word is "
                                 "even (owner, round 3); N and D drawn as ja's neon tubes (round 2)")),
]


# --- the shop's SALE tags: SALE -> ALE (owner review 2026-12-09: new clean bases) ---------------------------------
# 3x5 dark-blue capitals 1 px apart on the plate (x 169-182 of the first sign), ALE from en's own A, L and E. The
# first sign has a copy 64 px to the right. The old page E put ALE at the plate's left edge with a stray bar after
# it (the automatic cut), so it can't be matched pixel for pixel: these are drawn straight on the clean plate.
ALE_NOTE = ("ALE in en's SALE letters on the clean plate (9 px of letters on a 14 px plate, so it is centred "
            "either 3 px from the left and 2 from the right, or the other way round)")


def ale_recipe(region: str, x: int, y: int, copies=()) -> Recipe:
    box = (x, y, x + 14, y + 5)
    letters = Alphabet([Src(TOWN_INTERIOR, "en", box, "SALE", y + 4, plain=True, inks=(SALE_INK,))], derive=False)
    area = TextArea("e2-ale", TOWN_INTERIOR, box, y + 4, "ALE", letters, spacing=1, copies=copies,
                    context=(x - 11, y - 8, x + 25, y + 12))
    return Recipe(region, area, [Option("ALE", note="3 px free on the left, 2 on the right"),
                                 Option("ALE", {"centre": x + 6.5}, note="2 px free on the left, 3 on the right")],
                  room=(box,), note=ALE_NOTE)


RECIPES += [
    ale_recipe("Maps/townInterior@164,1047,24,8", 169, 1049, copies=((64, 0),)),
    ale_recipe("Maps/townInterior@196,1015,24,8", 201, 1017),
]


# --- the milk and goat-milk jugs: one letter each (owner review 2026-12-09: new clean bases) -----------------------
# Goat milk G -> K: tr-TR's K on both jugs (the large jug's K shares the stem column of en's G); Milk M -> P and
# Iridium Milk M -> P: a P drawn in each jug's own letter colours (no variant draws a P there).
GOAT_K = Alphabet([Src(SPRING, "tr-TR", (71, 295, 75, 300), "K", 299, plain=True, inks=GOAT_INKS)], derive=False)
GOAT_K_LARGE = Alphabet([Src(SPRING, "tr-TR", (103, 296, 109, 301), "K", 300, plain=True,
                             inks=(GOAT_INKS[0], GOAT_INKS[1], (130, 109, 96, 255)))], derive=False)


def hand_p(rows: list[str], colours: dict) -> "Alphabet":
    px = {(x, y - len(rows) + 1): colours[c] for y, r in enumerate(rows) for x, c in enumerate(r) if c != "."}
    return Alphabet([], build={"P": ("a P drawn in the jug's letter colours", lambda g: Letter(Glyph(px), None))},
                    derive=False)


MILK_P = hand_p(["aab.", "a..c", "abb.", "a..."], {"a": MILK_INKS[0], "b": MILK_INKS[1], "c": MILK_INKS[2]})
IRIDIUM_P = hand_p(["aaa.", "a..a", "aaa.", "c..."], {"a": IRIDIUM_INKS[0], "c": IRIDIUM_INKS[2]})
JUG_NOTE = "single-letter item: {} -> {}; alternative: keep {}"
RECIPES += [
    Recipe("Maps/springobjects@70,295,5,6",
           TextArea("e2-goat", SPRING, (71, 295, 75, 300), 299, "K", GOAT_K, centre=72.5, context=(64, 288, 80, 306)),
           [Option("K")], room=((71, 295, 75, 300),), note=JUG_NOTE.format("Goat Milk G(oat)", "K(itse)", "G")),
    Recipe("Maps/springobjects@103,295,5,6",
           TextArea("e2-goat-large", SPRING, (103, 296, 109, 301), 300, "K", GOAT_K_LARGE, centre=105,
                    context=(96, 288, 112, 306)),
           [Option("K")], room=((103, 296, 109, 301),), note=JUG_NOTE.format("Large Goat Milk G", "K", "G")),
    Recipe("Maps/springobjects@262,121,5,5",
           TextArea("e2-milk", SPRING, (262, 121, 267, 126), 124, "P", MILK_P, centre=264.5,
                    context=(256, 114, 272, 130)),
           [Option("P")], room=((262, 121, 267, 126),), note=JUG_NOTE.format("Milk M(ilk)", "P(iim)", "M")),
    Recipe("Maps/springobjects@181,536,7,6",
           TextArea("e2-iridium-milk", SPRING, (181, 537, 186, 541), 540, "P", IRIDIUM_P, centre=183.5,
                    context=(174, 530, 192, 546)),
           [Option("P")], room=((181, 537, 186, 541),), note=JUG_NOTE.format("Iridium Milk M", "P(iim)", "M")),
]
