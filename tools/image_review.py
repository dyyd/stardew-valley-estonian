"""Review sheet for the generated image text areas: English, Estonian and the Estonian composited into the sheet,
all magnified with nearest-neighbour scaling, plus a rendered preview of every alternative where the owner has to
choose.

Usage (from the repo root):
    uv run python tools/image_review.py [--content ~/sdvet/content-unpacked] [--out ~/sdvet/work/export/images]
                                        [--name phase-a] [--scale 4] [--before DIR]

Writes ``<out>/<name>.html`` and its PNGs under ``<out>/<name>/`` (outside git: they show game art). ``--before``
is a copy of an earlier ``<out>/<name>/`` folder with its ``.html`` next to it (``DIR.html``): every area whose
Estonian render changed since then also shows the earlier render, so the owner sees before and after.
"""

from __future__ import annotations

import argparse
import dataclasses
import html
import re
from pathlib import Path

import image_areas
import image_text
import make_textures
from PIL import Image

from sdvet import paths

DEFAULT_OUT = Path("~/sdvet/work/export/images").expanduser()
PAD = 3
CHECKER = ((255, 0, 255, 255),)  # transparent pixels show as magenta, like the owner's sheet


def magnify(img: Image.Image, box, scale: int) -> Image.Image:
    crop = img.crop(box)
    bg = Image.new("RGBA", crop.size, CHECKER[0])
    bg.alpha_composite(crop)
    return bg.resize((crop.width * scale, crop.height * scale), Image.NEAREST)


def padded(box, pad: int = PAD):
    return (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)


CSS = """
:root{--bg:#faf7f0;--fg:#222;--muted:#666;--line:#ddd;--owner:#fff0d6;--ownerb:#e0a030;--chip:#eee;--card:#fff}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#1c1c1c;--fg:#eee;--muted:#aaa;
 --line:#444;--owner:#3a2e14;--ownerb:#c08020;--chip:#333;--card:#262626}}
:root[data-theme="dark"]{--bg:#1c1c1c;--fg:#eee;--muted:#aaa;--line:#444;--owner:#3a2e14;--ownerb:#c08020;
 --chip:#333;--card:#262626}
body{font:14px/1.4 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 16px 40px}
h1{font-size:22px} h2{margin:28px 0 8px;font-size:17px;border-bottom:2px solid var(--line)}
.area{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:10px;margin:10px 0}
.area.owner{background:var(--owner);border-color:var(--ownerb)}
.row{display:flex;flex-wrap:wrap;gap:14px;align-items:flex-start}
figure{margin:0} figcaption{font-size:12px;color:var(--muted)} img{image-rendering:pixelated;display:block;
 max-width:100%;height:auto}
.badge{display:inline-block;padding:1px 6px;border-radius:8px;background:var(--chip);font-size:12px}
.owner .badge{background:var(--ownerb);color:#000} .muted{color:var(--muted);font-size:12px}
.et{font-size:16px;font-weight:600}
"""


def earlier_renders(before: Path | None, words: dict[str, str]) -> dict[str, Path]:
    """Area id -> its Estonian render in an earlier sheet: ``<id>.et.png``, or for an area that was waiting for
    the owner then, the preview of the alternative that is now its word (found by its caption in the HTML)."""
    if before is None or not before.is_dir():
        return {}
    found = {p.name[:-len(".et.png")]: p for p in before.glob("*.et.png")}
    page = before.with_suffix(".html")
    if page.exists():
        text = page.read_text(encoding="utf-8")
        for src, caption in re.findall(r'<img src="[^"]*/([^"/]+\.alt\d+\.png)"[^>]*><figcaption>([^<]*)</figcaption>',
                                       text):
            aid = src.split(".alt")[0]
            label = html.unescape(caption).split(". ", 1)[-1].split(" (")[0]
            if aid not in found and words.get(aid) == label:
                found[aid] = before / src
    return found


def same_pixels(a: Image.Image, b: Image.Image) -> bool:
    return a.size == b.size and a.convert("RGBA").tobytes() == b.convert("RGBA").tobytes()


def write_review(content: Path, out: Path, name: str = "phase-a", scale: int = 4, before: Path | None = None) -> dict:
    c = image_text.Content(content)
    cut = image_text.Cutter(c)
    img_dir = out / name
    img_dir.mkdir(parents=True, exist_ok=True)
    for old in img_dir.glob("*.png"):  # generated pictures only: drop the ones of areas that changed or left
        old.unlink()

    def save(im: Image.Image, fname: str) -> str:
        im.save(img_dir / fname)
        return f"{name}/{fname}"

    def fig(src: str, caption: str) -> str:
        return (f'<figure><img src="{html.escape(src)}" alt="{html.escape(caption)}" loading="lazy">'
                f"<figcaption>{html.escape(caption)}</figcaption></figure>")

    parts = [(f'<!doctype html><html lang="et"><head><meta charset="utf-8"><meta name="viewport" '
             f'content="width=device-width,initial-scale=1"><title>Image text review</title><style>{CSS}</style>'
             f"</head><body><h1>Image text: {html.escape(name)}</h1>"
             f'<p class="muted">Every picture is ×{scale}, nearest neighbour; magenta = transparent. '
             "English, Estonian, then the Estonian in its place on the sheet. Areas marked <b>needs owner "
             "choice</b> are not in the pack: pick one of the rendered alternatives.</p>")]
    stats = {"done": [], "owner": [], "changed": []}
    earlier = earlier_renders(before, {a.id: a.word for a in image_areas.AREAS if hasattr(a, "word")})
    # the full sheets with every shipped area applied, so the context pictures show neighbours translated too
    sheets: dict[str, Image.Image] = {}
    without: dict[str, Image.Image] = {}  # area id -> the full sheet with every shipped area except this one
    for area in image_areas.AREAS:
        if not area.owner:
            if getattr(area, "options", ()):
                without[area.id] = sheets.get(area.asset, c.image(area.asset))
            sheets[area.asset] = image_text.render(cut, area, img=sheets.get(area.asset, c.image(area.asset)))
    for vname, asset, variant, window in make_textures.VARIANT_PATCHES:
        if vname in image_areas.VARIANT_COPIES:
            patch, box = make_textures.variant_patch(content, asset, variant, window)
            base = sheets.get(asset, c.image(asset)).copy()
            base.paste(patch, box[:2])
            sheets[asset] = base

    for area in image_areas.AREAS:
        en = c.image(area.asset)
        ctx = area.context or padded(area.box, 12)
        owner = bool(area.owner)
        cls = "area owner" if owner else "area"
        parts.append(f'<div class="{cls}" id="{html.escape(area.id)}"><h2>{html.escape(area.id)} '
                     f'<span class="badge">{"needs owner choice" if owner else "in the pack"}</span></h2>'
                     f'<div class="muted">{html.escape(area.asset)} box {list(area.box)}'
                     f'{" + " + str(len(area.copies)) + " copies" if area.copies else ""}</div>'
                     f'<div class="et">{html.escape(area.word)}</div>')
        if area.note:
            parts.append(f'<div class="muted">{html.escape(area.note)}</div>')
        figs = [fig(save(magnify(en, padded(area.box), scale), f"{area.id}.en.png"), "English")]
        if not owner:
            et = image_text.render(cut, area)
            et_crop = magnify(et, padded(area.box), scale)
            old = earlier.get(area.id)
            if old is not None and not same_pixels(Image.open(old), et_crop):
                figs.append(fig(save(Image.open(old), f"{area.id}.before.png"), "Before (previous render)"))
                stats["changed"].append(area.id)
            figs.append(fig(save(et_crop, f"{area.id}.et.png"), "Estonian" + (" (after)" if old else "")))
            figs.append(fig(save(magnify(sheets[area.asset], ctx, scale), f"{area.id}.sheet.png"),
                            "Estonian in the sheet"))
            stats["done"].append(area.id)
        parts.append('<div class="row">' + "".join(figs) + "</div>")
        if not owner and getattr(area, "options", ()):
            opts = []
            for i, (label, overrides) in enumerate(area.options):
                im = image_text.render(cut, dataclasses.replace(area, **overrides), img=without[area.id])
                opts.append(fig(save(magnify(im, ctx, scale), f"{area.id}.opt{i}.png"), f"{i + 2}. {label}"))
            parts.append('<div class="muted">Other placements (not in the pack; the one above is 1.):</div>'
                         '<div class="row">' + "".join(opts) + "</div>")
        if owner:
            alts = []
            for i, word in enumerate(area.owner):
                try:
                    image_text.render(cut, area, word)
                    fits = "fits"
                except make_textures.TextureError:
                    fits = "does not fit"
                im = image_text.render(cut, area, word, strict=False)
                alts.append(fig(save(magnify(im, ctx, scale), f"{area.id}.alt{i}.png"), f"{i + 1}. {word} ({fits})"))
            parts.append('<div class="muted">Alternatives:</div><div class="row">' + "".join(alts) + "</div>")
            stats["owner"].append(area.id)
        parts.append("</div>")

    for vname, asset, variant, window in make_textures.VARIANT_PATCHES:
        if vname not in image_areas.VARIANT_COPIES:
            continue
        aid, note = image_areas.VARIANT_COPIES[vname]
        patch, box = make_textures.variant_patch(content, asset, variant, window)
        ctx = padded(box, 12)
        parts.append(f'<div class="area" id="{html.escape(aid)}"><h2>{html.escape(aid)} '
                     f'<span class="badge">in the pack (copied from {html.escape(variant)})</span></h2>'
                     f'<div class="muted">{html.escape(asset)} box {list(box)}. {html.escape(note)}</div>'
                     '<div class="row">'
                     + fig(save(magnify(c.image(asset), padded(box), scale), f"{aid}.en.png"), "English")
                     + fig(save(magnify(sheets[asset], padded(box), scale), f"{aid}.et.png"), f"{variant} copy")
                     + fig(save(magnify(sheets[asset], ctx, scale), f"{aid}.sheet.png"), "In the sheet")
                     + "</div></div>")
        stats["done"].append(aid)

    for aid, (asset, box, reason, alts) in image_areas.PENDING.items():
        figs, drawn = [], []
        for i, (label, source, view) in enumerate(alts):
            if source is None:
                drawn.append(label)
                continue
            sheet = c.image(asset, source) if isinstance(source, str) else source(c)
            figs.append(fig(save(magnify(sheet, view or box, scale * 2), f"{aid}.alt{i}.png"), f"{i + 1}. {label}"))
        extra = "".join(f'<div class="muted">{html.escape(d)} (no preview)</div>' for d in drawn)
        parts.append(f'<div class="area owner" id="{html.escape(aid)}"><h2>{html.escape(aid)} '
                     f'<span class="badge">needs owner choice</span></h2><div class="muted">{html.escape(asset)} '
                     f'{list(box)}. {html.escape(reason)}</div><div class="muted">Alternatives (×{scale * 2}):'
                     f'</div><div class="row">{"".join(figs)}</div>{extra}</div>')
        stats["owner"].append(aid)
    parts.append("</body></html>\n")
    (out / f"{name}.html").write_text("".join(parts), encoding="utf-8")
    return stats


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--content", type=Path, help=f"unpacked game content (default: ${paths.ENV} or ~/sdvet/content-unpacked, ...)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--name", default="phase-a")
    ap.add_argument("--scale", type=int, default=4)
    ap.add_argument("--before", type=Path, help="copy of an earlier <out>/<name>/ folder (its .html beside it)")
    a = ap.parse_args(argv)
    stats = write_review(paths.game_content(a.content), a.out, a.name, a.scale,
                         a.before.expanduser() if a.before else None)
    print(f"{len(stats['done'])} areas in the pack, {len(stats['owner'])} need an owner choice, "
          f"{len(stats['changed'])} changed since --before -> {a.out / (a.name + '.html')}")


if __name__ == "__main__":
    main()
