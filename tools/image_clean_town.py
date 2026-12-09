"""Clean-base recipes (tools/image_clean.py) for the seasonal town, beach and outdoors map sheets.

Every sign here sits at the same place on all four season sheets and only its colours change with the season, so
each recipe is shared by the four seasons and names its colours as pixels of the sheet (``(x, y)``), which pick up
that season's palette."""

from __future__ import annotations

from dataclasses import dataclass

from image_clean import (  # noqa: F401
    Clean, Cols, Copy, Fill, Hole, Inpaint, Keep, Line, Pixels, Rect, Rows, Tile, Vote, Work, pixels_of, seasonal,
)

SEASONS = ("spring", "summer", "fall", "winter")


def letters(box: Rect, ink, plate) -> list:
    """Letters of one colour (``ink``) on a flat plate: the letter pixels of ``box`` take the plate colour."""
    return [Hole(box, (ink,)), Fill(box, plate, holes_only=True)]


@dataclass
class Glow:
    """Letters on a sign lit by a lamp: a smooth glow gradient with hundreds of colours, which every variant (and
    every season) redraws with its own values, so the variants can't vote. The letter pixels are those darker than
    the glow (green channel below ``dark[season]``, or blue below 40 for the red-and-orange lower sign) on any of
    the four season sheets (the letters sit at the same place on each; a pixel that is glow in one season and
    letter in another is simply rebuilt). They are filled by smooth (harmonic) interpolation of the surrounding
    glow, each pixel then snapped to the nearest glow colour the sheet already has. ``keep``: pixels of the box
    that are neither letter nor glow (the frame's corners, an ornament): left as they are and not sampled."""
    box: Rect
    dark: dict
    keep: frozenset = frozenset()

    def apply(self, w: Work) -> None:
        folder, name = w.asset.rsplit("/", 1)
        base = name.split("_", 1)[1]
        holes = set()
        for s in SEASONS:
            px = w.content.image(f"{folder}/{s}_{base}", "en").load()
            for p in pixels_of(self.box):
                c = px[p]
                if p not in self.keep and (c[1] < self.dark[s] or c[2] < 40):
                    holes.add(p)
        known = [p for p in pixels_of(self.box) if p not in holes and p not in self.keep]
        palette = sorted({w.px[p] for p in known})
        val = {p: w.px[p][:3] for p in known}
        mean = tuple(sum(v[i] for v in val.values()) / len(val) for i in range(3))
        for p in holes:
            val[p] = mean
        for _ in range(400):
            for (x, y) in holes:
                ns = [val[q] for q in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)) if q in val]
                val[(x, y)] = tuple(sum(n[i] for n in ns) / len(ns) for i in range(3))
        for p in holes:
            v = val[p]
            w.set(p, min(palette, key=lambda c: sum((c[i] - v[i]) ** 2 for i in range(3))))


# The Stardrop Saloon's two lit signs. Upper sign: name in three lines with two scroll flourishes beside the
# first line, and an arrow ornament on the right edge. Lower sign: two words with a wavy rule between them. The
# flourishes, the arrow and the wavy rule are the sign's decoration and stay (owner review, 2026-12-07); only the
# letters (and their shade) go.
SALOON_FRAME = frozenset({
    (285, 258), (286, 259), (317, 258), (316, 259),  # top corners
    (286, 285), (285, 286), (285, 287), (286, 287), (287, 287), (288, 287), (289, 287),  # bottom left corner
    (316, 285), (317, 286), (313, 287), (314, 287), (315, 287), (316, 287), (317, 287),  # bottom right corner
})
SALOON_ARROW = frozenset(pixels_of((313, 276, 318, 282)))
SALOON_FLOURISHES = frozenset(pixels_of((285, 257, 296, 263))) | frozenset(pixels_of((307, 257, 317, 263)))
# the wave between the two words (rows 300-302); the F's stem ends at (293, 300) and goes with the letters
SALOON_RULE = frozenset(pixels_of((291, 300, 310, 303))) - {(293, 300)}
# single dark dots, kept as decoration: the small ornament on the upper sign's bottom edge and the arrow's tail
# (most variants draw them the same), and the dots either side of the first word and under the second
SALOON_DOTS_UP = frozenset({(298, 287), (300, 287), (302, 287), (300, 286), (314, 282)})
SALOON_DOTS_DOWN = frozenset({(290, 298), (308, 297), (295, 310)})


def saloon(asset: str) -> list:
    return [Glow((285, 258, 318, 288), {"spring": 135, "summer": 135, "fall": 115, "winter": 135},
                 SALOON_FRAME | SALOON_ARROW | SALOON_FLOURISHES | SALOON_DOTS_UP),
            Glow((289, 294, 312, 311), {"spring": 135, "summer": 135, "fall": 115, "winter": 135},
                 SALOON_RULE | SALOON_DOTS_DOWN)]


# The ticket tile by the cinema (Maps/<season>_town@134,1113): one dark capital on an orange ticket inside a pink
# frame (x 130-142, y 1113-1117). The letter replaces the frame where it crosses it, so the gap in the frame has
# a different length in every language (en: 5 px at the top, 1 px at the bottom; tr-TR: 4 and 4; ru-RU: two
# 1 px gaps). The main base closes the frame (the letter pixels on its rows become frame, the rest ticket
# orange); the alternatives keep the gaps of en, tr-TR and ru-RU, each taken from its variant with the letter
# turned into ticket orange, so the text step can pick the gap that fits its letter.
TICKET_BOX = (131, 1113, 142, 1118)
TICKET_FRAME, TICKET_ORANGE, TICKET_INK = (131, 1113), (133, 1114), (136, 1114)
TICKET_TILES = [f"Maps/{s}_town@134,1113,5,5" for s in ("fall", "spring", "summer", "winter")]
TICKET_MAIN = [Hole(TICKET_BOX, (TICKET_INK,)),
               Fill((131, 1113, 142, 1114), TICKET_FRAME, holes_only=True),
               Fill((131, 1117, 142, 1118), TICKET_FRAME, holes_only=True),
               Fill(TICKET_BOX, TICKET_ORANGE, holes_only=True)]


def ticket_gaps(lang: str) -> list:
    return [*([Copy(TICKET_BOX, TICKET_BOX[:2], lang=lang)] if lang != "en" else []),
            Hole(TICKET_BOX, (TICKET_INK,)), Fill(TICKET_BOX, TICKET_ORANGE, holes_only=True)]


DOG_NOTES = ["Maps/spring_town@226,30,30,24"] + [f"Maps/{s}_town@240,41,16,13" for s in ("summer", "fall", "winter")]

RECIPES: list[Clean] = [
    # FISH on the beach shop's wooden oval plate: a flat fill inside its rim highlight; the variants redraw the
    # plate at other widths, so no vote.
    *seasonal([f"Maps/{s}_beach@37,426,43,15" for s in SEASONS], [Fill((44, 430, 69, 438), (47, 429))]),
    # BATH on the bathhouse sign's flat pale panel, right of the tub picture (the dashes below are small-print
    # decoration every variant keeps).
    *seasonal([f"Maps/{s}_outdoorsTileSheet@53,978,37,16" for s in SEASONS], [Fill((72, 979, 88, 986), (55, 979))]),
    # DOG on the paper note by the trash can: red letters (rows 45-50) on the note, with red paint dots above them
    # (rows 43-44) and paint running down from the G and D (rows 51-52). The dots and drips are the note's
    # decoration and stay; only the letter rows lose their red. The note is off-white there, so each row takes its
    # own commonest colour. The alternative base also removes the dots and drips.
    *seasonal(DOG_NOTES, [Hole((241, 45, 255, 51), ((249, 43), (242, 46))), Rows((241, 45, 255, 51))],
              revised="the red dots above the letters and the paint running down from them stay (decoration)"),
    *seasonal(DOG_NOTES, [Hole((241, 43, 255, 53), ((249, 43), (242, 46))), Rows((241, 43, 255, 53))],
              variant="without the dots and drips", revised="alternative: dots and drips removed as well"),
    *seasonal(["Maps/fall_town@279,249,39,68", "Maps/spring_town@279,251,41,66", "Maps/summer_town@280,252,40,64",
               "Maps/winter_town@280,249,40,66"], saloon,
              uncertain="glow under the letters interpolated from the glow around them (every variant has its own)",
              revised="the scroll flourishes, the wavy rule between the two words and the single decoration dots stay"),
    # Pierre's: orange letters on the flat board, under a row of coloured confetti dots that every variant keeps
    # (the yellow dot at 142,278 has a letter colour, so it is kept by hand).
    *seasonal(["Maps/fall_town@124,274,33,16", "Maps/spring_town@124,274,35,16", "Maps/summer_town@124,274,36,16",
               "Maps/winter_town@124,274,35,16"],
              # the confetti dots in letter colours stay: the yellow one at (142, 278), the orange one at
              # (152, 277) right of the apostrophe (ja-JP has it there too) and the brown one at (133, 278) right
              # of the P's bowl, above the i's dot (the P's shade colour)
              [Hole((126, 277, 156, 287), ((125, 276), (127, 277), (128, 277))), Keep((142, 278, 143, 279)),
               Keep((152, 277, 153, 278)), Keep((133, 278, 134, 279)),
               Fill((126, 277, 156, 287), (127, 276), holes_only=True)],
              revised="the confetti dot at (133, 278) right of the P is restored"),
    # PELICAN TOWN on the board over the north gate, and on the long board by the south path: flat boards.
    *seasonal(["Maps/fall_town@319,715,58,19"] + [f"Maps/{s}_town@319,715,57,19" for s in ("spring", "summer", "winter")],
              letters((324, 721, 371, 728), (327, 721), (325, 721))),
    *seasonal(["Maps/fall_town@127,721,55,12"] + [f"Maps/{s}_town@128,721,54,11" for s in ("spring", "summer", "winter")],
              letters((129, 723, 181, 731), (132, 723), (129, 723))),
    *seasonal(TICKET_TILES, TICKET_MAIN, revised="new: the ticket's frame closed where the letter crossed it"),
    *(r for lang, gaps in (("en", "5 px top, 1 px bottom"), ("tr-TR", "4 px top and bottom"),
                            ("ru-RU", "two 1 px gaps top and bottom"))
      for r in seasonal(TICKET_TILES, ticket_gaps(lang), variant=f"frame gap of {lang} ({gaps})",
                        revised="new: frame gap as in an official variant")),
]

# --- the small letter tiles (owner review 2026-12-09: no clean bases) -------------------------------------------
RECIPES += [
    # the bathhouse's women's door sign: the W (rows 213-216) in the pale window; the window is flat
    Clean("Maps/bathhouse_tiles@146,211,11,12", [Hole((148, 213, 155, 217), ((149, 213),)),
                                                 Fill((148, 213, 155, 217), (148, 213), holes_only=True)]),
    # the lit button with the T: the purple letter (and its darker foot) on the white glow; the top bar sits on the
    # rim, whose colour ru-RU's K shows there; the two corner pixels of the bar and one of the stem are interpolated
    *seasonal([f"Maps/{s}_town@197,1129,7,5" for s in ("fall", "spring", "summer", "winter")],
              [Vote((198, 1129, 203, 1134), inks=((200, 1130), (200, 1133)))],
              uncertain="two pixels (the bar's left end and the stem's middle) are interpolated from the rim and the "
                        "glow around them"),
]
