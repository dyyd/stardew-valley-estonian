"""The game's own fonts as 1x pixel letters, and finding out whether an image area is lettered in one of them.

Many images are lettered with a game font rather than drawn by hand (the controller maps use SmallFont). For those
the Estonian text is set in the same font, so the image matches the in-game text: ä ö ü õ are the font's own
glyphs, š ž the ones ``tools/make_glyphs.py`` builds for Font Smasher (the same shapes the game shows in texts).

Fonts (from the unpacked content):

- ``SmallFont`` and ``SpriteFont1`` (``Fonts/<name>.png`` + ``.json``): drawn at 2x / 3x pixel scale in their atlas,
  so they are scaled down to 1x by that factor (``make_glyphs.run_gcd``). ``tinyFont`` is smooth art, not pixel
  letters, and is left out.
- ``SpriteText`` (``LooseSprites/font_bold.png``): 8x16 cells at 1x, ink with a shade.

A glyph is ``(x, y) -> RGBA`` with rows relative to the baseline (0 = the bottom row of "A"). ``match`` compares a
line of an image with a font: it lays the English line out in the font, letter by letter like the image (glyph
boxes ``spacing`` apart), and checks how many pixels of the image's letter shapes it reproduces.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import make_glyphs as mg
from PIL import Image

Px = dict[tuple[int, int], tuple]
WHITE = (255, 255, 255, 255)


@dataclass
class GameFont:
    name: str
    glyphs: dict[str, Px] = field(default_factory=dict)
    space: int = 3

    def has(self, ch: str) -> bool:
        return ch in self.glyphs or ch == " "

    def mask(self, ch: str) -> set[tuple[int, int]]:
        return set(self.glyphs[ch])


def _downscale(img: Image.Image, unit: int) -> Image.Image:
    if unit <= 1:
        return img
    return img.resize((max(1, img.width // unit), max(1, img.height // unit)), Image.NEAREST)


def _px(img: Image.Image, top: int) -> Px:
    """Opaque pixels of ``img`` with rows offset by ``top`` (so row 0 is the baseline), x from the left edge."""
    p = img.load()
    out = {(x, y + top): p[x, y] for y in range(img.height) for x in range(img.width) if p[x, y][3] > 96}
    if not out:
        return {}
    x0 = min(x for x, _ in out)
    return {(x - x0, y): c for (x, y), c in out.items()}


def load_spritefont(content: Path, file_name: str, extra: str = "šžŠŽ") -> GameFont:
    font = mg.load_spritefont(content, file_name)
    unit = mg.run_gcd(font.glyph_image("s"))
    out = GameFont(file_name)
    base = font.baseline
    for ch, g in font.glyphs.items():
        img = font.glyph_image(ch)
        if img.width == 0 or img.height == 0:
            continue
        top = g["Cropping"]["Y"] - base  # rows above the baseline are negative
        small = _downscale(img, unit)
        px = _px(small, top // unit + 1)
        if px:
            out.glyphs[ch] = px
    made, _ = mg.sprite_glyphs(font, extra)
    for g in made:
        small = _downscale(g.image, unit)
        px = _px(small, -(g.above_baseline // unit) - small.height + 1)
        if px:
            out.glyphs[g.char] = px
    sp = font.glyphs.get(" ")
    if sp:
        out.space = max(2, round(sp["WidthIncludingBearings"] / unit))
    return out


def load_spritetext(content: Path, extra: str = "šžŠŽ") -> GameFont:
    sheet = Image.open(content / "LooseSprites" / "font_bold.png").convert("RGBA")
    out = GameFont("SpriteText")
    base = 14  # bottom row of "A" in its 16-row cell (row 15 is the shade)
    for code in range(33, 0x17F):
        ch = chr(code)
        cell = mg.bold_cell(sheet, ch)
        if cell is None:
            continue
        px = _px(cell, -base)
        if px:
            out.glyphs[ch] = px
    made, _ = mg.bold_glyphs(sheet, extra)
    for g in made:
        px = _px(g.image, -base)
        if px:
            out.glyphs[g.char] = px
    out.space = 4
    return out


def load_all(content: Path) -> list[GameFont]:
    fonts = []
    for name in ("SmallFont", "SpriteFont1"):
        if (content / "Fonts" / f"{name}.json").exists():
            fonts.append(load_spritefont(content, name))
    if (content / "LooseSprites" / "font_bold.png").exists():
        fonts.append(load_spritetext(content))
    return fonts


def shape(px: Px, ink: tuple | None = None) -> set[tuple[int, int]]:
    """The letter shape: the pixels of the ink colour (the commonest), or all pixels when ``ink`` is None."""
    return set(px) if ink is None else {p for p, c in px.items() if c == ink}


def layout(font: GameFont, text: str, spacing: int, space: int | None = None) -> tuple[set[tuple[int, int]], int]:
    """The shape of ``text`` set in the font with glyph boxes ``spacing`` apart; (pixels, width)."""
    out: set[tuple[int, int]] = set()
    x = 0
    prev = False
    for ch in text:
        if ch == " ":
            x += font.space if space is None else space
            prev = False
            continue
        g = font.glyphs.get(ch)
        if g is None:
            continue
        if prev:
            x += spacing
        w = max(gx for gx, _ in g) + 1
        out |= {(x + gx, gy) for gx, gy in g}
        x += w
        prev = True
    return out, x


def match_glyphs(font: GameFont, letters: dict[str, set[tuple[int, int]]]) -> float:
    """Share of the letters (char -> shape relative to the baseline, x from 0) the font draws exactly so (the font
    glyph's opaque pixels, or the pixels of its main colour)."""
    if not letters:
        return 0.0
    hit = 0
    for ch, s in letters.items():
        g = font.glyphs.get(ch)
        if g is None:
            continue
        main = max(set(g.values()), key=list(g.values()).count)
        cands = [set(g), {p for p, c in g.items() if c == main}]
        for c in cands:
            if not c:
                continue
            x0 = min(x for x, _ in c)
            c = {(x - x0, y) for x, y in c}
            if c == s:
                hit += 1
                break
            # allow the image to sit a row higher or lower than the font's baseline
            if any({(x, y + d) for x, y in c} == s for d in (-1, 1)):
                hit += 1
                break
    return hit / len(letters)


def best_font(fonts: list[GameFont], letters: dict[str, set[tuple[int, int]]], need: float = 0.6) -> GameFont | None:
    """The font that draws at least ``need`` of the letters exactly (and at least 2 of them), or None."""
    best, score = None, 0.0
    for f in fonts:
        s = match_glyphs(f, letters)
        if s > score:
            best, score = f, s
    if best is None or score < need or round(score * len(letters)) < 2:
        return None
    return best


def iou(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a or b else 0.0


def match_line(fonts: list[GameFont], text: str, shape: set[tuple[int, int]], spacing: int,
               need: float = 0.8) -> GameFont | None:
    """The font whose layout of ``text`` best overlaps ``shape`` (the line's pixels, x from its left edge, rows
    from its baseline), trying the line's own letter spacing and the neighbouring ones and a row up or down;
    None below ``need`` (intersection over union)."""
    best, score = None, 0.0
    for f in fonts:
        if not all(f.has(c) for c in text):
            continue
        for sp in {spacing, max(0, spacing - 1), spacing + 1}:
            lay, _ = layout(f, text, sp)
            if not lay:
                continue
            x0 = min(x for x, _ in lay)
            for dy in (-1, 0, 1):
                s = iou({(x - x0, y + dy) for x, y in lay}, shape)
                if s > score:
                    best, score = f, s
    return best if score >= need else None


@dataclass
class Found:
    """An English word found in an image, set in ``font`` with ``spacing``: its pixels (absolute) in ``colour``,
    the left x and baseline row, and the shade drawn with it (offset -> colour)."""
    word: str
    font: GameFont
    spacing: int
    colour: tuple
    x: int
    base: int
    pixels: set
    shade: dict


def colour_sets(img: Image.Image, box: tuple[int, int, int, int]) -> dict[tuple, set]:
    px = img.load()
    out: dict[tuple, set] = {}
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            c = px[x, y]
            if c[3]:
                out.setdefault(c, set()).add((x, y))
    return out


def find_word(font: GameFont, word: str, sets: dict[tuple, set], spacings=(0, 1, 2), clean: float = 0.85,
              limit: int = 4000) -> list[Found]:
    """Every place where ``word`` set in the font is drawn exactly in one colour: all its pixels have that colour
    and at least ``clean`` of the other pixels of its bounding box don't (a word, not a solid patch)."""
    out = []
    for sp in spacings:
        lay, w = layout(font, word, sp)
        if len(lay) < 4:
            continue
        x0 = min(x for x, _ in lay)
        tmpl = sorted((x - x0, y) for x, y in lay)
        ys = [y for _, y in tmpl]
        bbox = [(x, y) for x in range(w) for y in range(min(ys), max(ys) + 1) if (x, y) not in set(tmpl)]
        ax, ay = tmpl[0]
        for colour, pts in sets.items():
            if len(pts) < len(tmpl) or len(pts) > limit * 4:
                continue
            for (px, py) in pts:
                ox, oy = px - ax, py - ay
                if all((ox + x, oy + y) in pts for x, y in tmpl):
                    other = sum((ox + x, oy + y) in pts for x, y in bbox)
                    if bbox and other > (1 - clean) * len(bbox):
                        continue
                    pix = {(ox + x, oy + y) for x, y in tmpl}
                    out.append(Found(word, font, sp, colour, ox, oy, pix, {}))
    return out


def find_shade(found: Found, img: Image.Image) -> dict:
    """Offsets (one pixel around) at which the word's shape is repeated in one other colour: its drop shade or
    outline, as offset -> colour."""
    px = img.load()
    shade = {}
    for dx, dy in ((1, 0), (0, 1), (1, 1), (-1, 0), (0, -1), (-1, 1)):
        moved = [(x + dx, y + dy) for x, y in found.pixels if (x + dx, y + dy) not in found.pixels]
        if not moved:
            continue
        cols = [px[p] for p in moved if 0 <= p[0] < img.width and 0 <= p[1] < img.height]
        if not cols:
            continue
        c, n = max(((c, cols.count(c)) for c in set(cols)), key=lambda t: t[1])
        if n >= 0.9 * len(cols) and c != found.colour:
            shade[(dx, dy)] = c
    return shade


def load_cached(content: Path, cache: dict = {}) -> list[GameFont]:  # noqa: B006 (deliberate per-process cache)
    key = str(content)
    if key not in cache:
        cache[key] = load_all(Path(content))
    return cache[key]


def dump(font: GameFont, ch: str) -> str:
    g = font.glyphs[ch]
    xs, ys = [x for x, _ in g], [y for _, y in g]
    return "\n".join(f"{y:3d} " + "".join("#" if (x, y) in g else "." for x in range(max(xs) + 1))
                     for y in range(min(ys), max(ys) + 1))


if __name__ == "__main__":  # python tools/game_fonts.py CONTENT FONT CHARS
    import sys
    fs = {f.name: f for f in load_all(Path(sys.argv[1]).expanduser())}
    for c in sys.argv[3]:
        print(c)
        print(dump(fs[sys.argv[2]], c))
    print(json.dumps({n: len(f.glyphs) for n, f in fs.items()}))
