"""Clean-base recipes (tools/image_clean.py) for LooseSprites/Movies (movie posters and scenes).

Movies has a single official variant (ru-RU), which redraws every title in its own layout, so ``Vote`` can only
show the art where the Russian letters happen to miss the English ones. Most of these posters are a flat ground
with the title on it; the decorations (stars, sprouts, swirls, the umbrella) are kept where the English sheet draws
them and the letters are filled with the ground colour.
"""

from __future__ import annotations

from dataclasses import dataclass

from image_clean import Clean, Cols, Copy, Fill, Hole, Inpaint, Keep, Line, Pixels, Rows, Tile, Vote, seasonal  # noqa: F401

MOVIES = "LooseSprites/Movies"

# poster grounds
SAPLING_GREEN = (54, 146, 68, 255)
SAPLING_INK = ((255, 213, 0, 255), (41, 109, 74, 255))  # yellow face, dark green shade
MYST_GROUND = (55, 54, 43, 255)
MYST_INK = ((200, 200, 189, 255), (132, 132, 120, 255), (78, 77, 66, 255))  # pale face, two edge greys (= stars)
PRAIRIE_RED = (196, 35, 17, 255)
PRAIRIE_INK = ((255, 221, 24, 255), (255, 66, 24, 255))  # yellow face, orange shade
CANYON = (167, 107, 123, 255)
CANYON_INK = (73, 51, 42, 255)
MEADOW = (106, 181, 106, 255)
WONDER_PAPER = (211, 211, 190, 255)
WONDER_INK = ((26, 22, 16, 255), (150, 150, 120, 255))  # black face, khaki shade
RAIN_GROUND = (66, 66, 66, 255)
# the dripping letters: dark outlines (two shades in each language), blue faces, green slime and the dark splash
# pixels the drips leave on the ground
RAIN_INK = ((46, 44, 76, 255), (51, 50, 73, 255), (54, 53, 72, 255), (53, 52, 72, 255), (55, 53, 91, 255),
            (60, 59, 98, 255), (0, 109, 255, 255), (0, 220, 255, 255), (0, 75, 173, 255), (0, 89, 206, 255),
            (17, 178, 0, 255), (64, 64, 66, 255), (65, 65, 66, 255), (65, 65, 67, 255), (65, 65, 69, 255))


@dataclass
class Strokes:
    """Holes at every pixel of ``box`` that is not ``ground`` and belongs to an 8-connected run of at least
    ``min_size`` such pixels: the letters, while the lone one-pixel stars of a night sky stay."""
    box: tuple
    ground: tuple
    min_size: int = 2

    def apply(self, w) -> None:
        x0, y0, x1, y1 = self.box
        ink = {(x, y) for y in range(y0, y1) for x in range(x0, x1) if w.px[x, y] != self.ground}
        seen = set()
        for p in ink:
            if p in seen:
                continue
            comp, todo = [], [p]
            seen.add(p)
            while todo:
                q = todo.pop()
                comp.append(q)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        r = (q[0] + dx, q[1] + dy)
                        if r in ink and r not in seen:
                            seen.add(r)
                            todo.append(r)
            if len(comp) >= self.min_size:
                w.holes.update(comp)


RECIPES: list[Clean] = [
    # The Brave Little Sapling: yellow letters with a dark green shade on a flat green poster; the sprout on the
    # right (same dark green outline) is kept: the boxes stop left of it.
    Clean("LooseSprites/Movies@18,4,87,57", [
        Hole((18, 4, 105, 22), SAPLING_INK),
        Hole((18, 22, 76, 41), SAPLING_INK),
        Hole((18, 41, 88, 61), SAPLING_INK),
        Keep((80, 40, 93, 49)),  # the sprout's curled tendril (same dark green as the shade) is art
        Fill((18, 4, 105, 61), SAPLING_GREEN, holes_only=True),
    ]),
    # Mysterium: pale letters on a dark night sky dotted with lone one-pixel stars; the letters (runs of two or
    # more pixels) take the sky colour, the stars stay.
    Clean("LooseSprites/Movies@18,166,85,22", [
        Strokes((18, 166, 103, 188), MYST_GROUND),
        Fill((18, 166, 103, 188), MYST_GROUND, holes_only=True),
    ]),
    # Journey of the Prairie King: yellow/orange letters on a flat red poster; the two stars beside KING stay.
    Clean("LooseSprites/Movies@18,257,87,59", [
        Hole((18, 257, 105, 316), PRAIRIE_INK),
        Keep((18, 293, 30, 303)), Keep((24, 292, 25, 293)),
        Keep((92, 293, 105, 303)), Keep((97, 292, 98, 293)),
        Fill((18, 257, 105, 316), PRAIRIE_RED, holes_only=True),
    ]),
    # RUMBLE painted on the canyon wall: the Russian word shows a little of the wall, the rest is the plain wall
    # colour (the rock at the lower left, same dark colour, is left alone).
    Clean("LooseSprites/Movies@21,334,23,9", [
        Vote((20, 334, 44, 342), inks=(CANYON_INK,)),
        Vote((26, 342, 44, 343), inks=(CANYON_INK,)),
        Fill((20, 334, 44, 343), CANYON, holes_only=True),
    ]),
    # THE END: the Prairie King end card, letters on flat red between two stars (kept).
    Clean("LooseSprites/Movies@404,335,82,28", [
        Fill((429, 335, 466, 363), PRAIRIE_RED),
    ]),
    # The bird's cry SQWAAA (the inventory rect held only SQW: image_areas_e.RECT_FIXES): black letters on the
    # green meadow; the speech tick marks under it stay.
    Clean("LooseSprites/Movies@428,393,14,6", [
        Hole((428, 393, 454, 400), ((0, 0, 0, 255),)),
        Fill((428, 393, 454, 400), MEADOW, holes_only=True),
    ], revised="the whole cry SQWAAA is removed (the area held only SQW; its rect is fixed in image_areas_e)"),
    # Natural Wonders: black letters with a khaki shade on the pale paper band; the wind swirls stay.
    Clean("LooseSprites/Movies@19,773,85,25", [
        Hole((19, 773, 104, 798), WONDER_INK),
        Fill((19, 773, 104, 798), WONDER_PAPER, holes_only=True),
    ]),
    # It Howls in the Rain: dripping blue letters over a dark ground with diagonal rain streaks, the umbrella
    # below. The Russian title uncovers some ground; the rest is plain ground.
    Clean("LooseSprites/Movies@16,896,90,50", [
        Vote((16, 896, 106, 957), inks=RAIN_INK),
        Fill((16, 896, 106, 957), RAIN_GROUND, holes_only=True),
    ], uncertain="rain streaks under the letters"),
]

# SHLORP, the sound of a scene (twice, the second 9 px right and 44 px down): pale letters on the flat rust
# ground, rows 322-328, and the drips that hang from them (rows 329-332: one to four pale pixels under each letter).
# The first restart (2026-12-08) kept the drips as decoration; the owner (2026-12-09) wants them gone from the clean
# base, because the new word draws its own drips under its own letters (tools/image_e2_restart.py), so every pale
# pixel in the box is removed, letters and drips.
SHLORP_INK, SHLORP_GROUND = (229, 183, 167, 255), (155, 74, 45, 255)
RECIPES += [
    Clean(f"LooseSprites/Movies@{331 + dx},{322 + dy},28,12", [
        Hole((331 + dx, 322 + dy, 359 + dx, 334 + dy), (SHLORP_INK,)),
        Fill((331 + dx, 322 + dy, 359 + dx, 334 + dy), SHLORP_GROUND, holes_only=True),
    ], revised="the drips under the letters are removed as well (owner, 2026-12-09): the new word draws its own")
    for dx, dy in ((0, 0), (9, 44))
]

# Exploring Our Vibrant World: the dark letters (with a grey shade) on the flat cream plate of the movie poster's
# title. The plate's dark frame has the letters' colour, so only the plate's inside (x 33-89, y 804-823; the frame
# and its rounded corners are outside) loses its dark and grey pixels. Every pixel there is a letter or the plate,
# so the plate's colour fills them (owner review 2026-12-09: the card had no clean base, so its picks could not ship).
EXPLORE_INKS = ((26, 22, 16, 255), (150, 150, 120, 255))
RECIPES += [
    Clean("LooseSprites/Movies@34,805,55,18", [
        Hole((33, 804, 90, 824), EXPLORE_INKS),
        Fill((33, 804, 90, 824), (40, 814), holes_only=True),
    ], revised="new clean base: the plate without any letter pixel (the same plate every earlier render drew on)"),
]
