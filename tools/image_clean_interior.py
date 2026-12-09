"""Clean-base recipes (tools/image_clean.py) for Maps/townInterior, coopTiles, samshowtiles and springobjects."""

from __future__ import annotations

from image_clean import Clean, Cols, Copy, Fill, Hole, Inpaint, Keep, Line, Pixels, Rows, Tile, Vote, seasonal  # noqa: F401

PLATE = (224, 225, 255, 255)  # the pale fill of the small shop shelf plates


def plate(region: str, y: int, inks: tuple) -> Clean:
    """A small shop shelf plate (FISH / MILK / MEAT): the inside under the letters is flat plate colour, so the
    letter pixels (``inks`` in the letter rows ``y``..``y+5``) simply take it; frame and shading are untouched."""
    box = (199, y, 221, y + 5)
    return Clean(region, [Hole(box, colours=inks), Fill(box, PLATE, holes_only=True)])


# The Movie Ticket item (springobjects@276,531): one dark red capital on a golden ticket. Inside the ticket's
# yellow-and-orange ring, the letter and its pale highlight and orange shade fill the middle (x 277-282,
# y 531-540), and every language redraws them around its own letter. The owner wants no trace of the letter, so
# the whole middle becomes the ticket's plain yellow, the commonest colour of the ring and the middle (owner
# review, 2026-12-07). The result is the same for every variant, so there are no alternatives.
MOVIE_TICKET_BOX = (277, 531, 283, 541)
MOVIE_TICKET_YELLOW = (255, 244, 47, 255)


RECIPES: list[Clean] = [
    plate("Maps/townInterior@192,946,32,12", 950, ((89, 124, 220, 255), (159, 208, 249, 255))),
    plate("Maps/townInterior@193,962,31,12", 966, ((31, 131, 139, 255),)),
    plate("Maps/townInterior@194,978,29,12", 982, ((155, 37, 26, 255),)),
    # wooden plate: letter red and its highlight; the grain dots under them come from the variants
    Clean("Maps/coopTiles@0,305,61,15", [Vote((5, 309, 57, 316), inks=((186, 85, 48, 255), (206, 124, 66, 255)))]),
    # THE PIT on the green board by the posters: the board's inside below its highlight row is flat green
    # (the posters left of it are pictures, no text: they stay as drawn)
    Clean("Maps/samshowtiles@16,157,78,29", [Fill((67, 164, 93, 179), (89, 99, 78, 255))],
          note="only the board is cleared; the posters keep the English layout"),
    # size letter on the golden pot: letter reds plus its dark-gold edge pixels
    Clean("Maps/springobjects@294,121,5,5", [Vote((294, 121, 299, 125), inks=(
        (152, 70, 0, 255), (169, 56, 56, 255), (211, 59, 59, 255), (158, 118, 50, 255)))]),
    # FOR SALE on the pale shop wall: flat wall colour under the letters (the cross above is art and stays)
    Clean("Maps/townInterior@368,497,31,12", [
        Hole((369, 504, 399, 509), colours=((137, 117, 185, 255), (151, 146, 201, 255))),
        Fill((369, 504, 399, 509), (188, 190, 230, 255), holes_only=True)]),
    # three ARCADE neon signs: the English glow covers the whole inside; the ja sheet shows the unlit inside is
    # one flat purple within the dark frame
    Clean("Maps/townInterior@17,672,158,32", [Fill((x, 689, x + 41, 702), (83, 55, 152, 255)) for x in (36, 84, 132)],
          note="unlit inside: the glow belongs to the new letters"),
    # COAL on the bin's front plank: flat plank brown under the letters (the coal lump icon is art and stays)
    Clean("Maps/townInterior@288,770,32,14", [Hole((293, 776, 309, 780), colours=((76, 21, 47, 255),)),
                                              Fill((293, 776, 309, 780), (104, 43, 27, 255), holes_only=True)]),
    # BULLETIN plate over the notice board: dark top row, flat orange body; the variants with the same plate
    # (es, hu, ru, zh, ko widen it, tr recolours it) show it, any letter pixel left takes its row's colour
    Clean("Maps/townInterior@97,864,50,11", [
        Vote((106, 865, 138, 870), inks=((65, 52, 61, 255), (48, 38, 45, 255)), only_ink=True,
             langs=("en", "de-DE", "fr-FR", "pt-BR", "it-IT", "ja-JP")),
        Rows((106, 865, 138, 870))]),
    # FRESH n' CHEAP banner: flat cream cloth under the teal letters (also in its sagging bottom rows); the six
    # hanging aisle tags below carry letters too (the variants relabel them): blank pale tags, shadow row kept
    Clean("Maps/townInterior@10,1010,86,23", [
        Hole((13, 1010, 94, 1023), colours=((0, 157, 160, 255),)),
        Fill((13, 1010, 94, 1023), (242, 234, 218, 255), holes_only=True),
        *[Fill((x, 1024, x + 4, 1032), (224, 225, 255, 255)) for x in range(12, 93, 16)]]),
    # Joja slogan panel: flat blue under the letters, the letter blue takes it
    Clean("Maps/townInterior@368,1042,48,13", [Hole((368, 1046, 416, 1052), colours=((104, 161, 226, 255),)),
                                               Fill((368, 1046, 416, 1052), (109, 116, 188, 255), holes_only=True)]),
    Clean("Maps/springobjects@276,531,8,10", [Fill(MOVIE_TICKET_BOX, MOVIE_TICKET_YELLOW)],
          revised="the whole middle (letter, highlight and shade) is the ticket's plain yellow; the tr-TR and "
                  "ru-RU alternatives are gone (they would be the same)"),
]

# The clinic's FLU poster (owner review 2026-12-08: pixels and a line were left in the text area): the letters
# (dark ink, tan anti-alias pixels) fill the cream paper's rows 435-438 and the F's stem reaches the picture's top
# row (439). The paper rows become plain cream; the picture row takes what the variants draw there without a
# letter on it.
FLU_INK, FLU_PAPER = (36, 11, 32, 255), (255, 248, 193, 255)
RECIPES += [
    Clean("Maps/townInterior@145,434,12,6", [
        Fill((145, 435, 157, 439), FLU_PAPER),
        Vote((145, 439, 157, 440), inks=(FLU_INK,)),
        Inpaint((145, 439, 157, 440)),
    ], revised="new clean base (owner review 2026-12-08): no letter pixels left on the paper"),
]



# --- the shop's SALE tags (owner review 2026-12-09: the old page E clears per render and has no clean base) -------
# A small plate on the shelf edge: SALE in dark blue (3x5 letters) on the pale plate colour; the plate's frame,
# top highlight and bottom row stay. The same three signs (the first has a copy 64 px to the right).
SALE_INK = (59, 63, 112, 255)


def sale_tag(region: str, x: int, y: int) -> Clean:
    """``x``, ``y``: the plate's top-left letter pixel (the region's x + 5, y + 2)."""
    box = (x, y, x + 14, y + 5)
    return Clean(region, [Hole(box, colours=(SALE_INK,)), Fill(box, PLATE, holes_only=True)])


RECIPES += [
    sale_tag("Maps/townInterior@164,1047,24,8", 169, 1049),
    sale_tag("Maps/townInterior@228,1047,24,8", 233, 1049),
    sale_tag("Maps/townInterior@196,1015,24,8", 201, 1017),
]

# --- the milk and goat-milk jugs' size letters (owner review 2026-12-09: no clean bases) ------------------------
# One letter on each jug's body. The body is flat bone white (the goat jugs) or shaded by column (the gold milk jug
# and the purple iridium jug); the official variants draw other letters over the same body, so the art under a
# letter is what most of them show there.
BONE = (255, 255, 248, 255)
GOAT_INKS = ((86, 67, 82, 255), (150, 129, 102, 255), (226, 199, 165, 255))  # the G's dark strokes and its shades
MILK_INKS = ((152, 70, 0, 255), (169, 56, 56, 255), (211, 59, 59, 255), (158, 118, 50, 255))
IRIDIUM_INKS = ((255, 216, 237, 255), (236, 127, 255, 255), (206, 175, 192, 255), (231, 196, 215, 255))
RECIPES += [
    # small goat milk jug: the G's pixels in the bone-white body (no variant keeps a pixel there)
    Clean("Maps/springobjects@70,295,5,6", [Hole((71, 295, 75, 300), colours=GOAT_INKS),
                                            Fill((71, 295, 75, 300), BONE, holes_only=True)]),
    # large goat milk jug: the beige shoulder row above the white body, then the bone-white body, also under the
    # letter's stem on the body's left (every variant's stem is there; the K of tr-TR and ru-RU draws no pixel on
    # the shoulder row, so that row's colour is the beige)
    Clean("Maps/springobjects@103,295,5,6", [Fill((104, 295, 109, 296), (103, 295)),
                                             Fill((103, 296, 104, 300), BONE), Fill((104, 296, 109, 301), BONE)]),
    Clean("Maps/springobjects@262,121,5,5", [Vote((262, 121, 267, 126), inks=MILK_INKS)],
          uncertain="the column shading under the M comes from the variants' majority (every variant draws its own "
                    "letter over it); 1 px, the stem's top, is interpolated"),
    # Iridium Milk: the M's rows 537-540; the rest of the jug (lid shadow, highlight dot) stays
    Clean("Maps/springobjects@181,536,7,6", [Vote((181, 537, 186, 541), inks=IRIDIUM_INKS)]),
]
