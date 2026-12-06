"""Render the glyph bundle next to vanilla text, one PNG per font, to check the new letters by eye.

Usage (from the repo root, after tools/make_glyphs.py):
    uv run python tools/preview_glyphs.py [--content CONTENT_UNPACKED] [--bundle src/sdvet/pack_assets/glyphs]
                                          [--out ~/sdvet/glyphs/preview] [--zoom 1]

Writes ``glyph-preview-<font>.png`` for BoldFont, SpriteFont1, SmallFont and TinyFont. Each image has the sample
lines twice: first ("uus") with the bundle's glyphs, as Font Smasher builds them, then ("vana") the build's sh/zh
fallback spelling with vanilla glyphs only. Text is laid out at the game's scale (SpriteText at 3x, SpriteFonts at
their atlas size) with the game's spacing rules; ``--zoom`` scales the finished image up for viewing. The output is
derived game art: keep it out of git.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from PIL import Image

from sdvet import paths

_spec = importlib.util.spec_from_file_location("make_glyphs", Path(__file__).with_name("make_glyphs.py"))
mg = importlib.util.module_from_spec(_spec)
sys.modules["make_glyphs"] = mg
_spec.loader.exec_module(mg)

DEFAULT_OUT = Path.home() / "sdvet" / "glyphs" / "preview"
SAMPLES = ["Artišokk Baklažaan Šokolaad Žürii „Tere“ – ootan…", "ŠŽ šž „uus” “vana” ... - … –"]
FALLBACK = {"š": "sh", "ž": "zh", "Š": "Sh", "Ž": "Zh", "„": '"', "“": '"', "”": '"', "…": "...", "–": "-", "—": "-",
            " ": " "}
BG = (253, 224, 165, 255)  # menu parchment
TEXT = (34, 17, 34)  # Game1.textColor
SHADOW = (206, 156, 95)  # Game1.textShadowColor
BOLD_ZOOM = 3  # SpriteText.fontPixelZoom
MARGIN = 12
TOP = 16  # room above the line: capitals with a caron reach above the line top in tinyFont


def fallback(text: str) -> str:
    return "".join(FALLBACK.get(c, c) for c in text)


def bundle_patches(bundle: Path) -> list[dict]:
    return json.loads((bundle / "glyphs.json").read_text(encoding="utf-8"))


def entries_for(patches: list[dict], asset: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in patches:
        if p["Action"] == "EditData" and p["Target"] == f"{mg.FS}/{asset}":
            out.update({k[0]: v for k, v in p["Entries"].items()})
    return out


def textures(patches: list[dict], bundle: Path) -> dict[str, Image.Image]:
    return {p["Target"]: Image.open(bundle / p["FromFile"]).convert("RGBA") for p in patches if p["Action"] == "Load"}


# ---------------------------------------------------------------- SpriteText


def bold_line(text: str, sheet: Image.Image, entries: dict[str, dict], tex: dict[str, Image.Image]) -> Image.Image:
    """One line of SpriteText as drawn with Font Smasher active (padding shifts the draw start left)."""
    z = BOLD_ZOOM
    cells = []
    for c in text:
        e = entries.get(c)
        if e and "Dialogue" in e:
            src = tex[e["Dialogue"]["Texture"]]
            x0, y0, x1, y1 = mg.cell_rect(e["Dialogue"]["SpriteIndex"], src.width)
            cell = src.crop((x0, y0, x1, y1))
            offset = -e.get("LeftRightPadding", 0) if "LeftRightPadding" in e else mg.SPRITETEXT_WIDTH_OFFSET.get(c, 0)
        else:
            cell = mg.bold_cell(sheet, c) if c != " " else None
            if cell is None and c != " ":
                cell = mg.bold_cell(sheet, "*")
            offset = mg.SPRITETEXT_WIDTH_OFFSET.get(c, 0)
        baseline = 0 if (c.isupper() or c == "ß") else 3
        baseline = {"Ç": 2, "Ş": 2, "Ą": 1, "Ę": 1}.get(c, baseline)
        cells.append((cell, offset, baseline))
    width = sum((8 + 2 * off) * z for _, off, _ in cells) + 8 * z
    img = Image.new("RGBA", (max(1, width), 20 * z), (0, 0, 0, 0))
    x = 0
    for cell, off, baseline in cells:
        x += off * z  # Font Smasher: start shifted left by the padding
        if cell is not None:
            big = cell.resize((8 * z, 16 * z), Image.Resampling.NEAREST)
            img.alpha_composite(big, (max(0, x), (4 + (-4 + baseline)) * z))
        x += (8 + off) * z
    return img


# ---------------------------------------------------------------- SpriteFonts


def fs_glyph(entry: dict, baseline: int, line_spacing: int) -> dict:
    """The SpriteFont glyph Font Smasher builds from a new entry (SpriteFonts.PatchFont), in the vanilla JSON shape."""
    scale = entry.get("ScaleMetrics", 100)
    r = entry["SourceRect"]
    lsb = entry.get("LeftSideBearing", 1.0) * scale / 100
    rsb = entry.get("RightSideBearing", 1.0) * scale / 100
    width = r["Width"] * scale // 100
    height = r["Height"] * scale // 100
    if "AboveBaseline" in entry:
        dist = entry["AboveBaseline"] * scale // 100
    else:
        dist = -entry.get("BelowBaseline", 0) * scale // 100
    top = baseline - dist - height
    return {
        "BoundsInTexture": {"X": r["X"], "Y": r["Y"], "Width": width, "Height": height},
        "Cropping": {"X": 0, "Y": top, "Width": width, "Height": max(top + height, line_spacing + 1)},
        "LeftSideBearing": lsb, "RightSideBearing": rsb, "Width": float(width),
    }


def spritefont_line(text: str, font: mg.SpriteFontData, entries: dict[str, dict],
                    tex: dict[str, Image.Image]) -> Image.Image:
    """One line laid out like MonoGame's SpriteFont.DrawString, tinted and shadowed like Utility.drawTextWithShadow."""
    data = font.json
    glyphs = []
    for c in text:
        e = entries.get(c)
        if e:
            g = fs_glyph(e, font.baseline, data["LineSpacing"])
            b = e["SourceRect"]
            img = tex[e["Texture"]].crop((b["X"], b["Y"], b["X"] + b["Width"], b["Y"] + b["Height"]))
        else:
            key = c if c in font.glyphs else data["DefaultCharacter"]
            g = font.glyphs[key]
            img = font.glyph_image(key)
        glyphs.append((g, img))
    mask = Image.new("L", (sum(int(g["Width"] + g["LeftSideBearing"] + g["RightSideBearing"]) + 4 for g, _ in glyphs)
                           + 8, data["LineSpacing"] + 2 * TOP), 0)
    x = 0.0
    for i, (g, img) in enumerate(glyphs):
        x = max(g["LeftSideBearing"], 0) if i == 0 else x + data["Spacing"] + g["LeftSideBearing"]
        mask.paste(img.getchannel("A"), (int(x + g["Cropping"]["X"]), TOP + g["Cropping"]["Y"]), img.getchannel("A"))
        x += g["Width"] + g["RightSideBearing"]
    out = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    for (dx, dy), colour in (((2, 2), SHADOW), ((0, 2), SHADOW), ((2, 0), SHADOW), ((0, 0), TEXT)):
        layer = Image.new("RGBA", mask.size, colour + (255,))
        shifted = Image.new("L", mask.size, 0)
        shifted.paste(mask, (dx, dy))
        out.paste(layer, (0, 0), shifted)
    return out.crop((0, 0, int(x) + 8, mask.height))


# ---------------------------------------------------------------- page


def stack(lines: list[Image.Image], gap: int = 6) -> Image.Image:
    w = max(i.width for i in lines) + 2 * MARGIN
    h = sum(i.height for i in lines) + gap * (len(lines) - 1) + 2 * MARGIN
    page = Image.new("RGBA", (w, h), BG)
    y = MARGIN
    for i in lines:
        page.alpha_composite(i, (MARGIN, y))
        y += i.height + gap
    return page


def render(content: Path, bundle: Path, out: Path, zoom: int = 1, log=print) -> list[Path]:
    patches = bundle_patches(bundle)
    tex = textures(patches, bundle)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    pages: dict[str, Image.Image] = {}
    sheet = Image.open(content / "LooseSprites" / "font_bold.png").convert("RGBA")
    be = entries_for(patches, "BoldFont")
    pages["BoldFont"] = stack([bold_line(("uus: " if i == 0 else "") + s, sheet, be, tex) for i, s in enumerate(SAMPLES)]
                              + [bold_line(("vana: " if i == 0 else "") + fallback(s), sheet, {}, tex)
                                 for i, s in enumerate(SAMPLES)])
    for asset, file_name in mg.SPRITEFONTS.items():
        font = mg.load_spritefont(content, file_name)
        se = entries_for(patches, asset)
        pages[asset] = stack([spritefont_line(("uus: " if i == 0 else "") + s, font, se, tex)
                              for i, s in enumerate(SAMPLES)]
                             + [spritefont_line(("vana: " if i == 0 else "") + fallback(s), font, {}, tex)
                                for i, s in enumerate(SAMPLES)])
    for name, page in pages.items():
        if zoom > 1:
            page = page.resize((page.width * zoom, page.height * zoom), Image.Resampling.NEAREST)
        path = out / f"glyph-preview-{name}.png"
        page.convert("RGB").save(path)
        written.append(path)
        log(f"wrote {path} ({page.width}x{page.height})")
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--content", type=Path,
                    help=f"unpacked game content (PNG + JSON; default: ${paths.ENV} or ~/sdvet/content-unpacked, ...)")
    ap.add_argument("--bundle", type=Path, default=mg.DEFAULT_OUT, help="glyph bundle from tools/make_glyphs.py")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="directory for the preview PNGs")
    ap.add_argument("--zoom", type=int, default=1, help="scale the finished images up by this factor")
    args = ap.parse_args(argv)
    if not (args.bundle / "glyphs.json").is_file():
        print(f"no glyph bundle in {args.bundle}; run tools/make_glyphs.py first", file=sys.stderr)
        return 2
    render(paths.game_content(args.content), args.bundle, args.out, args.zoom)
    return 0


if __name__ == "__main__":
    sys.exit(main())
