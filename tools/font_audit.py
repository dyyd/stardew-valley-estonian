"""List shipped Estonian texts that contain characters the game fonts cannot draw.

Usage (from the repo root):
    uv run python tools/font_audit.py [--db ~/sdvet/work/strings.db] [--groups ui,items]
                                      [--content CONTENT_UNPACKED] [--glyphs]
                                      [--mode both|full|fallback]

The pack sets ``UseLatinFont``, so the game draws Estonian with its vanilla Latin fonts:

- SpriteFonts ``Fonts/SpriteFont1`` (dialogue, menus), ``Fonts/SmallFont`` (tooltips, descriptions) and
  ``Fonts/tinyFont``: the unpacked JSON lists every character the font has. A missing character is drawn as the
  font's ``DefaultCharacter`` (``*``, which in these fonts is a boxy glyph: the "box" players see).
- SpriteText (``LooseSprites/font_bold`` / ``font_colored``): the bitmap font of titles, scroll labels and the
  dialogue speaker name. ``SpriteText.getSourceRectForChar`` (decompiled 1.6.15) maps a char to cell
  ``ord(c) - 32`` of an 8x16 grid, with a few special cases (``SPRITETEXT_SPECIAL``); a char is drawable when that
  cell lies inside the texture and has visible pixels (or is the space).

Any text may end up in any SpriteFont, so every shipped row is checked against all three (ERROR). SpriteText use is
not known per row, so a character missing only there is a WARNING. Text is checked exactly as the build ships it,
in both text modes (``sdvet.textmode``): the fallback text against the vanilla fonts, the full text against the
vanilla fonts plus the glyphs the bundle adds (``allowed_chars(True)``; Font Smasher draws them).
Exit status 1 when there is an error outside ``PENDING``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sdvet import paths
from sdvet.build import shipped_rows
from sdvet.db import Store
from sdvet.textmode import FALLBACK, FULL, allowed_chars, fallback

SPRITEFONTS = ("SpriteFont1", "SmallFont", "tinyFont")
SPRITETEXT = ("font_bold", "font_colored")
# SpriteText.getSourceRectForChar special cases (char -> cell index)
SPRITETEXT_SPECIAL = {
    "Œ": 96, "œ": 97, "Ğ": 102, "ğ": 103, "İ": 98, "ı": 99, "Ş": 100, "ş": 101, "’": 104, "Ő": 105, "ő": 106,
    "Ű": 107, "ű": 108, "ё": 560, "ґ": 561, "є": 562, "і": 563, "ї": 564, "ў": 565, "Ё": 512, "–": 464,
    "—": 465, "№": 466, "Ґ": 513, "Є": 514, "І": 515, "Ї": 516, "Ў": 517, "Ą": 576, "ą": 578, "Ć": 579,
    "ć": 580, "Ę": 581, "ę": 582, "Ł": 583, "ł": 584, "Ń": 585, "ń": 586, "Ź": 587, "ź": 588, "Ż": 589,
    "ż": 590, "Ś": 574, "ś": 575,
}
# Not drawn as glyphs: line breaks are layout.
IGNORED = set("\n\r")
# The characters reported in the glyph-support table.
REPORT_CHARS = "õäöüÕÄÖÜšžŠŽ–—„“”’… "
# (asset, key) rows whose text is waiting for an owner decision; a font error there does not fail the audit.
PENDING: set[tuple[str, str]] = set()


def spritefont_chars(content: Path, name: str) -> set[str]:
    data = json.loads((content / "Fonts" / f"{name}.json").read_text(encoding="utf-8-sig"))
    return set(data["Characters"])


def spritetext_cell(c: str) -> int:
    num = SPRITETEXT_SPECIAL.get(c, ord(c) - 32)
    if c not in SPRITETEXT_SPECIAL:
        if 1008 <= num < 1040:
            num -= 528
        elif 1040 <= num < 1072:
            num -= 512
    return num


def spritetext_chars(image, candidates) -> set[str]:
    """Characters among `candidates` whose SpriteText cell is inside `image` (a PIL RGBA image) and visible."""
    w, h = image.size
    alpha = image.getchannel("A")
    out = set()
    for c in candidates:
        if c == " ":
            out.add(c)
            continue
        num = spritetext_cell(c)
        if num < 0:
            continue
        x, y = num * 8 % w, num * 8 // w * 16
        if y + 16 > h:
            continue
        if alpha.crop((x, y, x + 8, y + 16)).getbbox() is not None:
            out.add(c)
    return out


def load_fonts(content: Path, candidates) -> dict[str, set[str]]:
    from PIL import Image  # dev dependency; only needed for the bitmap font

    fonts = {name: spritefont_chars(content, name) for name in SPRITEFONTS}
    for name in SPRITETEXT:
        img = Image.open(content / "LooseSprites" / f"{name}.png").convert("RGBA")
        fonts[name] = spritetext_chars(img, candidates)
    return fonts


def missing(text: str, chars: set[str], en: str = "") -> list[str]:
    """Characters of `text` the font lacks. Characters that the English line has too are not counted: the game shows
    them in vanilla as well (translator names in the credits, control symbols such as the gender split ``¦``)."""
    return sorted({c for c in text if c not in chars and c not in IGNORED and c not in en})


def audit(rows, fonts: dict[str, set[str]]):
    """rows: iterable of (asset, key, en, text). Returns (errors, warnings): lists of
    (asset, key, text, {font: [chars]})."""
    errors, warnings = [], []
    for asset, key, en, text in rows:
        bad = {f: m for f in SPRITEFONTS if (m := missing(text, fonts[f], en))}
        if bad:
            errors.append((asset, key, text, bad))
            continue
        bad = {f: m for f in SPRITETEXT if (m := missing(text, fonts[f], en))}
        if bad:
            warnings.append((asset, key, text, bad))
    return errors, warnings


def with_glyphs(fonts: dict[str, set[str]], full_mode: bool) -> dict[str, set[str]]:
    """The fonts' character sets as the game has them in a text mode: plus the glyph bundle's in the full mode."""
    extra = allowed_chars(full_mode)
    return {f: chars | extra for f, chars in fonts.items()}


def mode_rows(shipped, mode: str) -> list[tuple[str, str, str, str]]:
    """(asset, key, en, text) per (row, full text) from ``shipped_rows``, the text in ``mode``."""
    return [(r["asset"], r["key"], r["en"], text if mode == FULL else fallback(text)) for r, text in shipped]


def glyph_table(fonts: dict[str, set[str]], chars: str = REPORT_CHARS) -> str:
    head = "font".ljust(14) + " ".join(repr(c)[1:-1].ljust(6) for c in chars)
    lines = [head]
    for f, have in fonts.items():
        lines.append(f.ljust(14) + " ".join(("yes" if c in have else "NO").ljust(6) for c in chars))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tools/font_audit.py")
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--groups", default="ui,items")
    ap.add_argument("--content", type=Path, help=f"unpacked game content (JSON + PNG; default: ${paths.ENV} or ~/sdvet/content-unpacked, ...)")
    ap.add_argument("--glyphs", action="store_true", help="print the glyph-support table")
    ap.add_argument("--mode", choices=("both", FULL, FALLBACK), default="both", help="text mode(s) to check")
    a = ap.parse_args(argv)
    store = Store(a.db)
    groups = {g.strip() for g in a.groups.split(",") if g.strip()}
    shipped = list(shipped_rows(store, groups))
    modes = (FULL, FALLBACK) if a.mode == "both" else (a.mode,)
    candidates = {c for _, t in shipped for c in t + fallback(t)} | set(REPORT_CHARS)
    fonts = load_fonts(paths.game_content(a.content), candidates)
    if a.glyphs:
        print(glyph_table(fonts))
    failed = False
    for mode in modes:
        rows = mode_rows(shipped, mode)
        errors, warnings = audit(rows, with_glyphs(fonts, mode == FULL))
        real = [e for e in errors if (e[0], e[1]) not in PENDING]
        failed |= bool(real)
        print(f"{mode} text, {len(rows)} shipped rows checked: {len(errors)} not drawable in a SpriteFont"
              f" ({len(errors) - len(real)} pending), {len(warnings)} not drawable in SpriteText only")
        for label, items in (("ERROR", errors), ("WARN", warnings)):
            for asset, key, text, bad in items:
                tag = "PENDING" if (asset, key) in PENDING else label
                fonts_s = "; ".join(f"{f}: {''.join(m)!r}" for f, m in bad.items())
                print(f"  {tag} {asset}|{key}: {fonts_s}\n      {text[:160]!r}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
