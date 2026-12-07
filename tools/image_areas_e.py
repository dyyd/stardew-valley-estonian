"""Phase E image text areas (notes/images.json): every area that is not shipped yet, from all earlier phases.

Phase E holds (a) the owner-decided texts that don't fit or lack letters (the ``NOT_FITTING`` of phases C and D)
and (b) every area the owner has not decided yet. Nothing here ships: ``CANDIDATES`` are hand recipes that the
review page (``tools/image_candidates.py E``) renders instead of the automatic candidates, each with the owner's
text (or the transcription's proposal) and shorter alternatives, every one marked whether it fits. Areas without
a recipe get automatic candidates (letters cut from the variants, a game font, or letters built in the area's
style: ``tools/glyph_build.py``).

``EXTRA_ALTERNATIVES`` adds shorter wordings for the decided texts that don't fit; the automatic renderer shows
them after the owner's text.
Coordinates are absolute pixels of the vanilla asset; boxes are (x0, y0, x1, y1) with exclusive ends.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import glyph_build as gb
from image_text import Cutter, Letter, Src, TextArea, part, union
from make_textures import Glyph, TextureError

# region ids (inventory) of the phase C and D areas that are decided but do not fit (see image_areas_c/_d)
DECIDED_NOT_FITTING = {
    "Maps/FishingDerbyTiles@69,134,54,33": "FORELLI- / VÕISTLUS",
    "Maps/townInterior@145,434,12,6": "KÖHA",
    "LooseSprites/Cursors@608,1730,32,28": "SEE PUHAS / SÜDA / PÄÄSTAB / MU!",
    "Minigames/jojacorps@509,743,82,25": "VALLANDATUD",
    "LooseSprites/Billboard@275,114,53,76": "KVALITEETSED / SEEMNED! / AINULT / PIERRE'IS",
    "LooseSprites/Movies@34,805,55,18": "Avastame meie / elurikast maailma",
    "LooseSprites/Movies@16,896,90,50": "SEE ULUB / VIHMA KÄES",
}

# shorter wordings shown after the owner's text (owner request 2026-12-07: 2-3 each, the owner chooses)
EXTRA_ALTERNATIVES = {
    "Maps/FishingDerbyTiles@69,134,54,33": ["FORELLI / PÜÜK", "FORELLI / VÕISTLUS", "KALA / VÕISTLUS"],
    "Maps/townInterior@145,434,12,6": ["GRIPP", "HAIGE", "keep FLU"],
    "LooseSprites/Cursors@608,1730,32,28": ["SEE PUHAS / SÜDA / HOIAB / MIND!", "PUHAS / SÜDA / PÄÄSTAB / MU!",
                                            "SÜDA / PÄÄSTAB / MU!"],
    "Minigames/jojacorps@509,743,82,25": ["VALLAS", "LAHTI", "VÄLJA"],
    "LooseSprites/Billboard@275,114,53,76": ["HEAD / SEEMNED! / AINULT / PIERRE'IS", "SEEMNED! / AINULT / PIERRE'IS",
                                             "PARIMAD / SEEMNED! / PIERRE'IS"],
    "LooseSprites/Movies@17,514,88,54": ["ZUZU / EKSPRESS", "ZUZU / RONG", "ZUZU / KIIRRONG"],
    "LooseSprites/Movies@34,805,55,18": ["Avastame / elurikast maailma", "Avastame / maailma", "Elurikas / maailm"],
    "LooseSprites/Movies@16,896,90,50": ["SEE ULUB / VIHMAS", "ULUB / VIHMAS", "VIHMA / ULG"],
}

JUNIMO_NOTE = "LooseSprites/JunimoNote"
TOWN_INTERIOR = "Maps/townInterior"


def need(table: dict, ch: str):
    if ch not in table:
        raise TextureError(f"no recipe for {ch!r}")
    return table[ch]


def styled(table_fn, learn: list[str]):
    """Letters from ``table_fn``; a letter it has no recipe for is drawn new in the style of the letters in
    ``learn`` (glyph_build: stroke, outline, colours measured from them). Returns the letters function and a dict
    the drawn letters are recorded in."""
    drawn: dict[str, str] = {}

    def f(cut: Cutter, ch: str) -> Letter:
        try:
            return table_fn(cut, ch)
        except TextureError:
            pass
        have = {c: table_fn(cut, c).glyph.px for c in learn}
        made = gb.accented(ch, have, {}, gb.Metrics.measure(have), gb.StyleModel.learn(list(have.values()))) \
            or gb.derive(ch, have)
        if made is not None:
            drawn[ch] = made[1]
            return Letter(Glyph(made[0]), None)
        px = gb.synth(ch, gb.Metrics.measure(have), gb.StyleModel.learn(list(have.values())))
        if not px:
            raise TextureError(f"no recipe for {ch!r}")
        drawn[ch] = f"{ch} drawn"
        return Letter(Glyph(px), None)
    return f, drawn


# --- Vault bundle PURCHASE -> OSTA (JunimoNote) ---------------------------------------------------------------
# Owner tip (2026-12-07): every letter comes from an official variant of the same button: O from it-IT (COMPRA),
# S and A from en (PURCHASE), T from tr-TR (SATIN AL). The letters touch through their outline and shadow, so
# they are cut at the ink's empty columns (by_ink) and set without a gap, as en sets them.

PURCHASE_BOX, PURCHASE_BASE = (519, 289, 579, 302), 300


def purchase_letter(cut: Cutter, ch: str) -> Letter:
    def s(lang, word):
        return Src(JUNIMO_NOTE, lang, PURCHASE_BOX, word, PURCHASE_BASE, by_ink=True)
    table = {
        "O": lambda: cut.letter(s("it-IT", "COMPRA"), "O"),
        "S": lambda: cut.letter(s("en", "PURCHASE"), "S"),
        "T": lambda: cut.letter(s("tr-TR", "SATIN AL"), "T"),
        "A": lambda: cut.letter(s("en", "PURCHASE"), "A"),
    }
    return need(table, ch)()


# --- Clinic poster FLU -> KÖHA (townInterior) -----------------------------------------------------------------
# 3x5 dark capitals, 1 px apart, on the 12 px of cream paper (x145-156), their bottom row over the picture. H is
# ru's Н (НОС), O es's (TOS), A fr's (MAL). K is ru's Н without the right half of its bar; Ö is es's O with two
# dots in the row above it (the paper's top row): the O's own corner pixels moved up a row.

FLU_BOX, FLU_BASE = (145, 434, 157, 440), 439
FLU_INK = (36, 11, 32, 255)


def flu_letter(cut: Cutter, ch: str) -> Letter:
    def s(lang, word):
        return Src(TOWN_INTERIOR, lang, (145, 435, 157, 440), word, FLU_BASE, plain=True, inks=(FLU_INK,))
    H = cut.letter(s("ru-RU", "НОС"), "Н")
    oh = cut.letter(s("es-ES", "TOS"), "O")
    corners = union((part(oh, cols=(0, 1), rows=(-4, -3)), 0, -1), (part(oh, cols=(2, 3), rows=(-4, -3)), 0, -1))
    table = {
        "H": lambda: H,
        "O": lambda: oh,
        "A": lambda: cut.letter(s("fr-FR", "MAL"), "A"),
        "T": lambda: cut.letter(s("es-ES", "TOS"), "T"),
        "S": lambda: cut.letter(s("es-ES", "TOS"), "S"),
        "M": lambda: cut.letter(s("fr-FR", "MAL"), "M"),
        "L": lambda: cut.letter(s("fr-FR", "MAL"), "L"),
        "C": lambda: cut.letter(s("ru-RU", "НОС"), "С"),
        "K": lambda: Letter(Glyph({p: c for p, c in H.glyph.px.items() if p != (2, -2)}), H.src),
        "Ö": lambda: union((oh, 0, 0), (corners, 0, 0)),
    }
    return need(table, ch)()


FLU_LETTERS, FLU_DRAWN = styled(flu_letter, ["H", "O", "A", "T", "S"])


# --- movie poster The Zuzu City Express -> ZUZU / LINNA / EKSPRESS (LooseSprites/Movies) -------------------------
# Slab-serif capitals: a pale face with a dark outline and drop shade on the poster's olive ground; Movies has only
# a ru-RU variant, so letters are read straight off the poster (``plain``: every pixel of the three letter colours).
# Each letter is cut from 2 columns left of its face to 2 right of it (its outline and shade) and set 2 columns
# into the one before, as the poster sets them. Z U I E S P R from en, K and A from ru (ЭКСПРЕСС, ГОРОДА), L from
# en's E (its stem, serif and bottom bar). Neither variant has an N: it is en's H with a 1 px diagonal for its bar (like Z's).
# The flowers either side of THE stay where they are; ZUZU (42 px) fits between them like THE.

MOVIES = "LooseSprites/Movies"
ZUZU_INKS = ((55, 54, 43, 255), (200, 200, 189, 255), (132, 132, 120, 255))
ZUZU_BOX = (17, 514, 106, 568)
ZUZU_LINES = ((527, 59), (545, 61), (563, 62))
ZUZU_FLOWERS = (((22, 514, 36, 532), 0, 0), ((83, 514, 97, 532), 0, 0))


def zuzu_letter(cut: Cutter, ch: str) -> Letter:
    def face(lang, y0, y1, base, c0, c1):
        src = Src(MOVIES, lang, (17, y0, 106, y1), "?", base, plain=True, inks=ZUZU_INKS)
        return cut.columns(src, c0 - 2, c1 + 3)
    E = face("en", 551, 568, 563, 29, 35)
    H = face("en", 514, 532, 527, 56, 64)
    C = face("en", 533, 550, 545, 66, 73)
    oh = face("ru-RU", 533, 550, 545, 30, 37)
    face_px, dark = (200, 200, 189, 255), (55, 54, 43, 255)

    def n_from_h():
        # N: H with its bar in the dark of the counter and a 1 px diagonal from the top of the left stem to the
        # foot of the right one (Z's diagonal is 1 px too)
        px = {p: (dark if p[1] == -5 and 4 <= p[0] <= 8 else c) for p, c in H.glyph.px.items()}
        for x, y in ((4, -7), (5, -6), (6, -5), (7, -4), (8, -3)):
            px[(x, y)] = face_px
        return Letter(Glyph(px), H.src)
    def l_from_e():
        # L: E's stem (its serif and outline, 5 columns) above the bottom bar, the serif closed with the dark
        px = {p: c for p, c in E.glyph.px.items() if p[1] >= -1 or p[0] < 5}
        for y in (-10, -9, -8):
            px[(5, y)] = dark
        return Letter(Glyph(px), E.src)
    table = {
        "N": n_from_h,
        "L": l_from_e,
        # G: C with the lower right of O (its stem) and H's bar turned inwards on the stem
        "G": lambda: union((C, 0, 0), (part(oh, cols=(7, 11), rows=(-4, 0)), 0, 0), (part(H, cols=(5, 9), rows=(-6, -3)), 1, 1)),
        "Z": lambda: face("en", 533, 550, 545, 19, 26),
        "U": lambda: face("en", 533, 550, 545, 29, 37),
        "I": lambda: face("en", 533, 550, 545, 77, 79),
        "E": lambda: E,
        "S": lambda: face("en", 551, 568, 563, 81, 86),
        "P": lambda: face("en", 551, 568, 563, 49, 56),
        "R": lambda: face("en", 551, 568, 563, 59, 67),
        "K": lambda: face("ru-RU", 514, 532, 527, 33, 40),
        "A": lambda: face("ru-RU", 533, 550, 545, 94, 102),
        "O": lambda: oh,
        "T": lambda: face("en", 514, 532, 527, 44, 52),
        "H": lambda: H,
        "C": lambda: C,
        "Y": lambda: face("en", 533, 550, 545, 93, 103),
        "X": lambda: face("en", 551, 568, 563, 38, 46),
    }
    return need(table, ch)()


ZUZU_LETTERS, ZUZU_DRAWN = styled(zuzu_letter, ["Z", "U", "E", "S", "P", "R", "H"])


@dataclass
class Candidate:
    """A hand recipe for one region: the area (its ``word`` is the first text) and the texts to render, each with
    field overrides (e.g. a tighter spacing) when it needs them."""
    region: str
    area: TextArea
    texts: list[tuple[str, dict]]
    note: str = ""
    drawn: dict = field(default_factory=dict)


CANDIDATES: list[Candidate] = [
    Candidate("LooseSprites/JunimoNote@519,288,60,15",
              TextArea("e-purchase", JUNIMO_NOTE, PURCHASE_BOX, PURCHASE_BASE, "OSTA", purchase_letter, spacing=0,
                       clear="text", context=(513, 283, 585, 308), note="OSTA: O it-IT, S en, T tr-TR, A en"),
              [("OSTA", {})], note="Owner tip: O from it-IT, S and A from en, T from tr-TR."),
    Candidate("Maps/townInterior@145,434,12,6",
              TextArea("e-flu", TOWN_INTERIOR, (145, 434, 157, 440), FLU_BASE, "KÖHA", FLU_LETTERS, spacing=0,
                       clear="text", centre=151, context=(140, 428, 162, 446),
                       note="H ru, O es, A fr; K from ru's Н, Ö from es's O"),
              [("KÖHA", {}), ("KÖHA", {"spacing": 1}), ("GRIPP", {"spacing": 1}), ("HAIGE", {"spacing": 0})],
              note="KÖHA fits only with no gaps (4 letters x 3 px = the 12 px of paper); with en's 1 px gaps it "
                   "needs 15.", drawn=FLU_DRAWN),
]


# The owner's exact text that now fits: shipped (appended to image_areas.AREAS). The Zuzu poster's three lines
# ZUZU / LINNA / EKSPRESS (owner, 2026-12-07) fit the poster with letters cut from it (N and L built from its H
# and E), so it ships.
ZUZU = TextArea("poster-zuzu", MOVIES, ZUZU_BOX, 563, "ZUZU / LINNA / EKSPRESS", ZUZU_LETTERS, spacing=-2, space=6,
                clear="inks", inks=ZUZU_INKS, plain=True, bg_at=(18, 533), lines=ZUZU_LINES, moves=ZUZU_FLOWERS,
                context=(13, 508, 110, 572),
                note="ZUZU / LINNA / EKSPRESS (owner, 2026-12-07): Z U I E S P R en, K A ru, L from E, N from H")
AREAS: list = [ZUZU]
# shorter alternatives of the shipped poster, kept on the review page for comparison
SHIPPED_ALTERNATIVES = {"poster-zuzu": [("ZUZU / EKSPRESS", {"lines": ((536, 61), (556, 62))}),
                                        ("ZUZU / RONG", {"lines": ((536, 61), (556, 62))})]}


# Automatic renders checked by eye on the review page (2026-12-07) and found unusable: the clearing takes art as
# text where the variants redraw the background (posters, signs, panels), or hand-lettered titles come out as
# blobs. The page marks them and shows the official variants instead; they need a hand recipe like the ones above.
# region id of the row's first region -> English
UNUSABLE = {
    "LooseSprites/Billboard@275,114,53,76": "HIGH QUALITY SEEDS! ONLY AT PIERRE'S",
    "LooseSprites/Cursors@441,385,66,52": "BET 10 / BET 100 / DONE / CALICO SPIN",
    "LooseSprites/Cursors@645,1331,46,67": "Click to raise bar / Release to lower ba",
    "LooseSprites/Cursors@608,1730,32,28": "THIS PURE HEART WILL KEEP ME ALIVE!",
    "LooseSprites/Cursors@129,1744,95,66": "JOURNEY OF THE PRAIRIE KING / PRESS SPAC",
    "LooseSprites/Cursors@576,1793,62,30": "YOU'LL NEVER TAKE ME ALIVE! / THE TRAIL ",
    "LooseSprites/Cursors@610,1912,76,32": "HIT!",
    "LooseSprites/Cursors@600,1960,46,22": "HATS",
    "LooseSprites/MobileAtlas_manually_made@181,2,45,65": "Press to raise bar / Release to lower ba",
    "LooseSprites/Movies@18,4,87,57": "The Brave Little Sapling",
    "LooseSprites/Movies@18,257,87,59": "JOURNEY of the PRAIRIE KING / The motion",
    "LooseSprites/Movies@404,335,82,28": "THE END",
    "LooseSprites/Movies@16,896,90,50": "IT HOWLS IN THE RAIN",
    "Maps/DesertTiles@36,176,43,16": "BUY QI COINS",
    "Maps/DesertTiles@35,318,45,12": "OASIS",
    "Maps/Festivals@181,65,39,14": "SHOP",
    "Maps/Festivals@369,97,46,14": "PIERRE'S",
    "Maps/Festivals@354,178,124,29": "Stardew Valley Fair",
    "Maps/Festivals@428,227,38,17": "STRENGTH",
    "Maps/Festivals@481,245,29,8": "SHOP",
    "Maps/FishingDerbyTiles@5,131,23,25": "Squid",
    "Maps/FishingDerbyTiles@40,131,19,19": "Fest",
    "Maps/FishingDerbyTiles@69,134,54,33": "The Annual TROUT DERBY",
    "Maps/MovieTheaterJoja_TileSheet@27,138,90,39": "Joja / Join us. Thrive.",
    "Maps/coopTiles@0,305,61,15": "FRESH EGGS",
    "Maps/desert_festival_tilesheet@171,308,34,16": "THIS SIDE UP / FRAGILE",
    "Maps/desert_festival_tilesheet_text@48,0,32,30": "Free Cactus",
    "Maps/fall_beach@37,426,43,15": "FISH",
    "Maps/fall_town@240,41,16,13": "DOG",
    "Maps/fall_town@279,249,39,68": "THE STARDROP SALOON / FOOD SPIRITS",
    "Maps/fall_town@124,274,33,16": "Pierre's",
    "Maps/fall_town@53,906,88,34": "JOJAMART / Life's better with Joja.",
    "Maps/fall_town@373,906,88,34": "terminated",
    "Maps/fall_town@259,917,58,41": "Joja Cola / FUEL YOUR LIFE",
    "Maps/fall_town@113,956,31,36": "Join us. Thrive.",
    "Maps/fall_town@432,968,31,24": "CLOSED",
    "Maps/samshowtiles@16,157,78,29": "THE PIT",
    "Maps/summer_town@438,629,25,8": "ICE",
    "Maps/townInterior@368,497,31,12": "FOR SALE",
    "Maps/townInterior@17,672,158,32": "ARCADE",
    "Maps/townInterior@288,770,32,14": "COAL",
    "Maps/townInterior@97,864,50,11": "BULLETIN",
    "Maps/townInterior@192,946,32,12": "FISH",
    "Maps/townInterior@193,962,31,12": "MILK",
    "Maps/townInterior@194,978,29,12": "MEAT",
    "Maps/townInterior@10,1010,86,23": "FRESH 'n CHEAP",
    "Maps/townInterior@368,1042,48,13": "Join us. Thrive.",
    "Minigames/Xb1ProfileButton@0,187,74,116": "SWITCH PROFILE",
    "Minigames/jojacorps@182,38,87,70": "Joja / Join us. Thrive. / work / rest",
    "Minigames/jojacorps@238,256,16,5": "TMP",
    "Minigames/jojacorps@426,582,32,14": "W / R",
    "Minigames/jojacorps@267,609,191,36": "Smile. You're with Joja.",
    "Minigames/jojacorps@779,617,187,18": "Life's better with Joja.",
    "Minigames/jojacorps@509,743,82,25": "Terminated",
}

# Automatic renders that are usable but where no candidate text fits (review page, 2026-12-07): with UNUSABLE the
# problem areas that get a clean base first (tools/image_clean.py). region id of the row's first region -> English
NOTHING_FITS = {
    "LooseSprites/ControllerMaps@17,10,477,269": "Swap Tool / Shift Toolbar / Journal / Menu / Move ...",
    "LooseSprites/Cursors@128,1367,127,14": "Bundle Complete!",
    "LooseSprites/Cursors@353,1650,78,45": "MOVE SHOOT SPACE ITEM",
    "LooseSprites/Cursors@238,1759,35,20": "THE END",
    "LooseSprites/JojaCDForm@23,56,54,16": "Bus",
    "LooseSprites/JojaCDForm@172,87,80,15": "Greenhouse",
    "LooseSprites/JojaCDForm@24,89,122,13": "Bridge",
    "LooseSprites/JojaCDForm@23,116,122,24": "Panning",
    "LooseSprites/Movies@18,166,85,22": "Mysterium",
    "LooseSprites/Movies@21,334,23,9": "RUMBLE",
    "LooseSprites/Movies@428,393,14,6": "SQWAAA",
    "LooseSprites/Movies@19,773,85,25": "Natural Wonders",
    "Maps/fall_outdoorsTileSheet@53,978,37,16": "BATH",
    "Maps/fall_town@319,715,58,19": "PELICAN TOWN",
    "Maps/fall_town@127,721,55,12": "PELICAN TOWN",
    "Maps/springobjects@294,121,5,5": "M",
    "Minigames/jojacorps@121,266,30,5": "NOTE",
}

# Regions whose inventory rect (found by comparing variants) misses part of the English text: region id -> the
# real text rect (x, y, w, h). The bird's cry is SQWAAA; ru-RU draws the same AAA, so only SQW differed.
RECT_FIXES = {
    "LooseSprites/Movies@428,393,14,6": (428, 393, 26, 7),
}


def rect_of(region_id: str, rect: tuple) -> tuple:
    """The text rect of an inventory region, with ``RECT_FIXES`` applied."""
    return tuple(RECT_FIXES.get(region_id, rect))
