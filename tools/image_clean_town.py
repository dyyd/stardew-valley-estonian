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
# first line (removed with the letters: most variants have none), and an arrow ornament on the right edge (kept:
# nearly every variant has it). Lower sign: two words with a wavy rule between them (removed with them).
SALOON_FRAME = frozenset({
    (285, 258), (286, 259), (317, 258), (316, 259),  # top corners
    (286, 285), (285, 286), (285, 287), (286, 287), (287, 287), (288, 287), (289, 287),  # bottom left corner
    (316, 285), (317, 286), (313, 287), (314, 287), (315, 287), (316, 287), (317, 287),  # bottom right corner
})
SALOON_ARROW = frozenset(pixels_of((313, 276, 318, 282)))


def saloon(asset: str) -> list:
    return [Glow((285, 258, 318, 288), {"spring": 135, "summer": 135, "fall": 115, "winter": 135},
                 SALOON_FRAME | SALOON_ARROW),
            Glow((289, 294, 312, 311), {"spring": 135, "summer": 135, "fall": 115, "winter": 135})]


RECIPES: list[Clean] = [
    # FISH on the beach shop's wooden oval plate: a flat fill inside its rim highlight; the variants redraw the
    # plate at other widths, so no vote.
    *seasonal([f"Maps/{s}_beach@37,426,43,15" for s in SEASONS], [Fill((44, 430, 69, 438), (47, 429))]),
    # BATH on the bathhouse sign's flat pale panel, right of the tub picture (the dashes below are small-print
    # decoration every variant keeps).
    *seasonal([f"Maps/{s}_outdoorsTileSheet@53,978,37,16" for s in SEASONS], [Fill((72, 979, 88, 986), (55, 979))]),
    # DOG on the paper note by the trash can: red letters and red specks on the note; the note is white on its
    # top row and off-white below, so each row takes its own commonest colour.
    *seasonal(["Maps/spring_town@226,30,30,24"] + [f"Maps/{s}_town@240,41,16,13" for s in ("summer", "fall", "winter")],
              [Hole((241, 43, 255, 53), ((249, 43), (242, 46))), Rows((241, 43, 255, 53))]),
    *seasonal(["Maps/fall_town@279,249,39,68", "Maps/spring_town@279,251,41,66", "Maps/summer_town@280,252,40,64",
               "Maps/winter_town@280,249,40,66"], saloon,
              uncertain="glow under the letters interpolated from the glow around them (every variant has its own)"),
    # Pierre's: orange letters on the flat board, under a row of coloured confetti dots that every variant keeps
    # (the yellow dot at 142,278 has a letter colour, so it is kept by hand).
    *seasonal(["Maps/fall_town@124,274,33,16", "Maps/spring_town@124,274,35,16", "Maps/summer_town@124,274,36,16",
               "Maps/winter_town@124,274,35,16"],
              [Hole((126, 277, 156, 287), ((125, 276), (127, 277), (128, 277))), Keep((142, 278, 143, 279)),
               Fill((126, 277, 156, 287), (127, 276), holes_only=True)]),
    # PELICAN TOWN on the board over the north gate, and on the long board by the south path: flat boards.
    *seasonal(["Maps/fall_town@319,715,58,19"] + [f"Maps/{s}_town@319,715,57,19" for s in ("spring", "summer", "winter")],
              letters((324, 721, 371, 728), (327, 721), (325, 721))),
    *seasonal(["Maps/fall_town@127,721,55,12"] + [f"Maps/{s}_town@128,721,54,11" for s in ("spring", "summer", "winter")],
              letters((129, 723, 181, 731), (132, 723), (129, 723))),
]
