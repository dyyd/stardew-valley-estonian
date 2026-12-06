"""Find the text drawn into game images: diff each official localized variant against the English image.

Usage (from the repo root):
    uv run python tools/image_inventory.py [--content CONTENT_UNPACKED] [--out ~/sdvet/work/images]
                                           [--gap 3] [--min-pixels 4] [--tolerance 8] [--scale 4] [--pad 2]

Needs the fully unpacked game content (StardewXnbHack output, PNG files). An asset has localized variants when
``<asset>.<locale>.png`` (``Cursors.de-DE.png``) or ``<asset>_international.png`` sits next to ``<asset>.png``;
``Fonts/`` is skipped (font sheets, not text in pictures).

How it works: for every variant, the pixels that differ from English (any RGBA channel more than ``--tolerance``
apart, pixels transparent in both ignored) form a mask; differently sized variants are compared on the common
area and listed under ``size_mismatches``. The masks of all variants are OR-ed, changed pixels whose empty run
between them is at most ``--gap`` pixels are joined into clusters, clusters under ``--min-pixels`` pixels are
dropped as noise, and overlapping cluster boxes are merged. Each resulting rectangle is a text area; the
languages whose own mask touches it are listed.

Writes (outside git, it is game content):
- ``inventory.json``: ``{"assets_with_variants", "assets": [...], "size_mismatches": [...], "regions": [{"id",
  "asset", "rect": [x, y, w, h], "languages": [...], "crops": {"en": file, "de-DE": file, ...}}]}``;
- ``crops/<asset>__<x>_<y>_<w>_<h>.<lang>.png``: the rectangle plus ``--pad`` pixels, magnified ``--scale``
  times (nearest neighbour), for English and every language that differs there.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from PIL import Image, ImageChops

from sdvet import paths

DEFAULT_OUT = Path("~/sdvet/work/images").expanduser()
EXCLUDE = ("Fonts",)

VARIANT_RE = re.compile(r"^(?P<base>.+?)(?:\.(?P<locale>[a-z]{2}-[A-Z]{2})|_(?P<intl>international))\.png$")

Rect = tuple[int, int, int, int]  # x, y, w, h


def find_variants(content: Path, exclude: tuple[str, ...] = EXCLUDE) -> dict[str, dict[str, Path]]:
    """``{asset: {lang: variant path}}`` for every English ``<asset>.png`` that has localized variants.
    ``asset`` is the path relative to ``content`` without ``.png``; ``lang`` is the locale or "international"."""
    out: dict[str, dict[str, Path]] = {}
    for path in sorted(content.rglob("*.png")):
        rel = path.relative_to(content)
        if rel.parts[0] in exclude:
            continue
        m = VARIANT_RE.match(rel.name)
        if not m:
            continue
        base = rel.parent / m["base"]
        if not (content / f"{base}.png").exists():
            continue
        out.setdefault(base.as_posix(), {})[m["locale"] or m["intl"]] = path
    return out


def _rgba(img: Image.Image) -> Image.Image:
    return img if img.mode == "RGBA" else img.convert("RGBA")


def diff_mask(en: Image.Image, va: Image.Image, tolerance: int = 8) -> Image.Image:
    """Mode "L" mask (255 = changed) over the common area of the two images."""
    en, va = _rgba(en), _rgba(va)
    w, h = min(en.width, va.width), min(en.height, va.height)
    en, va = en.crop((0, 0, w, h)), va.crop((0, 0, w, h))
    bands = ImageChops.difference(en, va).split()
    biggest = bands[0]
    for b in bands[1:]:
        biggest = ImageChops.lighter(biggest, b)
    changed = biggest.point(lambda v: 255 if v > tolerance else 0)
    visible = ImageChops.lighter(en.getchannel("A").point(lambda v: 255 if v else 0),
                                 va.getchannel("A").point(lambda v: 255 if v else 0))
    return ImageChops.multiply(changed, visible)


def mask_pixels(mask: Image.Image) -> list[tuple[int, int]]:
    """Coordinates of the set pixels, row by row."""
    box = mask.getbbox()
    if box is None:
        return []
    x0, y0, x1, y1 = box
    w = x1 - x0
    data = mask.crop(box).tobytes()
    out = []
    for row in range(y1 - y0):
        line = data[row * w:(row + 1) * w]
        if not line.strip(b"\x00"):
            continue
        out.extend((x0 + i, y0 + row) for i, v in enumerate(line) if v)
    return out


class _Union:
    def __init__(self):
        self.parent: dict = {}

    def find(self, a):
        self.parent.setdefault(a, a)
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def join(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def _overlap(a: Rect, b: Rect) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _union_rect(a: Rect, b: Rect) -> Rect:
    x0, y0 = min(a[0], b[0]), min(a[1], b[1])
    x1, y1 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
    return (x0, y0, x1 - x0, y1 - y0)


def cluster(mask: Image.Image, gap: int = 3, min_pixels: int = 4) -> list[Rect]:
    """Rectangles around groups of set pixels: pixels with at most ``gap`` empty pixels between them (in x and
    y) belong together; groups smaller than ``min_pixels`` are dropped; overlapping boxes are merged.
    Sorted top to bottom, then left to right."""
    reach = gap + 1  # Chebyshev distance of two pixels with ``gap`` empty pixels between them
    cells: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for x, y in mask_pixels(mask):
        cells.setdefault((x // reach, y // reach), []).append((x, y))
    # every pixel of a cell is within ``reach`` of the others, so a cell is one node; neighbouring cells join
    # when some pair of their pixels is within reach
    uf = _Union()
    for (cx, cy), pts in cells.items():
        uf.find((cx, cy))
        for dx, dy in ((1, -1), (1, 0), (1, 1), (0, 1)):
            other = cells.get((cx + dx, cy + dy))
            if other and uf.find((cx, cy)) != uf.find((cx + dx, cy + dy)) and any(
                    abs(ax - bx) <= reach and abs(ay - by) <= reach for ax, ay in pts for bx, by in other):
                uf.join((cx, cy), (cx + dx, cy + dy))
    groups: dict = {}
    for key, pts in cells.items():
        groups.setdefault(uf.find(key), []).extend(pts)
    rects = []
    for pts in groups.values():
        if len(pts) < min_pixels:
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        rects.append((min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1))
    merged = True
    while merged:
        merged = False
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                if _overlap(rects[i], rects[j]):
                    rects[i] = _union_rect(rects[i], rects[j])
                    del rects[j]
                    merged = True
                    break
            if merged:
                break
    return sorted(rects, key=lambda r: (r[1], r[0]))


def crop_name(asset: str, rect: Rect, lang: str) -> str:
    return f"{asset.replace('/', '_')}__{rect[0]}_{rect[1]}_{rect[2]}_{rect[3]}.{lang}.png"


def save_crop(img: Image.Image, rect: Rect, pad: int, scale: int, path: Path) -> None:
    x, y, w, h = rect
    box = (max(0, x - pad), max(0, y - pad), min(img.width, x + w + pad), min(img.height, y + h + pad))
    c = img.crop(box)
    c.resize((c.width * scale, c.height * scale), Image.NEAREST).save(path)


def build_inventory(content: Path, out: Path, gap: int = 3, min_pixels: int = 4, tolerance: int = 8,
                    scale: int = 4, pad: int = 2, exclude: tuple[str, ...] = EXCLUDE) -> dict:
    crops = out / "crops"
    crops.mkdir(parents=True, exist_ok=True)
    variants = find_variants(content, exclude)
    assets, mismatches, regions = [], [], []
    for asset, langs in variants.items():
        en = _rgba(Image.open(content / f"{asset}.png"))
        images = {lang: _rgba(Image.open(p)) for lang, p in sorted(langs.items())}
        masks = {}
        for lang, va in images.items():
            if va.size != en.size:
                mismatches.append({"asset": asset, "lang": lang, "en_size": list(en.size), "size": list(va.size)})
            masks[lang] = diff_mask(en, va, tolerance)
        union = Image.new("L", en.size, 0)
        for m in masks.values():
            union.paste(255, (0, 0), m)
        rects = cluster(union, gap, min_pixels)
        assets.append({"asset": asset, "size": list(en.size), "languages": sorted(images), "regions": len(rects)})
        for rect in rects:
            box = (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])
            differ = [lang for lang, m in masks.items() if m.crop(box).getbbox() is not None]
            files = {}
            for lang, img in [("en", en), *((lang, images[lang]) for lang in differ)]:
                files[lang] = crop_name(asset, rect, lang)
                save_crop(img, rect, pad, scale, crops / files[lang])
            regions.append({"id": f"{asset}@{rect[0]},{rect[1]},{rect[2]},{rect[3]}", "asset": asset,
                            "rect": list(rect), "languages": differ, "crops": files})
    data = {"params": {"gap": gap, "min_pixels": min_pixels, "tolerance": tolerance, "scale": scale, "pad": pad},
            "assets_with_variants": len(variants), "assets": assets, "size_mismatches": mismatches,
            "regions": regions}
    (out / "inventory.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return data


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--content", type=Path, help=f"unpacked game content (default: ${paths.ENV} or ~/sdvet/content-unpacked, ...)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--gap", type=int, default=3, help="max empty pixels between pixels of one region")
    ap.add_argument("--min-pixels", type=int, default=4, help="smaller clusters are noise")
    ap.add_argument("--tolerance", type=int, default=8, help="max channel difference that is not a change")
    ap.add_argument("--scale", type=int, default=4)
    ap.add_argument("--pad", type=int, default=2)
    a = ap.parse_args(argv)
    data = build_inventory(paths.game_content(a.content), a.out, a.gap, a.min_pixels, a.tolerance, a.scale, a.pad)
    print(f"{data['assets_with_variants']} assets with variants, {len(data['regions'])} regions, "
          f"{len(data['size_mismatches'])} size mismatches -> {a.out / 'inventory.json'}")
    for a_ in data["assets"]:
        print(f"  {a_['asset']:45} {a_['regions']:5} regions  {','.join(a_['languages'])}")


if __name__ == "__main__":
    main()
