"""Phase E step 2 text recipes (tools/image_e2.py) for the seasonal town, beach and outdoors map sheets (clean bases:
tools/image_clean_town.py).

Every sign sits at the same place on the four season sheets (and on each season's official variants), only its
colours change with the season. So the letters are cut from the season's own sheets, and the letter colours are
read from that season's English sheet when the alphabet is first used (``Seasonal``): one recipe function serves
the four regions of a sign.
"""

from __future__ import annotations

from collections.abc import Callable

from image_e2 import Alphabet, Cols, Option, Recipe, Review, accent, without  # noqa: F401
from image_text import Letter, Src, TextArea, part, union  # noqa: F401
from make_textures import Glyph

SEASONS = ("spring", "summer", "fall", "winter")


class Seasonal(Alphabet):
    """An alphabet whose sources depend on the season sheet's colours: ``words_fn(content)`` gives the words the
    first time the alphabet is used (the colours are read from the sheet then)."""

    def __init__(self, words_fn: Callable, **kw):
        super().__init__([], **kw)
        self.words_fn = words_fn

    def _cut(self, cut):
        if not self.words:
            self.words = list(self.words_fn(cut.content))
        return super()._cut(cut)


def colour(content, asset: str, xy) -> tuple:
    return content.image(asset, "en").getpixel(tuple(xy))


def inks_where(content, asset: str, lang: str, box, test) -> tuple:
    """The colours of the pixels in ``box`` of a variant that pass ``test`` (letters drawn in many shades)."""
    img = content.image(asset, lang)
    px = img.load()
    return tuple(sorted({px[x, y] for y in range(box[1], box[3]) for x in range(box[0], box[2]) if test(px[x, y])}))


def stroke(dark: dict, dk, tan) -> dict:
    """1 px dark strokes with the beach sign's tan shade: a tan pixel left of every dark run and under the
    bottom row (as on its H)."""
    px = {p: dk for p in dark}
    for (x, y) in dark:
        if (x - 1, y) not in dark:
            px.setdefault((x - 1, y), tan)
    bottom = max(y for _, y in dark)
    for (x, y) in dark:
        if y == bottom:
            px.setdefault((x, y + 1), tan)
            px.setdefault((x - 1, y + 1), tan)
    return px


# --- Willy's shop FISH -> KALA (Maps/<season>_beach) -------------------------------------------------------------
# Dark hand-drawn capitals with a tan shade on their left and under them, on the wooden oval plate. A and L from
# hu-HU (HAL). No variant has a K: it is the left stem of hu's H (1 px dark, tan on its left and below) with its
# two arms drawn in that stroke.


def beach_recipe(season: str) -> Recipe:
    asset = f"Maps/{season}_beach"

    def words(content):
        dk, tan = colour(content, asset, (48, 431)), colour(content, asset, (47, 431))
        return [Src(asset, "en", (44, 430, 69, 438), "FISH", 436, plain=True, inks=(dk, tan)),
                Src(asset, "hu-HU", (44, 430, 69, 438), "HAL", 436, plain=True, inks=(dk, tan))]

    def k(g):
        H = g("H")
        cs = sorted({c for c in H.glyph.px.values()}, key=lambda c: sum(c[:3]))
        dk, tan = cs[0], cs[-1]
        arm = {-6: 4, -5: 3, -4: 2, -3: 1, -2: 2, -1: 3, 0: 4}
        dark = {(1, y) for y in range(-6, 1)} | {(1 + d, y) for y, d in arm.items()}
        return Letter(Glyph(stroke(dark, dk, tan)), H.src)

    abc = Seasonal(words, build={"K": ("K: hu's H's left stem (1 px, tan shade left and below), its arms drawn "
                                       "in that stroke (no variant has a K)", k)})
    area = TextArea(f"e2-kala-{season}", asset, (44, 429, 69, 438), 436, "KALA", abc, spacing=1, centre=57,
                    context=(36, 423, 78, 443))
    region = f"Maps/{season}_beach@37,426,43,15"
    return Recipe(region, area, [Option("KALA")], room=((44, 429, 69, 438),),
                  note="the sign's lettering has no K anywhere: it is built (see the letter notes)",
                  review=Review(approved="KALA"))


# --- Bathhouse BATH -> SPAA (Maps/<season>_outdoorsTileSheet) ----------------------------------------------------
# 3x7 one-colour capitals 1 px apart on the pale panel right of the tub. A from en (BATH), S from fr-FR (BAINS),
# P: en's B with its lower bowl taken off (glyph_build).


def bath_recipe(season: str) -> Recipe:
    asset = f"Maps/{season}_outdoorsTileSheet"

    def words(content):
        ink = colour(content, asset, (72, 979))
        return [Src(asset, "en", (70, 978, 90, 987), "BATH", 985, plain=True, inks=(ink,)),
                Src(asset, "fr-FR", (70, 978, 91, 987), "BAINS", 985, plain=True, inks=(ink,))]

    area = TextArea(f"e2-spaa-{season}", asset, (70, 978, 90, 987), 985, "SPAA", Seasonal(words), spacing=1,
                    centre=79.5, context=(52, 975, 92, 996))
    return Recipe(f"Maps/{season}_outdoorsTileSheet@53,978,37,16", area,
                  [Option("SPAA"), Option("SPA", note="as pt-BR and es-ES")], room=((70, 978, 90, 987),),
                  review=Review(approved="SPAA"))


# --- DOG note by the trash cans -> KOER (Maps/<season>_town) -----------------------------------------------------
# Red hand-painted letters, 2-4 px wide, 5-6 rows, 1 px apart on the paper note (rows 45-51), in several reds
# (paint). The paper is 14 px wide inside (x 241-254). E from it-IT (CANE: 2 px wide, as es and it paint it), R
# from fr-FR (REX), O from en (DOG); K: en's D's stem with the right half of fr's X. KOER is then 14 px: it fits
# exactly (with fr's 3 px e it would be 15). PENI (a dog, colloquial) as a shorter choice: P from fr's R
# (glyph_build), N from it (CANE), I: it's N's left stem.

DOG_REGIONS = {"spring": "Maps/spring_town@226,30,30,24", "summer": "Maps/summer_town@240,41,16,13",
               "fall": "Maps/fall_town@240,41,16,13", "winter": "Maps/winter_town@240,41,16,13"}


def _red(c) -> bool:
    return c[3] == 255 and c[0] > 150 and c[1] < 60 and c[2] < 60


def dog_recipe(season: str) -> Recipe:
    asset = f"Maps/{season}_town"
    box = (241, 45, 255, 52)

    def words(content):
        def s(lang, word):
            return Src(asset, lang, box, word, 50, plain=True, inks=inks_where(content, asset, lang, box, _red))
        return [s("it-IT", "CANE"), s("fr-FR", "REX"), s("en", "DOG")]

    def k(g):
        D, X = g("D"), g("X")
        return union((part(D, cols=(0, 1)), 0, 0), (part(X, cols=(1, 3)), 0, 0))

    def i(g):
        return part(g("N"), cols=(0, 1))

    abc = Seasonal(words, build={"K": ("K: en's D's stem with the right half of fr's X", k),
                                 "I": ("I: it's N's left stem", i)})
    area = TextArea(f"e2-koer-{season}", asset, (241, 45, 255, 51), 50, "KOER", abc, spacing=1, centre=248,
                    context=(236, 39, 260, 56))
    room = ((241, 45, 255, 51),)
    return Recipe(DOG_REGIONS[season], area, [
        Option("KOER", note="the pack's text. 14 px: the whole width of the paper"),
        Option("KOER", base="without the dots and drips", note="the same, on the base without the dots and drips"),
    ], room=room, note="the red dots above and the paint running down stay on the main base (the PENI easter egg "
                       "is issue #71)",
        review=Review(approved="KOER"))


# --- Stardrop Saloon (Maps/<season>_town): two lit signs -----------------------------------------------------------
# Upper sign: hand-drawn 1 px capitals, 10 rows, 3-4 wide, 1 px apart, dark with mid-tone corner pixels on the glow;
# English has a 5-row THE between the two scroll flourishes and two 10-row lines. Three 10-row lines don't fit the
# sign's 29 rows, so the name goes on the two big lines: TÄHE- / PIISA (the small slot between the flourishes stays
# empty). S T A R D O P from en (STARDROP), E L from pt-BR (ESTELAR), H U from hu-HU; Ä: A with dots drawn in its
# stroke, I: the stem of T, hyphen: E's top bar at mid height (its middle bar is a single pixel).
# Lower sign: red 5-row capitals; S from en (SPIRITS), O D F from en (FOOD), K from tr-TR (İÇECEK), U from it-IT
# (LIQUORI); Ö: O with dots drawn in its stroke, J: it's U without the top of its left stem. The flourishes, the
# arrow, the wavy rule and the dots stay (rooms leave them out).

SALOON_REGIONS = {"fall": "Maps/fall_town@279,249,39,68", "spring": "Maps/spring_town@279,251,41,66",
                  "summer": "Maps/summer_town@280,252,40,64", "winter": "Maps/winter_town@280,249,40,66"}
GLOW_DARK = {"spring": 135, "summer": 135, "fall": 115, "winter": 135}
UPPER_ROOM = ((297, 257, 307, 264), (286, 264, 313, 286), (313, 264, 318, 276), (313, 283, 318, 286))
LOWER_ROOM = ((289, 293, 308, 300), (309, 293, 312, 300), (308, 293, 309, 297), (308, 298, 309, 300),
              (289, 303, 312, 310))


def saloon_recipes(season: str) -> list[Recipe]:
    asset = f"Maps/{season}_town"
    thr = GLOW_DARK[season]

    def dark(c) -> bool:
        return c[3] == 255 and (c[1] < thr or c[2] < 40)

    def s(content, lang, box, word, base):
        return Src(asset, lang, box, word, base, plain=True, inks=inks_where(content, asset, lang, box, dark))

    def upper(content):
        return [s(content, "en", (286, 264, 319, 274), "STARDROP", 273),
                s(content, "pt-BR", (286, 276, 312, 286), "ESTELAR", 285),
                s(content, "hu-HU", (286, 264, 308, 274), "HULLO", 273)]

    def lower(content):
        return [s(content, "en", (292, 295, 308, 300), "FOOD", 299),
                s(content, "en", (289, 304, 312, 310), "SPIRITS", 309),
                s(content, "tr-TR", (290, 303, 311, 309), "İÇECEK", 308),
                s(content, "it-IT", (289, 304, 313, 310), "LIQUORI", 309)]

    def j(g):
        U = g("U")
        top = U.glyph.top
        return without(U, [(0, y) for y in range(top, -1)])

    def hyphen(g):
        E = g("E")
        top = E.glyph.top
        return Letter(part(E, rows=(top, top + 1)).glyph.moved(-5 - top), E.src)

    up = TextArea(f"e2-saloon-up-{season}", asset, (286, 257, 318, 286), 273, "TÄHE- / PIISA",
                  Seasonal(upper, build={"-": ("hyphen: pt's E's top bar, at mid height", hyphen)}),
                  spacing=1, kern={("I", "I"): 1}, lines=((273, 303.5), (285, 302.5)), context=(281, 252, 322, 314))
    low = TextArea(f"e2-saloon-low-{season}", asset, (289, 293, 312, 310), 299, "SÖÖK / JOOK",
                   Seasonal(lower, build={"J": ("J: it's U without the top of its left stem", j)}),
                   spacing=1, lines=((299, 300.5), (309, 300.5)), context=(281, 252, 322, 314))
    def small_words(content):
        return [Cols(ch, s(content, "pt-BR", (286, 265, 312, 274), "FRUTA", 273), a, b)
                for ch, (a, b) in {"R": (295, 298), "U": (299, 302), "T": (303, 306), "A": (307, 310)}.items()] \
            + upper(content)

    def short(ch):  # en's/hu's 10-row letter without one row of each straight stretch, as pt draws FRUTA
        return lambda g: _drop_rows(g(ch), (-7, -1))

    def small_p(g):
        R = g("R")  # pt's 8-row R: its bowl (top four rows) on a plain stem
        return union((part(R, rows=(-7, -3)), 0, 0), (part(R, cols=(0, 1), rows=(-3, 1)), 0, 0))

    def small_k(g):
        R = g("R")  # pt's R with its top-right corner on the leg's side: stem, arm and leg, 3 px as R
        c = R.glyph.px[(1, -7)]
        return union((without(R, [(1, -7)]), 0, 0), (Letter(Glyph({(0, -7): c}), R.src), 2, 0))

    def small_h(g):
        U = g("U")  # pt's U: its stems open at the foot, its bottom bar as the cross bar
        return union((part(U, rows=(-7, 0)), 0, 0), (part(U, cols=(0, 1), rows=(-1, 0)), 0, 1),
                     (part(U, cols=(2, 3), rows=(-1, 0)), 0, 1), (part(U, rows=(0, 1)), 0, -4))

    def small_i(g):
        stem = part(g("T"), cols=(1, 2))
        return Letter(Glyph(stem.glyph.px), stem.src)  # Glyph() starts it at column 0

    small = Seasonal(small_words, build={
        **{ch: (f"en/hu {ch} two rows shorter (one off each straight stretch), as pt draws its 8-row FRUTA",
                short(ch)) for ch in "SDOEL"},
        "P": ("pt R's bowl on its plain stem", small_p),
        "H": ("pt U's stems, its bottom bar as the cross bar", small_h),
        "K": ("pt R with its top-right corner moved to the leg side", small_k),
        "I": ("pt T's stem", small_i)})
    up_small = TextArea(f"e2-saloon-up8-{season}", asset, (286, 257, 318, 286), 273, "TÄHEPIISA / KÕRTS", small,
                        spacing=1, lines=((273, 302), (285, 300)), context=(281, 252, 322, 314))
    region = SALOON_REGIONS[season]
    return [
        Recipe(region, up_small, [
            Option("TÄHEPIISA / KÕRTS",
                   note="8-row capitals (pt-BR's FRUTA line), as the variants set a long name; the English's "
                        "two big lines are 10 rows"),
            Option("TÄHE- / PIISA / KÕRTS", over={"lines": ((265, 302), (275, 302), (285, 300))},
                   note="three 8-row lines: 3 x 8 rows and the accents need more than the sign's 29 rows"),
            Option("TÄHE- / PIISA", over={"lines": ((272, 303), (283, 302))}, note="the 8-row letters, two lines"),
            Option("TÄHE- / PIISA", over={"letters": up.letters, "lines": up.lines, "kern": up.kern},
                   note="the earlier render: 10-row letters as the English's big lines"),
        ], room=UPPER_ROOM, note="upper sign (the lower sign is the next card)",
            review=Review(approved="TÄHEPIISA / KÕRTS")),
        Recipe(region, low, [Option("SÖÖK / JOOK")], room=LOWER_ROOM, note="lower sign",
               review=Review(approved="SÖÖK / JOOK")),
    ]


def _drop_rows(letter: Letter, rows) -> Letter:
    """The letter without the given rows (rows above each one move down a row): a shorter letter of the same
    stroke, made from a straight stretch, never scaled."""
    px = {}
    for (x, y), c in letter.glyph.px.items():
        if y in rows:
            continue
        px[(x, y + sum(1 for r in rows if y < r))] = c
    return Letter(Glyph(px), letter.src)


# --- Pierre's shop sign (Maps/<season>_town) ------------------------------------------------------------------------
# Orange script with a pale highlight and darker corner pixels on the board, under a row of confetti dots (kept). The
# letters touch, so each is cut by its columns from en's Pierre's (P i e r ' and s); P is cut with the rows above
# the others (its bowl), the rest below the confetti row. Every letter of Pierre and Pierre'i is en's own.
# Pierre'i pood is 13 letters for the 8 of Pierre's and needs p, o and d, which no variant draws: it does not fit.

PIERRE_REGIONS = {"fall": "Maps/fall_town@124,274,33,16", "spring": "Maps/spring_town@124,274,35,16",
                  "summer": "Maps/summer_town@124,274,36,16", "winter": "Maps/winter_town@124,274,35,16"}


def pierre_recipe(season: str) -> Recipe:
    asset = f"Maps/{season}_town"

    def words(content):
        inks = tuple(colour(content, asset, p) for p in ((127, 277), (128, 277), (126, 277)))
        tall = Src(asset, "en", (126, 277, 156, 287), "Pierre's", 286, plain=True, inks=inks)
        low = Src(asset, "en", (126, 279, 156, 287), "Pierre's", 286, plain=True, inks=inks)
        return [Cols("P", tall, 126, 134), Cols("i", low, 132, 133), Cols("e", low, 134, 138),
                Cols("r", low, 138, 141), Cols("'", low, 150, 151), Cols("s", low, 152, 156)]

    def p(g):
        P = g("P")
        # i's dot and stem in P's columns, and the confetti dot right of the bowl (kept on the base)
        return without(P, [(6, y) for y in range(-4, 1)] + [(7, -8)])

    abc = Seasonal(words, build={"P": ("P: en's P without the i that shares its columns", p)})
    area = TextArea(f"e2-pierre-{season}", asset, (126, 277, 156, 287), 286, "Pierre", abc, spacing=1,
                    kern={("P", "i"): -1, ("e", "r"): -1}, centre=141, context=(121, 271, 161, 292))
    return Recipe(PIERRE_REGIONS[season], area, [
        Option("Pierre'i", over={"left": 126},
               note="owner's choice. Pierre's (shop), as the English: same length, set where the English starts "
                    "(centred, the P's bowl would cover a confetti dot)"),
        Option("Pierre", note="the earlier first option"),
    ], review=Review(approved="Pierre'i"), room=((126, 276, 133, 287), (133, 276, 134, 278), (133, 279, 134, 287), (134, 276, 156, 287)),
        note="the confetti dots above the letters stay (also the one right of the P's bowl)")


# --- PELICAN TOWN boards (Maps/<season>_town) -----------------------------------------------------------------------
# Hand-drawn one-colour capitals (some with a small-letter look), 1 px apart. Every letter of PELIKANILINN is en's
# (P E L I A N) but K, which comes from hu-HU (PELIKÁN VÁROS), on both boards; it fits both at true size.


def pelican_recipe(season: str, small: bool) -> Recipe:
    asset = f"Maps/{season}_town"
    if small:
        box, base, ink_at, room, ctx = (129, 721, 182, 732), 729, (132, 723), (129, 722, 181, 732), (122, 716, 187, 737)
        region = "Maps/fall_town@127,721,55,12" if season == "fall" else f"Maps/{season}_town@128,721,54,11"
    else:
        box, base, ink_at, room, ctx = (324, 719, 372, 730), 726, (327, 721), (324, 719, 372, 730), (316, 712, 379, 737)
        region = "Maps/fall_town@319,715,58,19" if season == "fall" else f"Maps/{season}_town@319,715,57,19"

    def words(content):
        ink = colour(content, asset, ink_at)
        return [Src(asset, "en", box, "PELICANTOWN", base, plain=True, inks=(ink,)),
                Src(asset, "hu-HU", box, "PELIKÁNVÁROS", base, plain=True, inks=(ink,))]

    area = TextArea(f"e2-pelican-{'small' if small else 'big'}-{season}", asset, room, base, "PELIKANILINN",
                    Seasonal(words), spacing=1, centre=(room[0] + room[2]) / 2, context=ctx)
    return Recipe(region, area, [Option("PELIKANILINN")], room=(room,), review=Review(approved="PELIKANILINN"))


# --- Ticket tile T -> P (Maps/<season>_town@134,1113,5,5) ------------------------------------------------------------
# A 5x5 dark letter on the striped tile. P: tr-TR's B (4x5, the same dark) with its lower bowl taken off
# (glyph_build). The main base closes the pink frame where the English T crossed it; the alternative bases keep the
# gaps as en (5 px top, 1 px bottom: the T's bar and stem), tr-TR (4 px top and bottom) and ru-RU draw them. A P is
# wide at the top and a 1 px stem at the bottom, so en's gaps suit it.


def ticket_recipe(season: str) -> Recipe:
    asset = f"Maps/{season}_town"

    def words(content):
        ink = colour(content, asset, (134, 1113))
        return [Src(asset, "tr-TR", (133, 1113, 139, 1118), "B", 1117, plain=True, inks=(ink,))]

    area = TextArea(f"e2-ticket-{season}", asset, (133, 1113, 139, 1118), 1117, "P", Seasonal(words), spacing=1,
                    centre=136, context=(130, 1109, 143, 1121))
    return Recipe(f"Maps/{season}_town@134,1113,5,5", area, [
        Option("P", base="frame gap of en (5 px top, 1 px bottom)", note="on en's frame gaps (wide top, 1 px stem)"),
        Option("P", note="on the closed frame"),
        Option("P", base="frame gap of tr-TR (4 px top and bottom)", note="on tr-TR's frame gaps"),
    ], room=((133, 1113, 139, 1118),), note="alternative: keep T (no patch)", review=Review(approved="P"))


# --- the lit button with a T -> P (Maps/<season>_town, 4 seasons; owner review 2026-12-09: new clean bases) ---------
# 5x5 purple letters (their last row darker) on the white glow. P: tr-TR's B (that is what glyph_build.derive takes
# a P from) without its lower bowl; the sheets differ only in the winter palette, so the colours are read per season.
TILE_BOX = (198, 1129, 203, 1134)


def tile_recipe(season: str) -> Recipe:
    asset = f"Maps/{season}_town"

    def words(content):
        inks = (colour(content, asset, (200, 1130)), colour(content, asset, (200, 1133)))
        return [Src(asset, "tr-TR", TILE_BOX, "B", 1133, plain=True, inks=inks),
                Src(asset, "ru-RU", TILE_BOX, "K", 1133, plain=True, inks=inks)]

    area = TextArea(f"e2-tile-{season}", asset, TILE_BOX, 1133, "P", Seasonal(words), spacing=1,
                    context=(190, 1125, 210, 1138))
    return Recipe(f"Maps/{season}_town@197,1129,7,5", area, [Option("P")], room=(TILE_BOX,),
                  note="single-letter tile: T(...) -> P (meaning inferred); alternative: keep T")


# --- the bathhouse door sign: W (women) -> N (naised) --------------------------------------------------------------
BATH_TILE = "Maps/bathhouse_tiles"
BATH_BOX = (148, 213, 155, 217)
BATH_INK = (57, 43, 80, 255)
BATH_N = Alphabet([Src(BATH_TILE, "hu-HU", BATH_BOX, "N", 216, plain=True, inks=(BATH_INK,))], derive=False)


RECIPES: list = []
for _s in SEASONS:
    RECIPES += [beach_recipe(_s), bath_recipe(_s), dog_recipe(_s), *saloon_recipes(_s), pierre_recipe(_s),
                pelican_recipe(_s, False), pelican_recipe(_s, True), ticket_recipe(_s), tile_recipe(_s)]
RECIPES.append(Recipe(
    "Maps/bathhouse_tiles@146,211,11,12",
    TextArea("e2-bath-n", BATH_TILE, BATH_BOX, 216, "N", BATH_N, spacing=1, context=(142, 207, 160, 225)),
    [Option("N")], room=(BATH_BOX,), note="women's door: W -> N (naised); hu-HU's N is the same 5x4 hand"))
