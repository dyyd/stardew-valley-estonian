"""Clean-base recipes (tools/image_clean.py) for Maps/Festivals, FishingDerbyTiles, DesertTiles, desert_festival sheets and MovieTheaterJoja."""

from __future__ import annotations

from image_clean import Clean, Cols, Copy, Fill, Hole, Inpaint, Keep, Line, Pixels, Rows, Tile, Vote, seasonal  # noqa: F401

CLEAR = (0, 0, 0, 0)


def erase(box, inks, ground, keep=()):
    """Letters on a flat ground: the ``inks`` pixels in ``box`` (but not in the ``keep`` boxes) take ``ground``."""
    return [Hole(box, inks), *(Keep(k) for k in keep), Fill(box, ground, holes_only=True)]


# --- Maps/DesertTiles -------------------------------------------------------------------------------------------

# Casino booth sign, three animation frames 48 px apart: a flat green plate (0,193,93) with a dark star under the
# text and a dotted lamp row (row 189). The letters (dark outline colour and (0,105,43)) cover rows 178-188; the
# plate is filled flat there and the star is drawn back (in the third frame it sits one row lower).
QI_GREEN = (0, 193, 93, 255)
QI_DARK = (16, 45, 63, 255)


def qi_booth(dx: int, star_top: int) -> list:
    cx = 54 + dx
    return [
        Fill((36 + dx, 178, 77 + dx, 189), QI_GREEN),
        Line((cx, star_top), (cx, star_top), QI_DARK),
        Line((cx - 2, star_top + 1), (cx + 2, star_top + 1), QI_DARK),
        Line((cx - 1, star_top + 2), (cx + 1, star_top + 2), QI_DARK),
        Line((cx, star_top + 3), (cx, star_top + 3), QI_DARK),
    ]


# OASIS: a plate of alternating cream/sand stripes with a palm on the right (kept). Every row of the text part
# takes the stripe colour of its row (the plate's clean left edge, x 38-39).
OASIS = [Rows((38, 319, 65, 329), sample=(38, 319, 40, 329), all=True)]

# --- Maps/Festivals ---------------------------------------------------------------------------------------------

BROWN_DARK = (56, 20, 16, 255)
BOARD = (135, 77, 39, 255)

# SHOP (fair booth): green plate (107,164,107) with dark letters; the plate stays, the letters take its colour.
FAIR_SHOP = erase((188, 70, 206, 75), [(86, 32, 2, 255)], (107, 164, 107, 255))

# PIERRE'S (planter board): orange letters on the brown board, with a dark drop shadow running over the board's
# bottom edge (row 106) and onto the floor shadow (row 107). Board, edge and floor shadow are rebuilt flat, as the
# variants with shorter words show them (pt-BR, hu-HU).
PIERRES = [
    Fill((374, 101, 409, 106), BOARD),
    Line((370, 106), (408, 106), BROWN_DARK),
    Line((374, 107), (409, 107), (0, 17, 53, 105)),
]

# Fair banner: peach script (with a pink anti-alias) on a purple cloth with small stars and moons. The stars
# under the letters come from the variants that keep the exact palette (the others are re-saved with off-by-one
# colours; tr-TR adds flower ornaments); a pixel needs two votes, the rest is the cloth colour.
BANNER = [
    Vote((356, 180, 476, 206), inks=[(255, 159, 132, 255), (205, 89, 143, 255)], only_ink=True, min_votes=2,
         langs=("en", "fr-FR", "it-IT", "hu-HU", "ru-RU", "ko-KR")),
    Fill((356, 180, 476, 206), (135, 0, 127, 255), holes_only=True),
]

# STRENGTH (strength game): red letters on a flat brown plate.
STRENGTH = erase((433, 231, 465, 238), [(255, 56, 53, 255)], BOARD)

# SHOP (small booth sign): yellow letters with a dark brown shadow on the flat brown board.
SMALL_SHOP = erase((482, 247, 510, 253), [(255, 213, 0, 255), (86, 32, 2, 255)], BOARD)

# --- Maps/FishingDerbyTiles -------------------------------------------------------------------------------------

PAPER = (216, 205, 201, 255)
LILAC = (189, 140, 204, 255)
LILAC_LIGHT = (213, 175, 224, 255)

# Squid poster: lilac letters on the paper, an underline (light lilac) that the "q" descender breaks. The letters
# take the paper colour; the underline is kept and made whole.
SQUID = [
    *erase((5, 134, 26, 147), [LILAC, (186, 137, 199, 255)], PAPER),
    Line((6, 145), (22, 145), LILAC_LIGHT),
]

# Fest poster: lilac letters on the paper beside the tentacle; the little ring ornament (52-54, 132-134) stays,
# the underline (row 145) stays.
FEST = erase((41, 134, 59, 145), [LILAC], PAPER, keep=[(52, 132, 55, 135)])

# Trout derby board: dark letters (and their anti-alias) on the flat olive board; the yellow side stripes stay.
DERBY = erase((69, 134, 120, 165), [(105, 91, 41, 255), (142, 110, 49, 255)], (167, 143, 57, 255))

# --- Maps/MovieTheaterJoja_TileSheet ----------------------------------------------------------------------------

# Joja poster: the Joja wordmark (a brand, not translated) and the sparkle mark beside it stay; only the slogan
# under them (rows 168-176), light blue on flat blue, goes.
JOJA = erase((27, 168, 117, 177), [(145, 154, 247, 255), (167, 190, 247, 255)], (104, 113, 213, 255))

# --- Maps/desert_festival_tilesheet(_text) ----------------------------------------------------------------------

# Crate: THIS SIDE UP stamped (150,78,6) on the wood (the arrow stays), and the mirrored FRAGILE (198,112,5) on a
# flat label plate.
CRATE = [
    *erase((171, 308, 206, 313), [(150, 78, 6, 255)], (165, 85, 5, 255)),
    *erase((180, 318, 204, 323), [(198, 112, 5, 255)], (183, 104, 5, 255)),
]

RECIPES: list[Clean] = [
    Clean("Maps/DesertTiles@36,176,43,16", qi_booth(0, 186)),
    Clean("Maps/DesertTiles@84,176,43,16", qi_booth(48, 186)),
    Clean("Maps/DesertTiles@132,176,43,16", qi_booth(96, 187)),
    Clean("Maps/DesertTiles@35,318,45,12", OASIS),
    Clean("Maps/Festivals@181,65,39,14", FAIR_SHOP),
    Clean("Maps/Festivals@369,97,46,14", PIERRES),
    Clean("Maps/Festivals@354,178,124,29", BANNER),
    Clean("Maps/Festivals@428,227,38,17", STRENGTH),
    Clean("Maps/Festivals@481,245,29,8", SMALL_SHOP),
    Clean("Maps/FishingDerbyTiles@5,131,23,25", SQUID),
    Clean("Maps/FishingDerbyTiles@40,131,19,19", FEST),
    Clean("Maps/FishingDerbyTiles@69,134,54,33", DERBY),
    Clean("Maps/MovieTheaterJoja_TileSheet@27,138,90,39", JOJA,
          revised="the Joja wordmark (a brand) stays; only the slogan is removed"),
    Clean("Maps/desert_festival_tilesheet@171,308,34,16", CRATE),
    # English letters drawn on transparency (the sign plate is elsewhere): nothing stays
    Clean("Maps/desert_festival_tilesheet_text@48,0,32,30", erase((48, 0, 80, 30), [(78, 128, 66, 255), (150, 150, 114, 255)], CLEAR)),
]
