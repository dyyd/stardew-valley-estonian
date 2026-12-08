"""Compare a (new) version of the game's files against the committed source hashes (issue #64).

Usage:
    uv run python -m sdvet.update_check [--content NEW_CONTENT_DIR] [--report report.md]

After a game update, unpack the new ``Content/`` with StardewXnbHack and run this before anything else: it reports,
without touching any database,

- **text**: every extracted line (``sdvet.extract``, run in memory) against ``data/translations/text/``: shipped lines
  whose English changed (they will import as *stale*), shipped lines the game no longer has, untranslated lines that
  changed or went away, and new lines;
- **image areas**: the pixels under every ``EditImage`` area the pack draws over and every area the owner decided on
  (``data/translations/images.json``), against ``source-hashes.json``: changed, out of bounds or missing sheet;
- **sheets and fonts**: the size and pixels of every sheet the pack patches or cuts letters from (with its official
  language variants), and the font files the glyph bundle is made from.

Exit status 0 when nothing differs, 1 otherwise. ``source-hashes.json`` holds hashes only (no pixels, no text); it is
refreshed by ``sdvet.export_translations`` (or ``--write``) from the current game files, the recipes in git
(``recipe_textures``, never the generated textures.json) and images.json, so every machine writes the same file.
See ``notes/game-update-safety.md`` for what each kind of change means and what to do.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

from sdvet import paths, translations

HASHES_FILE = translations.HASHES_FILE
# Font files the glyph bundle (tools/make_glyphs.py) and the font audit read.
FONT_IMAGES = ("Fonts/SpriteFont1", "Fonts/SmallFont", "Fonts/tinyFont", "LooseSprites/font_bold",
               "LooseSprites/font_colored")
FONT_DATA = ("Fonts/SpriteFont1", "Fonts/SmallFont", "Fonts/tinyFont")
# Sheets make_textures.py cuts letters or buttons from besides the patched targets.
EXTRA_IMAGES = ("LooseSprites/LanguageButtons",)
# Sheets tools/make_textures.py replaces as a whole ("Load" in write_all; the language button has no target).
WHOLE_SHEETS = ("Minigames/TitleButtons",)


def _h(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def pixel_hash(img) -> str:
    """Hash of an RGBA image's size and pixels (independent of how the PNG was encoded)."""
    img = img.convert("RGBA")
    return _h(f"{img.width}x{img.height}:".encode() + img.tobytes())


def json_hash(path: Path) -> str:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return _h(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())


def parse_area(area_id: str) -> tuple[str, tuple[int, int, int, int]]:
    asset, _, rect = area_id.rpartition("@")
    x, y, w, h = (int(v) for v in rect.split(","))
    return asset, (x, y, w, h)


def area_id(asset: str, area) -> str:
    return f"{asset}@{','.join(str(int(v)) for v in area)}"


# --- what to hash ----------------------------------------------------------------------------------------------


def recipe_textures(content: Path) -> list[dict]:
    """What the pack patches, from the recipes in git: the text areas of tools/image_areas*.py
    (``sdvet.review.images.recipe_patches``), the official-variant copies of make_textures.VARIANT_PATCHES (their
    areas worked out from ``content`` exactly as make_textures does) and the whole-sheet loads. The same on every
    machine, unlike the generated textures.json (issue #76). Raises when the recipes can't be read (Pillow
    missing, a tool mid-edit): the hashes must not silently lose areas."""
    from sdvet.review.images import _tool_modules, recipe_patches

    patches, note = recipe_patches()
    if not patches:
        raise RuntimeError(note)
    _tool_modules()
    import make_textures

    out = [p for p in patches if p.get("id")]  # the text areas; variant copies below, with their real areas
    for name, asset, variant, window in make_textures.VARIANT_PATCHES:
        try:
            _, (x0, y0, x1, y1) = make_textures.variant_patch(content, asset, variant, window)
        except (OSError, make_textures.TextureError):
            continue  # the sheet or its variant is gone: the sheet hashes report it
        out.append({"file": name, "target": asset, "action": "EditImage", "area": [x0, y0, x1 - x0, y1 - y0]})
    return [*out, *({"action": "Load", "target": s, "area": None} for s in WHOLE_SHEETS)]


def load_images(out: Path) -> dict:
    path = out / translations.IMAGES_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"areas": {}}


def tracked(textures: list[dict], images: dict) -> tuple[set[str], set[str]]:
    """(area ids, sheet assets) to hash: every EditImage area the pack draws over and every region of every image
    area in images.json (the area id and its ``regions``: the seasonal copies, the same icon elsewhere); every
    patched or listed sheet (whole-sheet Loads included), the extra letter sources and the font sheets."""
    areas, sheets = set(), set(EXTRA_IMAGES) | set(FONT_IMAGES)
    for t in textures:
        if not t.get("target"):
            continue
        sheets.add(t["target"])
        if t["action"] == "EditImage" and t.get("area"):
            areas.add(area_id(t["target"], t["area"]))
    for a, entry in images.get("areas", {}).items():
        for r in [a, *((entry or {}).get("regions") or [])]:
            areas.add(r)
            sheets.add(parse_area(r)[0])
    return areas, sheets


def _variants(content: Path, asset: str) -> list[str]:
    """The asset and its official language variants present under content (``<asset>.<lang>.png``)."""
    base = content / f"{asset}.png"
    out = [asset] if base.exists() else []
    out += sorted(f"{asset}.{p.name[len(base.stem) + 1:-4]}" for p in base.parent.glob(f"{base.stem}.*-*.png"))
    return out


def asset_list(content: Path) -> dict[str, int]:
    """{asset: number of rows sdvet.extract makes from it} for every English asset (in scope or not)."""
    from sdvet.extract import _new_stats, asset_rows, english_assets

    stats = _new_stats()
    return {a: sum(1 for _ in asset_rows(content, a, stats)) for a in english_assets(content)}


def source_hashes(content: Path, images: dict, textures: list[dict] | None = None) -> dict:
    """{"assets": {asset: rows}, "areas": {id: hash|null}, "images": {asset: {"size", "hash"}}, "data": {asset: hash}}
    for the current game."""
    from PIL import Image

    textures = recipe_textures(content) if textures is None else textures
    areas, sheets = tracked(textures, images)
    cache = {}

    def sheet(asset):
        if asset not in cache:
            p = content / f"{asset}.png"
            cache[asset] = Image.open(p).convert("RGBA") if p.exists() else None
        return cache[asset]

    out = {"assets": asset_list(content), "areas": {}, "images": {}, "data": {}}
    for a in sorted(areas, key=translations.natural_key):
        asset, (x, y, w, h) = parse_area(a)
        img = sheet(asset)
        ok = img is not None and x + w <= img.width and y + h <= img.height
        out["areas"][a] = pixel_hash(img.crop((x, y, x + w, y + h))) if ok else None
    for s in sorted(sheets):
        for v in _variants(content, s):
            img = sheet(v)
            out["images"][v] = {"size": [img.width, img.height], "hash": pixel_hash(img)}
    for d in FONT_DATA:
        p = content / f"{d}.json"
        if p.exists():
            out["data"][d] = json_hash(p)
    return out


def write_hashes(out: Path, hashes: dict) -> bool:
    path = out / HASHES_FILE
    text = translations.dumps(hashes)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8")
    return True


# --- comparing -------------------------------------------------------------------------------------------------


def extracted_hashes(content: Path) -> dict[tuple[str, str], str]:
    """{(asset, key): English hash} of every row ``sdvet.extract`` would make from content (no database)."""
    from sdvet.db import _hash
    from sdvet.extract import _new_stats, asset_rows, english_assets

    stats = _new_stats()
    return {(r["asset"], r["key"]): _hash(r["en"]) for a in english_assets(content) for r in asset_rows(content, a, stats)}


def compare_text(old: dict[str, dict], new: dict[tuple[str, str], str],
                 old_assets: dict[str, int] | None = None) -> dict[str, list[str]]:
    """Text changes: lines of the exported assets (shipped or not) that changed, went away or are new, and whole
    assets that appeared or went away since ``old_assets`` (the ``assets`` of source-hashes.json, if known)."""
    shipped = {(a, k): r["en_hash"] for a, d in old.items() for k, r in d["rows"].items()}
    untr = {(a, k): h for a, d in old.items() for k, h in d["untranslated"].items()}
    out = defaultdict(list)
    for k, h in sorted(shipped.items()):
        if k not in new:
            out["shipped line removed"].append(k)
        elif new[k] != h:
            out["shipped line changed (imports as stale)"].append(k)
    for k, h in sorted(untr.items()):
        if k not in new:
            out["untranslated line removed"].append(k)
        elif new[k] != h:
            out["untranslated line changed"].append(k)
    out["new line"] = sorted(k for k in new if k not in shipped and k not in untr and k[0] in old)
    res = {c: [f"{a}:{k}" for a, k in v] for c, v in out.items() if v}
    if old_assets is not None:
        counts = defaultdict(int)
        for a, _ in new:
            counts[a] += 1
        added = [f"{a} ({counts[a]} rows)" for a in sorted(counts) if a not in old_assets and a not in old]
        gone = sorted(a for a in old_assets if a not in counts and old_assets[a])
        if added:
            res["new asset"] = added
        if gone:
            res["asset removed or without text"] = gone
    return res


def compare_hashes(old: dict, new: dict) -> dict[str, list[str]]:
    out = defaultdict(list)
    for a, h in old.get("areas", {}).items():
        nh = new["areas"].get(a)
        if h is not None and nh is None:
            out["image area missing or out of bounds"].append(a)
        elif h != nh:
            out["image area changed"].append(a)
    for s, v in old.get("images", {}).items():
        nv = new["images"].get(s)
        if nv is None:
            out["sheet missing"].append(s)
        elif nv["size"] != v["size"]:
            out["sheet size changed"].append(f"{s} {v['size']} -> {nv['size']}")
        elif nv["hash"] != v["hash"]:
            out["sheet pixels changed"].append(s)
    out["new sheet variant"] = sorted(s for s in new.get("images", {}) if s not in old.get("images", {}))
    for d, h in old.get("data", {}).items():
        if new["data"].get(d) != h:
            out["font data changed"].append(d)
    return {c: v for c, v in out.items() if v}


def report(sections: dict[str, dict[str, list[str]]], limit: int = 200) -> str:
    lines = ["# Game update check", ""]
    total = 0
    for title, cats in sections.items():
        lines += [f"## {title}", ""]
        if not cats:
            lines += ["No differences.", ""]
        for c, items in cats.items():
            total += len(items)
            lines += [f"### {c}: {len(items)}", ""] + [f"- `{x}`" for x in items[:limit]]
            if len(items) > limit:
                lines.append(f"- ... and {len(items) - limit} more")
            lines.append("")
    lines.insert(2, f"{total} difference(s).\n")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.update_check")
    ap.add_argument("--content", type=Path, help="unpacked content of the game version to check")
    ap.add_argument("--export", type=Path, default=translations.EXPORT_DIR)
    ap.add_argument("--report", type=Path, help="write the full report here (Markdown)")
    ap.add_argument("--write", action="store_true", help="refresh source-hashes.json from this content instead")
    a = ap.parse_args(argv)
    content = paths.game_content(a.content)
    images = load_images(a.export)
    if a.write:
        if not paths.has_images(content):
            sys.exit(f"error: {content} has no images (the full StardewXnbHack output is needed for --write)")
        changed = write_hashes(a.export, source_hashes(content, images))
        print(f"{a.export / HASHES_FILE} {'refreshed' if changed else 'unchanged'}")
        return
    hp = a.export / HASHES_FILE
    old = json.loads(hp.read_text(encoding="utf-8")) if hp.exists() else {}
    sections = {"Text": compare_text(translations.load(a.export), extracted_hashes(content), old.get("assets"))}
    if old and paths.has_images(content):
        # hash exactly what was hashed before (no textures.json needed), plus areas decided since
        textures = [{"action": "EditImage", "target": parse_area(x)[0], "area": parse_area(x)[1]} for x in old["areas"]]
        textures += [{"action": "Load", "target": s.split(".")[0]} for s in old["images"]]
        sections["Images and fonts"] = compare_hashes(old, source_hashes(content, images, textures))
    else:
        print(f"note: {hp} or the game images missing: images not checked")
    text = report(sections)
    if a.report:
        a.report.write_text(text, encoding="utf-8")
    for title, cats in sections.items():
        print(f"{title}: " + (", ".join(f"{c} {len(v)}" for c, v in cats.items()) or "no differences"))
    if a.report:
        print(f"report: {a.report}")
    sys.exit(1 if any(sections.values()) else 0)


if __name__ == "__main__":
    main()
