"""Phase E step 2 text recipes (tools/image_e2.py) for the interior sheets: townInterior, coopTiles, samshowtiles,
springobjects."""

from __future__ import annotations

from image_e2 import Alphabet, Cols, Option, Recipe, without
from image_text import Src, TextArea, mirror, part, union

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


def board_recipe(region: str, box, base: int, ink, texts: list[str]) -> Recipe:
    area = TextArea("e2-" + texts[0].lower(), TOWN_INTERIOR, box, base, texts[0], board_alphabet(ink), spacing=1,
                    context=(box[0] - 6, box[1] - 5, box[2] + 6, box[3] + 5))
    return Recipe(region, area, [Option(t) for t in texts])


RECIPES_BOARDS = [
    board_recipe("Maps/townInterior@192,946,32,12", (198, 950, 219, 955), 954, FISH_INK, ["KALA"]),
    board_recipe("Maps/townInterior@193,962,31,12", (198, 966, 220, 971), 970, MILK_INK, ["PIIM"]),
    board_recipe("Maps/townInterior@194,978,29,12", (198, 982, 220, 987), 986, MEAT_INK, ["LIHA"]),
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


EGGS = TextArea("e2-eggs", COOP, (4, 307, 58, 317), 315, "VÄRSKED MUNAD", EGGS_NARROW, spacing=1, space=3,
                context=(0, 302, 62, 321))

RECIPES = RECIPES_BOARDS + [
    Recipe("Maps/coopTiles@0,305,61,15", EGGS,
           [Option("VÄRSKED MUNAD", note="es/de/tr's 3 px letters: in en's 4 px letters it is 63 px for 53"),
            Option("MUNAD", {"letters": EGGS_WIDE}, note="en's 4 px letters"),
            Option("MUNAD", note="3 px letters")],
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
           [Option("SÜSI")], note="the coal lump right of the word stays"),
    Recipe("Maps/townInterior@97,864,50,11",
           TextArea("e2-bulletin", TOWN_INTERIOR, (105, 865, 139, 870), 869, "TEATED", BULLETIN, spacing=1,
                    context=(92, 859, 152, 878)),
           [Option("TEATED")]),
]
