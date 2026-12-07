"""Clean-base recipes (tools/image_clean.py) for Minigames (jojacorps, Xb1ProfileButton)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from image_clean import (ALL_LANGS, Clean, Cols, Copy, Fill, Hole, Inpaint, Keep, Line, Pixels, Rows, Tile,  # noqa: F401
                         Vote, Work, pixels_of, seasonal)


def grey(c) -> bool:
    return c[0] == c[1] == c[2]


@dataclass
class GreyVote:
    """The jojacorps walls are pure grey and every letter on them is tinted (blue, green), even where blended into
    the lamp glow: each non-grey English pixel of ``box`` takes the commonest grey value the variants have there,
    or becomes a hole when every variant has a letter on it."""
    box: tuple
    langs: tuple = ALL_LANGS

    def apply(self, w: Work) -> None:
        vs = [px for _, px in w.variants(self.langs)]
        for p in pixels_of(self.box):
            if grey(w.px[p]):
                continue
            votes = Counter(v[p] for v in vs if grey(v[p]))
            if votes:
                w.set(p, votes.most_common(1)[0][0])
            else:
                w.holes.add(p)


@dataclass
class OffWall:
    """Holes: the pixels of ``box`` that stand out from the smooth wall gradient around them (tinted, or more than
    ``thresh`` levels off the median of their 7x7 neighbourhood): the letters."""
    box: tuple
    thresh: int = 4

    def apply(self, w: Work) -> None:
        en = w.en.load()
        for x, y in pixels_of(self.box):
            c = en[x, y]
            around = sorted(en[q][0] for q in pixels_of((x - 3, y - 3, x + 4, y + 4)))
            if not grey(c) or abs(c[0] - around[len(around) // 2]) > self.thresh:
                w.holes.add((x, y))


@dataclass
class GreyFill:
    """Holes in ``box`` on a smooth grey gradient (the lamp glow): the inverse-distance mean of the nearest known
    pixels left, right, above and below, snapped to the nearest grey level the known pixels around already use."""
    box: tuple
    reach: int = 12

    def apply(self, w: Work) -> None:
        todo = [p for p in pixels_of(self.box) if p in w.holes]
        known = lambda q: q not in w.holes and 0 <= q[0] < w.img.width and 0 <= q[1] < w.img.height  # noqa: E731
        fills = {}
        for x, y in todo:
            num = den = 0.0
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                for d in range(1, self.reach + 1):
                    q = (x + dx * d, y + dy * d)
                    if known(q):
                        num += w.px[q][0] / d
                        den += 1 / d
                        break
            levels = {w.px[q][0] for q in pixels_of((x - 6, y - 6, x + 7, y + 7)) if known(q) and grey(w.px[q])}
            if den and levels:
                v = num / den
                lv = min(levels, key=lambda g: abs(g - v))
                fills[(x, y)] = (lv, lv, lv, 255)
        for p, c in fills.items():
            w.set(p, c)


# Xb1ProfileButton: the same wooden sign twice (normal, then hover in lighter colours), the label in one red with
# a softer red edge, over a plain plate with a darker vignette; every variant draws the same plate and creature.
PROFILE_INKS = ((206, 82, 82, 255), (219, 128, 83, 255),      # normal: letters, their edge
                (239, 115, 115, 255), (255, 168, 123, 255))   # hover

RECIPES: list[Clean] = [
    Clean("Minigames/Xb1ProfileButton@0,187,74,116", [
        Vote((7, 195, 66, 224), inks=PROFILE_INKS, only_ink=True),
        Vote((7, 253, 66, 282), inks=PROFILE_INKS, only_ink=True),
        # the vignette at the plate's corners and right edge is in the letter-edge colour in every variant: art
        Keep((7, 195, 66, 224)), Keep((7, 253, 66, 282)),
    ]),
    # the wall panel under the lamps: the "Joja" wordmark (rows 38-67) is a brand, not translated, and stays with
    # the sparkle mark; the slogan under it (rows 68-76, tinted letters on the grey glow) and the labels beside the
    # green and red lamps go. The slogan's glow comes from the variants (grey where they have no letter), the rest
    # is interpolated along the gradient; both lamps stay.
    Clean("Minigames/jojacorps@182,38,87,70", [
        GreyVote((182, 68, 262, 78)),
        # the "w" dips into the green lamp's halo: mirror the halo's left side over it
        Copy((189, 86, 193, 92), (202, 86), flip=True),
        Hole((205, 84, 222, 93), colours=((216, 216, 216, 255),)),
        Hole((245, 84, 262, 93), colours=((84, 84, 84, 255),)),
        Fill((205, 84, 262, 93), (119, 119, 119, 255), holes_only=True),
        GreyFill((182, 68, 262, 78)),
    ], revised="the Joja wordmark (a brand) stays; only the slogan and the lamp labels are removed"),
    # the folder label on the flat teal desktop
    Clean("Minigames/jojacorps@238,256,16,5", [
        Hole((238, 256, 254, 261), colours=((77, 112, 109, 255),)),
        Fill((238, 256, 254, 261), (128, 188, 183, 255), holes_only=True),
    ]),
    # the active taskbar tab: grey letters on a flat white tab
    Clean("Minigames/jojacorps@121,266,30,5", [
        Hole((120, 267, 141, 270), colours=((104, 104, 104, 255),)),
        Fill((120, 267, 141, 270), (239, 239, 239, 255), holes_only=True),
    ]),
    # the green lamp on and off, each with the first letter of its label cut off by the plate's edge: the same
    # lamp and halo as on the wall panel; the halo's left side mirrored over the first letter, flat grey elsewhere
    Clean("Minigames/jojacorps@426,582,32,14", [
        Copy((427, 586, 430, 592), (439, 586), flip=True),
        Hole((454, 586, 458, 593), colours=((216, 216, 216, 255), (118, 120, 118, 255))),
        Fill((454, 586, 458, 593), (119, 119, 119, 255), holes_only=True),
    ]),
    # the office wall slogans: light letters (and the bluish Joja wordmark) on a smooth lamp-lit gradient; the
    # variants render the gradient slightly differently and some shade their letters, so the wall is interpolated
    # from the English pixels around the letters (matches the Russian wall within one grey level)
    Clean("Minigames/jojacorps@267,609,191,36", [OffWall((267, 609, 458, 645)), GreyFill((267, 609, 458, 645))]),
    Clean("Minigames/jojacorps@779,617,187,18", [OffWall((779, 617, 966, 635)), GreyFill((779, 617, 966, 635))]),
    # the pink note stuck on the fired worker's desk: black letters on flat pink (its pins, shadow and the desk's
    # Joja plate stay)
    Clean("Minigames/jojacorps@509,743,82,25", [
        Hole((509, 750, 555, 762), colours=((0, 0, 0, 255),)),
        Fill((509, 750, 555, 762), (145, 77, 102, 255), holes_only=True),
    ]),
]
