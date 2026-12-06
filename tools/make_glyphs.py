"""Build the Font Smasher glyph bundle (š ž Š Ž „ “ ” … –) from the locally unpacked vanilla fonts.

Usage (from the repo root):
    uv run python tools/make_glyphs.py [--content CONTENT_UNPACKED] [--out src/sdvet/pack_assets/glyphs]

Needs the unpacked game content (StardewXnbHack output): ``Fonts/SpriteFont1``, ``Fonts/SmallFont``,
``Fonts/tinyFont`` (``.png`` + ``.json``) and ``LooseSprites/font_bold.png`` / ``font_colored.png``. Every new glyph
is cut and recombined from vanilla glyphs of the same font, so the output is derived game art: it is written to a
gitignored directory and never committed. The bundle holds:

- ``font_bold.png`` / ``font_colored.png``: one row of 8x16 SpriteText cells (plain dialogue font and the white,
  tinted mail font), both in the same order;
- ``SpriteFont1.png`` / ``SmallFont.png`` / ``TinyFont.png``: the new glyphs at the atlas's own scale (white, tinted
  when drawn);
- ``glyphs.json``: a list of Content Patcher patches: one ``Load`` per texture (target ``{{ModId}}/Glyphs/<name>``)
  and ``EditData`` patches on ``ichortower.FontSmasher/BoldFont|SpriteFont1|SmallFont|TinyFont``. ``FromFile`` is
  relative to the bundle directory and no patch has a ``When``; the pack build adds both the path prefix and the
  conditions. Upper-case glyphs get their own patch per asset, because Content Patcher reads keys case-insensitively.

A glyph the vanilla font already has is left alone (and reported): vanilla SpriteText has ``–`` and the vanilla
SpriteFonts have ``„ “ ” …``.

How each glyph is derived (see ``bold_glyphs`` and ``sprite_glyphs``):

- ``š ž Š Ž``: the vanilla letter plus a caron. SpriteText reuses the two-row mark the game draws on ``ğ``/``Ğ``
  (it is V-shaped at this size); SpriteFonts flip the circumflex of ``â``/``Â`` upside down. The gap between mark
  and letter is the donor's.
- ``„``: two of the font's commas side by side, on the comma's position.
- ``”``: the same comma shapes (SpriteText: its curly ``’``) at quote height; ``“`` is that pair turned 180°
  (SpriteText re-draws the drop shadow on the turned shape).
- ``…``: three periods, closer together than three typed periods.
- ``–`` (SpriteFonts only): the hyphen, widened by half, on the hyphen's position.

Advance widths follow the base glyph: SpriteFont glyphs copy the bearings of their base glyph, SpriteText glyphs use
the full 8 px cell like ``s``/``z``. Line height and the fonts' metrics are not touched.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from sdvet import paths

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "src" / "sdvet" / "pack_assets" / "glyphs"

FS = "ichortower.FontSmasher"
TEXTURE_TARGET = "{{ModId}}/Glyphs/%s"
# Font Smasher asset name -> vanilla file name under Fonts/
SPRITEFONTS = {"SpriteFont1": "SpriteFont1", "SmallFont": "SmallFont", "TinyFont": "tinyFont"}

BOLD_CHARS = "šžŠŽ„“”…–"
SPRITE_CHARS = "šžŠŽ„“”…–"

CELL_W, CELL_H = 8, 16
# SpriteText.getSourceRectForChar special cases (decompiled 1.6.15): char -> cell index
SPRITETEXT_SPECIAL = {
    "Œ": 96, "œ": 97, "Ğ": 102, "ğ": 103, "İ": 98, "ı": 99, "Ş": 100, "ş": 101, "’": 104, "Ő": 105, "ő": 106,
    "Ű": 107, "ű": 108, "ё": 560, "ґ": 561, "є": 562, "і": 563, "ї": 564, "ў": 565, "Ё": 512, "–": 464,
    "—": 465, "№": 466, "Ґ": 513, "Є": 514, "І": 515, "Ї": 516, "Ў": 517, "Ą": 576, "ą": 578, "Ć": 579,
    "ć": 580, "Ę": 581, "ę": 582, "Ł": 583, "ł": 584, "Ń": 585, "ń": 586, "Ź": 587, "ź": 588, "Ż": 589,
    "ż": 590, "Ś": 574, "ś": 575,
}
# SpriteText.getWidthOffsetForChar (vanilla): the advance is 8 + offset; Font Smasher's LeftRightPadding p overrides
# it with -p and also shifts the draw start left by p.
SPRITETEXT_WIDTH_OFFSET = {",": -2, ".": -2, "!": -1, "j": -1, "l": -1, "¡": -1, "i": -1, "ì": -1, "í": -1,
                           "î": -1, "ï": -1, "ı": -1, "^": -8, "$": 1, "ş": -1}
JUNIMO_DY = 224  # junimo glyphs sit 224 px below the Latin ones in font_bold

Px = tuple[int, int, int, int]


class GlyphError(ValueError):
    pass


# ---------------------------------------------------------------- image helpers


def transparent(size: tuple[int, int]) -> Image.Image:
    return Image.new("RGBA", size, (0, 0, 0, 0))


def pixels(img: Image.Image) -> list[Px]:
    p = img.load()
    return [p[x, y] for y in range(img.height) for x in range(img.width)]


def opaque_box(img: Image.Image) -> tuple[int, int, int, int] | None:
    """Bounding box (x0, y0, x1, y1) of the pixels with alpha > 0."""
    return img.getchannel("A").getbbox()


def overlay(dst: Image.Image, src: Image.Image, x: int, y: int, under: bool = False) -> None:
    """Copy the visible pixels of ``src`` onto ``dst`` at (x, y), clipped. ``under``: only into transparent pixels."""
    sp, dp = src.load(), dst.load()
    for sy in range(src.height):
        for sx in range(src.width):
            p = sp[sx, sy]
            dx, dy = x + sx, y + sy
            if p[3] == 0 or not (0 <= dx < dst.width and 0 <= dy < dst.height):
                continue
            if under and dp[dx, dy][3] != 0:
                continue
            dp[dx, dy] = p


def row_empty(img: Image.Image, y: int) -> bool:
    return all(img.getpixel((x, y))[3] == 0 for x in range(img.width))


def split_accent(img: Image.Image) -> tuple[Image.Image, int, int]:
    """Split a glyph with a mark on top: (mark cropped to its own box, its left x in ``img``, empty rows below it)."""
    box = opaque_box(img)
    if box is None:
        raise GlyphError("accent donor is empty")
    y = box[1]
    while y < img.height and not row_empty(img, y):
        y += 1
    mark_bottom = y
    while y < img.height and row_empty(img, y):
        y += 1
    if y >= img.height:
        raise GlyphError("accent donor has no letter below its mark")
    mark = img.crop((0, box[1], img.width, mark_bottom))
    mbox = opaque_box(mark)
    return mark.crop((mbox[0], 0, mbox[2], mark.height)), mbox[0], y - mark_bottom


def run_gcd(img: Image.Image) -> int:
    """Pixel-art scale of a glyph: the gcd of its opaque run lengths, rows and columns (1 for smoothed art)."""
    a = img.getchannel("A").load()
    g = 0
    for horizontal in (True, False):
        outer, inner = (img.height, img.width) if horizontal else (img.width, img.height)
        for o in range(outer):
            run = 0
            prev = None
            for i in range(inner + 1):
                v = (a[i, o] if horizontal else a[o, i]) if i < inner else None
                if i < inner and v == prev:
                    run += 1
                    continue
                if prev is not None and run:
                    g = math.gcd(g, run)
                prev, run = v, 1
    return g or 1


# ---------------------------------------------------------------- SpriteText (font_bold / font_colored)


def spritetext_cell(c: str) -> int:
    if c in SPRITETEXT_SPECIAL:
        return SPRITETEXT_SPECIAL[c]
    num = ord(c) - 32
    if 1008 <= num < 1040:
        num -= 528
    elif 1040 <= num < 1072:
        num -= 512
    return num


def cell_rect(index: int, sheet_width: int) -> tuple[int, int, int, int]:
    x, y = index * CELL_W % sheet_width, index * CELL_W // sheet_width * CELL_H
    return x, y, x + CELL_W, y + CELL_H


def bold_cell(sheet: Image.Image, c: str) -> Image.Image | None:
    """The 8x16 cell of ``c`` in a SpriteText sheet, or None when the sheet has no visible glyph there."""
    x0, y0, x1, y1 = cell_rect(spritetext_cell(c), sheet.width)
    if y1 > sheet.height:
        return None
    cell = sheet.crop((x0, y0, x1, y1))
    return cell if (opaque_box(cell) or c == " ") else None


def need_cell(sheet: Image.Image, c: str) -> Image.Image:
    cell = bold_cell(sheet, c)
    if cell is None:
        raise GlyphError(f"SpriteText sheet has no {c!r} glyph to derive from")
    return cell


def ink_colour(sheet: Image.Image) -> Px:
    """The glyph colour of a SpriteText sheet: the commonest colour of its 's'."""
    cell = need_cell(sheet, "s")
    return Counter(p for p in pixels(cell) if p[3]).most_common(1)[0][0]


def ink_centre(img: Image.Image, ink: Px) -> float:
    xs = [x for y in range(img.height) for x in range(img.width) if img.getpixel((x, y)) == ink]
    if not xs:
        raise GlyphError("glyph has no ink pixels")
    return sum(xs) / len(xs)


def bold_caron(sheet: Image.Image, base: str, donor: str, ink: Px) -> Image.Image:
    """``base`` plus the mark of ``donor`` (ğ/Ğ), with the donor's gap and centred on the base letter's ink."""
    base_img, donor_img = need_cell(sheet, base), need_cell(sheet, donor)
    mark, mark_x, gap = split_accent(donor_img)
    dbox = opaque_box(donor_img)
    body = donor_img.copy()
    body.paste((0, 0, 0, 0), (0, 0, CELL_W, dbox[1] + mark.height + gap))
    top = opaque_box(base_img)[1]
    y = top - gap - mark.height
    if y < 0:
        raise GlyphError(f"no room above {base!r} for the mark of {donor!r}")
    x = mark_x + round(ink_centre(base_img, ink) - ink_centre(body, ink))
    x = max(0, min(CELL_W - mark.width, x))
    out = base_img.copy()
    overlay(out, mark, x, y, under=True)
    return out


def columns(img: Image.Image) -> Image.Image:
    """``img`` cropped to its visible columns (full height kept)."""
    box = opaque_box(img)
    return img.crop((box[0], 0, box[2], img.height))


def repeat_in_cell(part: Image.Image, count: int, gap: int) -> Image.Image:
    """``count`` copies of ``part`` (full cell height) side by side. If they do not fit in 8 px they are
    right-aligned and the leftmost column (the drop shadow side) is clipped. Earlier copies win over later ones."""
    total = count * part.width + (count - 1) * gap
    start = (CELL_W - total + 1) // 2 if total <= CELL_W else CELL_W - total
    out = transparent((CELL_W, CELL_H))
    for i in range(count):
        overlay(out, part, start + i * (part.width + gap), 0, under=True)
    return out


def pair_gap(width: int, count: int) -> int:
    return 1 if count * width + count - 1 <= CELL_W else 0


def reshadow(ink_mask: set[tuple[int, int]], ink: Px, shadow: Px) -> Image.Image:
    """Draw an ink shape with the SpriteText drop shadow (one pixel left, and left-down), as on the vanilla ’."""
    out = transparent((CELL_W, CELL_H))
    for x, y in ink_mask:
        for sx, sy in ((x - 1, y), (x - 1, y + 1)):
            if (sx, sy) not in ink_mask and 0 <= sx < CELL_W and 0 <= sy < CELL_H:
                out.putpixel((sx, sy), shadow)
    for x, y in ink_mask:
        out.putpixel((x, y), ink)
    return out


def turned(cell: Image.Image, ink: Px) -> Image.Image:
    """The ink of ``cell`` turned 180° inside its own box, with the drop shadow drawn again."""
    pts = {(x, y) for y in range(cell.height) for x in range(cell.width) if cell.getpixel((x, y)) == ink}
    others = Counter(p for p in pixels(cell) if p[3] and p != ink)
    if not pts or not others:
        raise GlyphError("cannot turn a glyph without ink and shadow")
    x0, x1 = min(x for x, _ in pts), max(x for x, _ in pts)
    y0, y1 = min(y for _, y in pts), max(y for _, y in pts)
    return reshadow({(x0 + x1 - x, y0 + y1 - y) for x, y in pts}, ink, others.most_common(1)[0][0])


@dataclass
class BoldGlyph:
    char: str
    image: Image.Image
    base: str  # the vanilla char whose junimo glyph and width this one uses
    how: str


def bold_glyphs(sheet: Image.Image, chars: str = BOLD_CHARS) -> tuple[list[BoldGlyph], list[str]]:
    """New SpriteText cells for the chars in ``chars`` that ``sheet`` lacks; also returns the chars it already has."""
    ink = ink_colour(sheet)
    have = [c for c in chars if bold_cell(sheet, c) is not None]
    out: list[BoldGlyph] = []
    for c in chars:
        if c in have:
            continue
        if c in "šžŠŽ":
            base = {"š": "s", "ž": "z", "Š": "S", "Ž": "Z"}[c]
            donor = "Ğ" if c.isupper() else "ğ"
            out.append(BoldGlyph(c, bold_caron(sheet, base, donor, ink), base, f"{base} + caron from {donor}"))
        elif c == "„":
            comma = columns(need_cell(sheet, ","))
            out.append(BoldGlyph(c, repeat_in_cell(comma, 2, pair_gap(comma.width, 2)), ",", "two commas"))
        elif c == "”":
            q = columns(need_cell(sheet, "’"))
            out.append(BoldGlyph(c, repeat_in_cell(q, 2, pair_gap(q.width, 2)), '"', "two ’"))
        elif c == "“":
            q = columns(turned(need_cell(sheet, "’"), ink))
            out.append(BoldGlyph(c, repeat_in_cell(q, 2, pair_gap(q.width, 2)), '"', "two ’ turned 180°, shadow redrawn"))
        elif c == "…":
            dot = columns(need_cell(sheet, "."))
            out.append(BoldGlyph(c, repeat_in_cell(dot, 3, 0), ".", "three periods"))
        else:
            raise GlyphError(f"no SpriteText recipe for {c!r}")
    return out, have


def bold_sheet(glyphs: list[BoldGlyph]) -> Image.Image:
    img = transparent((CELL_W * max(1, len(glyphs)), CELL_H))
    for i, g in enumerate(glyphs):
        img.paste(g.image, (i * CELL_W, 0))
    return img


# ---------------------------------------------------------------- SpriteFonts


@dataclass
class SpriteFontData:
    json: dict
    image: Image.Image

    @property
    def glyphs(self) -> dict:
        return self.json["Glyphs"]

    @property
    def baseline(self) -> int:
        """Font Smasher's baseline: bottom of 'A' (BoundsInTexture.Height + Cropping.Y)."""
        a = self.glyphs.get("A")
        if a is None:
            raise GlyphError("font has no 'A' to find the baseline")
        return a["BoundsInTexture"]["Height"] + a["Cropping"]["Y"]

    def has(self, c: str) -> bool:
        return c in self.glyphs

    def glyph_image(self, c: str) -> Image.Image:
        g = self.glyphs.get(c)
        if g is None:
            raise GlyphError(f"font has no {c!r} glyph to derive from")
        b = g["BoundsInTexture"]
        return self.image.crop((b["X"], b["Y"], b["X"] + b["Width"], b["Y"] + b["Height"]))

    def bottom(self, c: str) -> int:
        """Distance of the glyph's bottom edge above the baseline (negative: below)."""
        g = self.glyphs[c]
        return self.baseline - (g["Cropping"]["Y"] + g["BoundsInTexture"]["Height"])

    def top(self, c: str) -> int:
        return self.glyphs[c]["Cropping"]["Y"]


def load_spritefont(content: Path, file_name: str) -> SpriteFontData:
    data = json.loads((content / "Fonts" / f"{file_name}.json").read_text(encoding="utf-8-sig"))
    img = Image.open(content / "Fonts" / f"{file_name}.png").convert("RGBA")
    return SpriteFontData(data, img)


@dataclass
class SpriteGlyph:
    char: str
    image: Image.Image
    above_baseline: int  # bottom edge above the baseline; negative = below
    lsb: float
    rsb: float
    how: str


def first_glyph(font: SpriteFontData, candidates: str) -> str:
    for c in candidates:
        if font.has(c):
            return c
    raise GlyphError(f"font has none of {candidates!r} to derive from")


def circumflex(font: SpriteFontData, upper: bool) -> tuple[str, Image.Image, int]:
    """(donor char, its circumflex, gap rows) from the first donor whose mark stands apart from its letter.
    Upper case prefers the capitals' mark and falls back to the lower-case one (tinyFont's Â touches its A)."""
    donors = ("ÂÊÔÛÎ" if upper else "") + "âêôûî"
    for donor in donors:
        if font.has(donor):
            try:
                mark, _, gap = split_accent(font.glyph_image(donor))
            except GlyphError:
                continue
            return donor, mark, gap
    raise GlyphError(f"font has no circumflex letter among {donors!r} to make a caron from")


def sprite_caron(font: SpriteFontData, base: str) -> SpriteGlyph:
    donor, mark, gap = circumflex(font, base.isupper())
    mark = mark.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    base_img = font.glyph_image(base)
    w = max(base_img.width, mark.width)
    out = transparent((w, mark.height + gap + base_img.height))
    out.paste(base_img, ((w - base_img.width) // 2, mark.height + gap))
    overlay(out, mark, (w - mark.width) // 2, 0)
    g = font.glyphs[base]
    return SpriteGlyph("", out, font.bottom(base), g["LeftSideBearing"], g["RightSideBearing"],
                       f"{base} + {donor}'s circumflex flipped")


def side_by_side(part: Image.Image, count: int, gap: int) -> Image.Image:
    out = transparent((count * part.width + (count - 1) * gap, part.height))
    for i in range(count):
        out.paste(part, (i * (part.width + gap), 0))
    return out


def inner_gap(img: Image.Image) -> int | None:
    """The widest run of empty columns between visible ones (the gap between the two marks of '"')."""
    a = img.getchannel("A").load()
    filled = [any(a[x, y] for y in range(img.height)) for x in range(img.width)]
    best, run, seen = None, 0, False
    for f in filled:
        if f:
            if seen and run:
                best = max(best or 0, run)
            seen, run = True, 0
        else:
            run += 1
    return best


def widen(img: Image.Image, width: int) -> Image.Image:
    """Stretch a horizontal bar to ``width`` by repeating its middle column."""
    if width <= img.width:
        return img.copy()
    mid = img.width // 2
    out = transparent((width, img.height))
    out.paste(img.crop((0, 0, mid, img.height)), (0, 0))
    col = img.crop((mid, 0, mid + 1, img.height))
    for x in range(mid, mid + width - img.width):
        out.paste(col, (x, 0))
    out.paste(img.crop((mid, 0, img.width, img.height)), (mid + width - img.width, 0))
    return out


def sprite_glyphs(font: SpriteFontData, chars: str = SPRITE_CHARS) -> tuple[list[SpriteGlyph], list[str]]:
    """New glyphs for the chars in ``chars`` the font lacks; also returns the chars it already has."""
    have = [c for c in chars if font.has(c)]
    unit = run_gcd(font.glyph_image("s"))
    out: list[SpriteGlyph] = []
    for c in chars:
        if c in have:
            continue
        if c in "šžŠŽ":
            g = sprite_caron(font, {"š": "s", "ž": "z", "Š": "S", "Ž": "Z"}[c])
        elif c in "„“”":
            comma = font.glyph_image(",")
            gap = inner_gap(font.glyph_image('"')) if font.has('"') else None
            pair = side_by_side(comma, 2, gap or unit)
            cg = font.glyphs[","]
            if c == "„":
                g = SpriteGlyph("", pair, font.bottom(","), cg["LeftSideBearing"], cg["RightSideBearing"], "two commas")
            else:
                q = font.glyphs[first_glyph(font, "\"'")]
                if c == "“":
                    pair = pair.transpose(Image.Transpose.ROTATE_180)
                top = q["Cropping"]["Y"]
                above = font.baseline - (top + pair.height)
                how = "two commas at quote height" + (", turned 180°" if c == "“" else "")
                g = SpriteGlyph("", pair, above, q["LeftSideBearing"], q["RightSideBearing"], how)
        elif c == "…":
            dot = font.glyph_image(".")
            dg = font.glyphs["."]
            g = SpriteGlyph("", side_by_side(dot, 3, dot.width), font.bottom("."), dg["LeftSideBearing"],
                            dg["RightSideBearing"], "three periods, one period apart")
        elif c == "–":
            hy = font.glyph_image("-")
            hg = font.glyphs["-"]
            width = max(hy.width + unit, round(hy.width * 1.5 / unit) * unit)
            g = SpriteGlyph("", widen(hy, width), font.bottom("-"), hg["LeftSideBearing"], hg["RightSideBearing"],
                            f"hyphen widened {hy.width}->{width} px")
        else:
            raise GlyphError(f"no SpriteFont recipe for {c!r}")
        g.char = c
        out.append(g)
    return out, have


def pack_row(images: list[Image.Image], pad: int = 2) -> tuple[Image.Image, list[tuple[int, int, int, int]]]:
    """Lay images out in one row, ``pad`` px apart. Returns the sheet and each image's (x, y, w, h)."""
    w = sum(i.width for i in images) + pad * (len(images) + 1)
    h = max([i.height for i in images] or [1]) + 2 * pad
    sheet = transparent((max(1, w), h))
    rects = []
    x = pad
    for i in images:
        sheet.paste(i, (x, pad))
        rects.append((x, pad, i.width, i.height))
        x += i.width + pad
    return sheet, rects


# ---------------------------------------------------------------- patches


def split_case(entries: dict[str, dict]) -> list[dict[str, dict]]:
    """Upper-case keys in one dict, the rest in another (CP keys are case-insensitive); empty dicts dropped."""
    upper = {k: v for k, v in entries.items() if k.isupper()}
    rest = {k: v for k, v in entries.items() if not k.isupper()}
    groups = [g for g in (upper, rest) if g]
    for g in groups:
        folded = [k.casefold() for k in g]
        if len(set(folded)) != len(folded):
            raise GlyphError(f"case-insensitive key collision in {sorted(g)}")
    return groups


def edit_patches(asset: str, entries: dict[str, dict]) -> list[dict]:
    patches = []
    for group in split_case(entries):
        kind = "upper case" if all(k.isupper() for k in group) else "lower case and punctuation"
        patches.append({
            "LogName": f"Estonian glyphs: {asset} ({kind})",
            "Action": "EditData",
            "Target": f"{FS}/{asset}",
            "TargetField": ["Glyphs"],
            "Entries": group,
        })
    return patches


def load_patch(name: str, file: str) -> dict:
    return {"LogName": f"Estonian glyphs: {name} texture", "Action": "Load", "Target": TEXTURE_TARGET % name,
            "FromFile": file}


def sprite_entry(texture: str, rect: tuple[int, int, int, int], g: SpriteGlyph) -> dict:
    x, y, w, h = rect
    e: dict = {
        "Texture": TEXTURE_TARGET % texture,
        "ScaleMetrics": 100,  # the texture is at the atlas's own scale
        "SourceRect": {"X": x, "Y": y, "Width": w, "Height": h},
        "LeftSideBearing": float(g.lsb),
        "RightSideBearing": float(g.rsb),
    }
    if g.above_baseline > 0:
        e["AboveBaseline"] = g.above_baseline
    elif g.above_baseline < 0:
        e["BelowBaseline"] = -g.above_baseline
    return e


def bold_entry(index: int, g: BoldGlyph, junimo_index: int | None) -> dict:
    e: dict = {
        "Dialogue": {"Texture": TEXTURE_TARGET % "BoldFont", "SpriteIndex": index},
        "Colored": {"Texture": TEXTURE_TARGET % "ColoredFont", "SpriteIndex": index},
    }
    if junimo_index is not None:
        # junimo text: the base letter's junimo glyph from the vanilla sheet, as vanilla does for ğ, é, ...
        e["Junimo"] = {"SpriteIndex": junimo_index}
    # Every new cell uses the full 8 px, like s and z (vanilla width offset 0), so no LeftRightPadding.
    return e


def junimo_index(c: str, sheet_width: int) -> int:
    return spritetext_cell(c) + JUNIMO_DY // CELL_H * (sheet_width // CELL_W)


# ---------------------------------------------------------------- driver


def build(content: Path, out: Path, log=print) -> list[dict]:
    """Write the bundle into ``out``; returns the patch list (also written to ``out/glyphs.json``)."""
    bold = Image.open(content / "LooseSprites" / "font_bold.png").convert("RGBA")
    colored = Image.open(content / "LooseSprites" / "font_colored.png").convert("RGBA")
    if bold.size != colored.size:
        raise GlyphError(f"font_bold {bold.size} and font_colored {colored.size} differ in size")
    out.mkdir(parents=True, exist_ok=True)
    patches: list[dict] = []
    loads: list[dict] = []

    bglyphs, bhave = bold_glyphs(bold)
    cglyphs, _ = bold_glyphs(colored, "".join(g.char for g in bglyphs))
    if [g.char for g in cglyphs] != [g.char for g in bglyphs]:
        raise GlyphError("font_colored and font_bold need different glyphs")
    if bhave:
        log(f"font_bold: vanilla already has {''.join(bhave)}, skipped")
    if bglyphs:
        bold_sheet(bglyphs).save(out / "font_bold.png")
        bold_sheet(cglyphs).save(out / "font_colored.png")
        loads += [load_patch("BoldFont", "font_bold.png"), load_patch("ColoredFont", "font_colored.png")]
        entries = {g.char: bold_entry(i, g, junimo_index(g.base, bold.width)) for i, g in enumerate(bglyphs)}
        patches += edit_patches("BoldFont", entries)
        for g in bglyphs:
            log(f"font_bold: {g.char} = {g.how}")

    for asset, file_name in SPRITEFONTS.items():
        font = load_spritefont(content, file_name)
        sglyphs, shave = sprite_glyphs(font)
        if shave:
            log(f"{asset}: vanilla already has {''.join(shave)}, skipped")
        if not sglyphs:
            continue
        sheet, rects = pack_row([g.image for g in sglyphs])
        sheet.save(out / f"{asset}.png")
        loads.append(load_patch(asset, f"{asset}.png"))
        entries = {g.char: sprite_entry(asset, r, g) for g, r in zip(sglyphs, rects)}
        patches += edit_patches(asset, entries)
        for g in sglyphs:
            log(f"{asset}: {g.char} = {g.how}")

    result = loads + patches
    (out / "glyphs.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--content", type=Path,
                    help=f"unpacked game content (PNG + JSON; default: ${paths.ENV} or ~/sdvet/content-unpacked, ...)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="bundle directory to write")
    args = ap.parse_args(argv)
    args.content = paths.find_content(args.content)
    if args.content is None:
        print(paths.not_found_message(), file=sys.stderr)
        return 2
    if not (args.content / "Fonts" / "SpriteFont1.json").is_file():
        print(f"no unpacked fonts in {args.content}; pass --content or set {paths.ENV}", file=sys.stderr)
        return 2
    try:
        patches = build(args.content, args.out)
    except GlyphError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"wrote {len(patches)} patches to {args.out / 'glyphs.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
