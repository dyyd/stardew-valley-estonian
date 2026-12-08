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

