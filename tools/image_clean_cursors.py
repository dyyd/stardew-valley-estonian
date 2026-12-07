"""Clean-base recipes (tools/image_clean.py) for LooseSprites areas other than Movies (Cursors, Billboard, ControllerMaps, JojaCDForm, MobileAtlas)."""

from __future__ import annotations

from dataclasses import dataclass

from image_clean import Clean, Cols, Copy, Fill, Hole, Inpaint, Keep, Line, Pixels, Rows, Tile, Vote, seasonal  # noqa: F401

CLEAR = (0, 0, 0, 0)


LEADER_NOTE = ("the dots after the word are a form leader whose length every variant sets to its word, so they "
               "are removed up to the price and redrawn with the Estonian word")


def recolour(box, inks, colour) -> list:
    """The pixels of the letter colours ``inks`` in ``box`` become ``colour`` (letters on a flat plate)."""
    return [Hole(box, tuple(inks)), Fill(box, colour, holes_only=True)]


@dataclass
class Panel:
    """A flat plate with an outline (a speech bubble): per row of ``box``, the plate runs from the first to the
    last ``paper`` pixel any variant has on that row (the outline is the same in every variant, the letters are
    not), and every ``ink`` pixel inside it becomes ``paper``."""
    box: tuple
    ink: tuple
    paper: tuple
    langs: tuple = ("en", "de-DE", "fr-FR", "es-ES", "pt-BR", "it-IT", "tr-TR", "hu-HU", "ru-RU", "zh-CN",
                    "ja-JP", "ko-KR")

    def apply(self, w) -> None:
        ink, paper = w.colour(self.ink), w.colour(self.paper)
        vs = [px for _, px in w.variants(self.langs)]
        x0, y0, x1, y1 = self.box
        for y in range(y0, y1):
            xs = [x for x in range(x0, x1) if any(v[x, y] == paper for v in vs)]
            if not xs:
                continue
            for x in range(min(xs), max(xs) + 1):
                if w.px[x, y] == ink:
                    w.set((x, y), paper)


# --- ControllerMaps: five maps of labels around a controller picture --------------------------------------------
# Every label is one dark brown ink (only the labels use it) on the flat tan paper; the white leader lines and the
# controller are other colours and stay. The separators between stacked labels are ink too, but they are lines:
# horizontal ink runs of 12 px or more stay. Every letter pixel becomes the flat paper: English keeps the paper
# flat around its labels, even where they reach into the textured border (the variants, whose labels sit
# elsewhere, have the texture there, so they are not used).
CM_INK = (52, 41, 27, 255)
CM_PAPER = (237, 187, 122, 255)


@dataclass
class ControllerLabels:
    box: tuple
    min_run: int = 12

    def apply(self, w) -> None:
        x0, y0, x1, y1 = self.box
        for y in range(y0, y1):
            x = x0
            while x < x1:
                if w.px[x, y] != CM_INK:
                    x += 1
                    continue
                e = x
                while e < x1 and w.px[e, y] == CM_INK:
                    e += 1
                if e - x < self.min_run:  # letters; a longer run is a separator line
                    for i in range(x, e):
                        w.set((i, y), CM_PAPER)
                x = e


def controller_map(box) -> list:
    return [ControllerLabels(box)]


# --- Cursors ---------------------------------------------------------------------------------------------------

# Calico Jack machine: three blank buttons (letters on the button face) and no "CALICO SPIN" title.
CALICO = [
    *recolour((443, 388, 471, 395), [(68, 18, 28, 255), (177, 78, 5, 255)], (216, 126, 0, 255)),  # BET 10
    *recolour((443, 401, 476, 408), [(68, 18, 40, 255), (177, 38, 5, 255)], (216, 76, 0, 255)),  # BET 100
    *recolour((443, 414, 470, 421), [(68, 18, 28, 255), (177, 78, 5, 255)], (216, 126, 0, 255)),  # DONE
    Fill((442, 426, 495, 435), CLEAR),  # the title (letters on the transparent sheet)
]

# Fishing tutorial board: the dark plate inside the orange frame, letters and their separator lines gone.
FISHING_BOARD = [Fill((648, 1334, 688, 1395), (0, 10, 29, 255))]

# Prairie King pause board: the tan plate; the W/A/S/D and arrow keys stay, the SPACE key cap is blank.
PRAIRIE_KEYS = [
    Fill((353, 1673, 431, 1678), (242, 188, 82, 255)),  # MOVE, SHOOT
    Fill((397, 1684, 416, 1689), (242, 188, 82, 255)),  # ITEM
    Fill((368, 1683, 396, 1688), (234, 222, 233, 255)),  # the SPACE key cap
]

# Prairie King speech bubbles: the variants that keep the English bubble outline (de, fr, it and tr reshape a
# corner or two around their longer words).
BUBBLE_LANGS = ("en", "es-ES", "pt-BR", "hu-HU", "ru-RU", "zh-CN", "ja-JP", "ko-KR")

# Hat mouse banner: the pale cloth, its fold and frayed edge are the same in the variants with the same banner.
HATS = [
    Vote((605, 1966, 627, 1982), inks=((201, 82, 82, 255), (255, 178, 178, 255)),
         langs=("en", "de-DE", "hu-HU", "ja-JP", "ko-KR")),
    Fill((605, 1966, 627, 1982), (242, 238, 232, 255), holes_only=True),
]

# The banner's length differs between languages: wider banners (it-IT and ru-RU from x 602, fr-FR from x 600,
# tr-TR from x 600 and two rows taller) are offered as alternative bases, each copied from its variant (the box
# where that variant differs from English) with its letters removed the same way, so the text step can pick the
# narrowest that fits. es-ES draws a different (hanging) sign and is left out.
HAT_INKS = ((201, 82, 82, 255), (255, 178, 178, 255))
HAT_WIDER = (("it-IT", (602, 1963, 626, 1980)), ("ru-RU", (602, 1964, 626, 1980)),
             ("fr-FR", (600, 1964, 627, 1982)), ("tr-TR", (600, 1962, 630, 1982)))


def hats_from(lang: str, box) -> list:
    return [Copy(box, box[:2], lang=lang), Hole(box, HAT_INKS), Inpaint(box)]


RECIPES: list[Clean] = [
    # Pierre's poster on the billboard: the paper is flat with a darker right edge; letters (grey, the coloured
    # PIERRE'S, the tan anti-alias pixels) become paper, the right edge column is drawn back over the S.
    Clean("LooseSprites/Billboard@275,114,53,76", [
        *recolour((291, 139, 327, 189), [(87, 87, 87, 255), (201, 149, 100, 255), (167, 81, 33, 255),
                                         (47, 119, 33, 255), (190, 145, 40, 255), (81, 33, 119, 255),
                                         (33, 111, 119, 255), (119, 33, 72, 255)], (240, 207, 171, 255)),
        Line((327, 139), (327, 188), (201, 149, 100, 255)),
    ]),
    Clean("LooseSprites/ControllerMaps@17,10,477,269", controller_map((17, 10, 494, 279))),
    Clean("LooseSprites/ControllerMaps@21,298,479,269", controller_map((21, 298, 500, 567))),
    Clean("LooseSprites/ControllerMaps@13,583,233,249", controller_map((13, 583, 246, 832))),
    Clean("LooseSprites/ControllerMaps@248,583,250,249", controller_map((248, 583, 498, 832))),
    Clean("LooseSprites/ControllerMaps@21,874,481,269", controller_map((21, 874, 502, 1143))),
    # "Bundle Complete!": letters on the transparent sheet; the p's descender ends in a single darker shadow pixel.
    Clean("LooseSprites/Cursors@128,1367,127,14",
          recolour((128, 1367, 255, 1381), [(0, 96, 160, 255), (0, 255, 225, 255), (20, 0, 127, 255)], CLEAR),
          revised="the shadow pixel under the p's descender is removed too"),
    Clean("LooseSprites/Cursors@441,385,66,52", CALICO),
    Clean("LooseSprites/Cursors@645,1331,46,67", FISHING_BOARD,
          note="the separator lines under the instructions go with the letters (they move in every variant)"),
    Clean("LooseSprites/Cursors@353,1650,78,45", PRAIRIE_KEYS),
    # Prairie King boss bubble: the pale bubble inside its outline.
    Clean("LooseSprites/Cursors@608,1730,32,28", [Panel((606, 1729, 642, 1760), (88, 29, 43, 255),
                                                        (234, 222, 233, 255), langs=BUBBLE_LANGS)]),
    # Prairie King title logo: letters on the transparent sheet.
    Clean("LooseSprites/Cursors@129,1744,95,66",
          recolour((129, 1744, 224, 1810), [(120, 44, 115, 255), (188, 51, 74, 255), (234, 222, 233, 255)],
                   CLEAR)),
    # "THE END": letters on the transparent sheet (the stars around it stay).
    Clean("LooseSprites/Cursors@238,1759,35,20",
          recolour((246, 1760, 263, 1779), [(242, 188, 82, 255), (188, 51, 74, 255), (88, 29, 43, 255)], CLEAR)),
    # Prairie King outlaw: two speech bubbles.
    Clean("LooseSprites/Cursors@576,1793,62,30", [
        Panel((574, 1792, 608, 1824), (88, 29, 43, 255), (234, 222, 233, 255), langs=BUBBLE_LANGS),
        Panel((608, 1792, 642, 1824), (88, 29, 43, 255), (234, 222, 233, 255), langs=BUBBLE_LANGS),
    ]),
    # Fishing "HIT!": letters on the transparent sheet.
    Clean("LooseSprites/Cursors@610,1912,76,32", [Fill((610, 1912, 686, 1944), CLEAR)]),
    Clean("LooseSprites/Cursors@600,1960,46,22", HATS,
          revised="wider banners from the official variants are offered as alternative bases"),
    *(Clean("LooseSprites/Cursors@600,1960,46,22", hats_from(lang, box),
            variant=f"{lang} banner, from x {box[0]}", revised="alternative: a wider banner")
      for lang, box in HAT_WIDER),
    # Joja form: the rows' dark blue letters (and dot leaders) on white paper.
    # The dot leader from the word to the price is set to the word's length in every variant (a longer word, a
    # shorter leader), so it goes with the word up to the price; the text step redraws it (TextArea.leader).
    Clean("LooseSprites/JojaCDForm@23,56,54,16",
          recolour((23, 56, 77, 72), [(93, 90, 158, 255)], (255, 255, 255, 255))
          + recolour((77, 68, 101, 69), [(93, 90, 158, 255)], (255, 255, 255, 255)),
          note=LEADER_NOTE, revised="the dot leader is removed up to the price"),
    Clean("LooseSprites/JojaCDForm@172,87,80,15",
          recolour((172, 87, 252, 102), [(93, 90, 158, 255)], (255, 255, 255, 255))
          + recolour((252, 98, 270, 99), [(93, 90, 158, 255)], (255, 255, 255, 255)),
          note=LEADER_NOTE, revised="the dot leader is removed up to the price"),
    Clean("LooseSprites/JojaCDForm@24,89,122,13",
          recolour((24, 89, 146, 102), [(93, 90, 158, 255)], (255, 255, 255, 255))),
    Clean("LooseSprites/JojaCDForm@23,116,122,24",
          recolour((23, 116, 145, 140), [(93, 90, 158, 255)], (255, 255, 255, 255))),
    # Mobile fishing tutorial board: as the Cursors one.
    Clean("LooseSprites/MobileAtlas_manually_made@181,2,45,65", [Fill((183, 4, 223, 65), (0, 10, 29, 255))],
          note="the separator lines under the instructions go with the letters (they move in every variant)"),
]
