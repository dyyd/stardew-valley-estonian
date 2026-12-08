"""Owner preview pages per image phase: the shipped areas (English vs Estonian) and rendered candidates for the
areas the owner has not decided yet.

Usage (from the repo root):
    uv run python tools/image_candidates.py B [--content ~/sdvet/content-unpacked] [--images ~/sdvet/images]
                                            [--out ~/sdvet/images/previews] [--scale 4]

Writes ``<out>/<phase>/index.html`` with its PNGs (outside git: they show game art).

Shipped areas are the recipes of ``tools/image_areas_<phase>.py`` (hand-checked letters, see image_text.py).
Candidates are automatic and only for the owner to choose from; they are never shipped:

- The letters are harvested from the area itself: every official variant whose wording is in
  ``transcriptions.json`` (en, de, fr, es, pt) is cut into lines (bands of rows) and glyphs (empty columns); a line
  whose glyph count matches its text gives one glyph per character, per line (lines often use different fonts).
- Missing accented letters are put together from a base letter and an accent cut from another letter (Ä from A
  and the dots of Ü; Š from S and a circumflex turned upside down). Letters that are still missing are drawn as
  a red box, so the owner sees the length but no made-up letter.
- The English text pixels are cleared (each one takes the nearest non-text pixel of its row) and every Estonian
  line is centred where the English line was, on its baseline, in that line's colours.
- "use the ... international art" options show the ``_international`` variant; "keep ..." shows English.
"""

from __future__ import annotations

import argparse
import html
import json
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import combinations
from pathlib import Path

import game_fonts as gf
import glyph_build as gb
import image_text as it
from make_textures import Glyph, TextureError
from PIL import Image

from sdvet import paths

LANG_KEYS = (("en", "en"), ("de", "de-DE"), ("fr", "fr-FR"), ("es", "es-ES"), ("pt", "pt-BR"))
DESCENDERS = set("gjpqyçQ,;")
DIAERESIS = "ÄÖÜËÏäöüëïÿ"
TILDE = "ÃÕÑãõñ"
CIRCUMFLEX = "ÂÊÎÔÛâêîôû"
CARON = "ŠŽČšžč"
BASE_OF = {"Ä": "A", "Ö": "O", "Ü": "U", "Õ": "O", "Š": "S", "Ž": "Z", "ä": "a", "ö": "o", "ü": "u", "õ": "o",
           "š": "s", "ž": "z"}
MISSING = (230, 0, 0, 255)
Rect = tuple[int, int, int, int]


# --- harvesting -----------------------------------------------------------------------------------------------


def text_pixels(content: it.Content, asset: str, box: Rect, lang: str) -> dict:
    """The text pixels of one variant in the box: pixels that some other variant draws differently and that are
    not the background (the variant's most common colour in that row of the box). Unlike Frame.text this keeps
    stroke pixels that every Latin variant happens to share (signs set in the same place)."""
    imgs = [content.image(asset, lg).load() for lg in content.langs(asset, it.SRC_LANGS)]
    img = content.image(asset, lang)
    px = img.load()
    out = {}
    for y in range(box[1], box[3]):
        bg = Counter(px[x, y] for x in range(box[0], box[2])).most_common(1)[0][0]
        for x in range(box[0], box[2]):
            c = px[x, y]
            if it.near(c, bg) or all(o[x, y] == c for o in imgs):
                continue
            out[(x, y)] = c
    return out


def bands(px: dict) -> list[dict]:
    """Split text pixels into lines: runs of rows separated by empty rows. A run of at most 3 rows right above
    the next one (accents, i dots) joins it."""
    rows = sorted({y for _, y in px})
    runs: list[list[int]] = []
    for y in rows:
        if runs and y == runs[-1][-1] + 1:
            runs[-1].append(y)
        else:
            runs.append([y])
    merged: list[list[int]] = []
    i = 0
    while i < len(runs):
        r = runs[i]
        if len(r) <= 3 and i + 1 < len(runs) and runs[i + 1][0] - r[-1] <= 3 and len(runs[i + 1]) > len(r):
            runs[i + 1] = r + runs[i + 1]
        else:
            merged.append(r)
        i += 1
    return [{p: c for p, c in px.items() if r[0] <= p[1] <= r[-1]} for r in merged]


def columns(px: dict) -> list[dict]:
    """Glyphs of one line at empty columns, in absolute coordinates."""
    cols = sorted({x for x, _ in px})
    groups: list[list[int]] = []
    for x in cols:
        if groups and x == groups[-1][-1] + 1:
            groups[-1].append(x)
        else:
            groups.append([x])
    return [{p: c for p, c in px.items() if g[0] <= p[0] <= g[-1]} for g in groups]


def _strip_tail(gs: list[dict]) -> list[dict]:
    """Drop a form leader (two or more glyphs of at most 2 pixels in a row) and everything after it."""
    for i in range(len(gs) - 1):
        if len(gs[i]) <= 2 and len(gs[i + 1]) <= 2:
            return gs[:i]
    gs = list(gs)
    while gs and len(gs[-1]) <= 2:
        gs.pop()
    return gs


def match(band: dict, chars: list[str]) -> list[dict] | None:
    """Cut one line into exactly ``len(chars)`` glyphs, or None. Tried in order: empty columns; the same
    without a trailing leader; empty columns of one colour only (outlined letters touch through their outline),
    every other pixel then going to the nearest of those glyphs."""
    n = len(chars)
    full = columns(band)
    for gs in (full, _strip_tail(full)):
        if len(gs) == n:
            return gs
    for colour in it.palette(band, 4):
        key = {p: c for p, c in band.items() if it.near(c, colour, 24)}
        for gs in (columns(key), _strip_tail(columns(key))):
            if len(gs) != n:
                continue
            ranges = [(min(x for x, _ in g), max(x for x, _ in g)) for g in gs]
            if any(b[0] - a[1] < 2 for a, b in zip(ranges, ranges[1:])):
                continue
            last = ranges[-1][1]
            out: list[dict] = [{} for _ in gs]
            for (x, y), c in band.items():
                if x > last + 3 and not any(a <= x <= b for a, b in ranges):
                    continue  # leader dots after the word
                i = min(range(n), key=lambda k: 0 if ranges[k][0] <= x <= ranges[k][1]
                        else min(abs(x - ranges[k][0]), abs(x - ranges[k][1])))
                out[i][(x, y)] = c
            return out
    return None


@dataclass
class Line:
    """An English line: where it is and how it is set."""
    base: int
    x0: int
    x1: int                      # exclusive
    spacing: int
    space: int
    palette: list
    glyphs: dict = field(default_factory=dict)   # char -> (Glyph rel. to the baseline, palette of its source)
    pool: list = field(default_factory=list)     # other lines of the asset set in the same font
    word_px: dict = field(default_factory=dict)  # the English word's pixels (without a leader and price)
    rest_px: dict = field(default_factory=dict)  # a form leader and price after the word: kept, left-aligned
    raw: list = field(default_factory=list)      # the English glyphs rel. to the baseline, even when unpaired
    text: str = ""                               # the English wording of the line, when known
    font: object = None                          # the game font the line is lettered in (game_fonts.GameFont)
    _style: object = None

    def size(self) -> tuple[int | None, int | None]:
        """(capital height, x-height) of the line's plain letters, None when it has none."""
        caps = [-g.top for c, (g, _) in self.glyphs.items() if "A" <= c <= "Z" and c not in "Q"]
        xs = [-g.top for c, (g, _) in self.glyphs.items() if c in "acemnorsuvwxz"]
        return (max(caps) if caps else None, max(xs) if xs else None)

    def same_font(self, other: "Line") -> bool:
        if not self.palette or not other.palette or not it.near(self.palette[0], other.palette[0], 8):
            return False
        a, b = self.size(), other.size()
        known = [(p, q) for p, q in zip(a, b) if p is not None and q is not None]
        return bool(known) and all(p == q for p, q in known)

    @property
    def centre(self) -> float:
        return (self.x0 + self.x1) / 2


def _same_size(a: "Line", b: "Line") -> bool:
    known = [(p, q) for p, q in zip(a.size(), b.size()) if p is not None and q is not None]
    return all(p == q for p, q in known)


def baseline(gs: list[dict], chars: list[str]) -> int:
    bottoms = [max(y for _, y in g) for g, c in zip(gs, chars) if c not in DESCENDERS and c.isalnum()]
    if not bottoms:
        bottoms = [max(y for _, y in g) for g in gs]
    return Counter(bottoms).most_common(1)[0][0]


def split_lines(text: str) -> list[str]:
    return [t.strip() for t in text.split(" / ") if t.strip()]


def harvest(content: it.Content, asset: str, box: Rect, entry: dict) -> list[Line]:
    """The English lines of the area, each with the glyphs every variant gives for that line."""
    lines: list[Line] = []
    for key, lang in LANG_KEYS:
        text = entry.get(key)
        if not text or text.startswith("(") or lang not in content.langs(asset):
            continue
        try:
            px = text_pixels(content, asset, box, lang)
        except TextureError:
            continue
        bs = bands(px)
        words = split_lines(text)
        if len(bs) != len(words):
            if len(bs) == 1:
                words = [" ".join(words)]
            else:
                if lang == "en":  # lines that can't be paired with the wording: unpaired, for style and place
                    return [_line_from(_strip_tail(columns(b)) or columns(b), None, b) for b in bs
                            if len(b) > 4]
                continue
        for i, (band, word) in enumerate(zip(bs, words)):
            chars = [c for c in word if not c.isspace()]
            gs = match(band, chars)
            if gs is None:
                if lang == "en":
                    ln = _line_from(_strip_tail(columns(band)) or columns(band), None, band)
                    ln.text = word
                    lines.append(ln)
                continue
            base = baseline(gs, chars)
            if lang == "en":
                lines.append(_line_from(gs, word, band, base))
            if i >= len(lines):
                continue
            pal = it.palette(band)
            got = {c: (Glyph({(x, y - base): col for (x, y), col in g.items()}), pal) for g, c in zip(gs, chars)}
            if lang != "en" and not _same_size(lines[i], Line(0, 0, 0, 0, 0, pal, got)):
                continue  # the variant draws this line in another font
            for c, v in got.items():
                lines[i].glyphs.setdefault(c, v)
    return lines


def _line_from(gs: list[dict], word: str | None, band: dict, base: int | None = None) -> Line:
    xs = [x for x, _ in band]
    boxes = [(min(x for x, _ in g), max(x for x, _ in g)) for g in gs]
    gaps = [b[0] - a[1] - 1 for a, b in zip(boxes, boxes[1:])]
    if word is not None:
        # gaps at spaces: a space sits between glyph i and i+1 when the word has one there
        spaced, k = [], 0
        for ch in word.strip():
            if ch.isspace():
                if spaced:
                    spaced[-1] = True
                continue
            spaced.append(False)
            k += 1
        inner = [g for g, s in zip(gaps, spaced) if not s]
        outer = [g for g, s in zip(gaps, spaced) if s]
    else:
        inner, outer = gaps, []
    spacing = sorted(inner)[len(inner) // 2] if inner else 1
    space = sorted(outer)[len(outer) // 2] if outer else max(3, spacing * 3)
    if base is None:
        bottoms = [max(y for _, y in g) for g in gs if len(g) > 2]
        base = Counter(bottoms).most_common(1)[0][0] if bottoms else max(y for _, y in band)
    word_px = {p: c for g in gs for p, c in g.items()}
    rest = {p: c for p, c in band.items() if p not in word_px}
    x1 = max(x for x, _ in word_px) + 1 if rest else max(xs) + 1
    raw = [{(x - min(gx for gx, _ in g), y - base): c for (x, y), c in g.items()} for g in gs if len(g) > 2]
    return Line(base, min(xs), x1, max(0, spacing), space, it.palette(band), word_px=word_px, rest_px=rest,
                raw=raw, text=word or "")


# --- letters --------------------------------------------------------------------------------------------------


def accent_of(line: Line, sources: str, flip: bool = False) -> tuple[Glyph, int] | None:
    for c in sources:
        got = next((ln.glyphs[c] for ln in [line, *line.pool] if c in ln.glyphs), None)
        if got is not None:
            try:
                acc, _, gap = got[0].split_accent()
            except TextureError:
                continue
            if flip:
                top, bot = acc.top, acc.bottom
                acc = Glyph({(x, top + bot - y): col for (x, y), col in acc.px.items()})
            return acc, gap
    return None


def cut_letter(line: Line, ch: str) -> tuple[Glyph, list] | None:
    """``ch`` cut from the area's variants (or the asset's lines in the same font), or put together from a base
    letter and an accent cut from another letter; rows relative to the baseline, with its palette."""
    if ch in line.glyphs:
        return line.glyphs[ch]
    for other in line.pool:
        if ch in other.glyphs:
            return other.glyphs[ch]
    base = BASE_OF.get(ch)
    if base is None or cut_letter(line, base) is None:
        return None
    g, pal = cut_letter(line, base)
    if ch in "ÄÖÜäöü":
        acc = accent_of(line, DIAERESIS)
    elif ch in "Õõ":
        acc = accent_of(line, TILDE)
    else:
        acc = accent_of(line, CARON) or accent_of(line, CIRCUMFLEX, flip=True)
    if acc is None:
        return None
    return g.with_accent(*acc), pal


def style(line: Line) -> tuple[gb.Metrics, gb.StyleModel] | None:
    """How the line's letters are built and coloured (glyph_build), from its own English letters."""
    if line._style is None:
        own = {c: g.px for c, (g, pal) in line.glyphs.items() if pal is None or pal[:1] == line.palette[:1]}
        if not own:
            own = {f"#{i}": g for i, g in enumerate(line.raw)}
        if not own:
            line._style = False
        else:
            line._style = (gb.Metrics.measure(own), gb.StyleModel.learn(list(own.values())))
    return line._style or None


def font_letter(line: Line, ch: str) -> Glyph | None:
    """``ch`` from the game font the line is lettered in, in the line's colours (and outline)."""
    font, st = line.font, style(line)
    if font is None or st is None or ch not in font.glyphs:
        return None
    m, model = st
    mask = gb.dilate(set(font.glyphs[ch]), m.outline)
    return Glyph(model.paint(mask))


def letter(line: Line, ch: str) -> tuple[Glyph, list | None, str] | None:
    """The glyph for ``ch`` (rows relative to the baseline), the palette it comes in (None: already in the line's
    colours) and how it was made ("" when cut from the art), or None. A line lettered in a game font takes every
    letter from that font; otherwise letters are cut, then derived from the line's letters, then drawn new."""
    if line.font is not None:
        g = font_letter(line, ch)
        if g is not None:
            return g, None, f"font {line.font.name}"
    got = cut_letter(line, ch)
    if got is not None:
        return got[0], got[1], ""
    st = style(line)
    have = {c: g.px for c, (g, _) in line.glyphs.items()}
    for other in line.pool:
        for c, (g, _) in other.glyphs.items():
            have.setdefault(c, g.px)
    m, model = st if st else (None, None)
    made = gb.accented(ch, have, have, m, model)
    if made is None and ch in gb.ACCENT_BASE and st is not None:
        base = letter(line, gb.ACCENT_BASE[ch])
        if base is not None:
            acc = gb.drawn_accent(gb.ACCENT_KIND[ch], base[0].px, m, model)
            made = (gb.with_accent(base[0].px, acc), f"{ch}: {gb.ACCENT_BASE[ch]} ({base[2] or 'cut'}) + "
                    f"{gb.ACCENT_KIND[ch]} drawn")
    if made is None:
        made = gb.derive(ch, have)
    if made is not None:
        base_ch = gb.ACCENT_BASE.get(ch)
        pal = cut_letter(line, base_ch) if base_ch else None
        return Glyph(made[0]), (pal[1] if pal else None), made[1]
    if st is not None:
        px = gb.synth(ch, m, model)
        if px:
            return Glyph(px), None, f"{ch} drawn"
    return None


def placeholder(line: Line, ch: str) -> Glyph:
    caps = [g for c, (g, _) in line.glyphs.items() if c.isupper() or c.isdigit()]
    lows = [g for c, (g, _) in line.glyphs.items() if c.islower() and c not in DESCENDERS and c not in "bdfhklt"]
    ref = (caps if ch.isupper() or not lows else lows) or [g for g, _ in line.glyphs.values()]
    h = -min(g.top for g in ref) if ref else 5
    w = max(3, round(sum(g.w for g in ref) / len(ref))) if ref else 4
    px = {(x, y): MISSING for x in range(w) for y in range(-h, 1) if x in (0, w - 1) or y in (-h, 0)}
    return Glyph(px)


# --- rendering ------------------------------------------------------------------------------------------------


def rows_bg(img: Image.Image, box: Rect, text: dict) -> dict:
    """y -> the most common non-text colour of that row inside the box (rows with fewer than 3 such pixels are
    left out: their text pixels take the nearest pixel instead)."""
    px = img.load()
    out = {}
    for y in range(box[1], box[3]):
        cnt = Counter(px[x, y] for x in range(box[0], box[2]) if (x, y) not in text)
        if cnt and cnt.most_common(1)[0][1] >= 3:
            out[y] = cnt.most_common(1)[0][0]
    return out


def leader_dots(line: Line) -> tuple[int, int, int, tuple] | None:
    """(row, step, x of the first dot, colour) of the form leader after the line's word, or None."""
    singles = sorted((x, y, c) for (x, y), c in line.rest_px.items()
                     if not any((x + d, y + e) in line.rest_px for d in (-1, 0, 1) for e in (-1, 0, 1) if d or e))
    rows = Counter(y for _, y, _ in singles)
    if not rows:
        return None
    row, n = rows.most_common(1)[0]
    xs = [x for x, y, _ in singles if y == row]
    if n < 2:
        return None
    step = Counter(b - a for a, b in zip(xs, xs[1:])).most_common(1)[0][0]
    return row, step, xs[0], next(c for x, y, c in singles if y == row)


def fill_text(img: Image.Image, text: dict, row_bg: dict | None = None) -> None:
    """Replace the text pixels with their row's background (``row_bg``: y -> colour), else with the nearest
    non-text pixel of the same row."""
    pix = img.load()
    for (x, y) in text:
        if row_bg and y in row_bg:
            pix[x, y] = row_bg[y]
            continue
        for d in range(1, 60):
            near = [nx for nx in (x - d, x + d) if 0 <= nx < img.width and (nx, y) not in text]
            if near:
                pix[x, y] = pix[near[0], y]
                break


@dataclass
class Candidate:
    label: str
    image: Image.Image
    fits: bool
    missing: str = ""
    failed: str = ""
    made: list = field(default_factory=list)    # letters not cut from the art: how each was made
    fonts: list = field(default_factory=list)   # game fonts the lines are set in


def render_text(content: it.Content, asset: str, box: Rect, lines: list[Line], text: str,
                base: Image.Image | None = None) -> Candidate:
    """``base``: the clean base of the sheet (tools/image_clean.py), drawn on as it is instead of clearing the
    English letters here."""
    out = (base or content.image(asset, "en")).copy()
    en_text = text_pixels(content, asset, box, "en")
    kept = {p for ln in lines for p in ln.rest_px}
    row_bg = rows_bg(content.image(asset, "en"), box, en_text)
    if base is None:
        fill_text(out, {p: c for p, c in en_text.items() if p not in kept}, row_bg)
    words = split_lines(text)
    if len(words) > len(lines):
        pitch = (lines[1].base - lines[0].base) if len(lines) > 1 else 0
        if not pitch:
            tops = [g.top for g, _ in lines[0].glyphs.values()] + [min(y for _, y in r) for r in lines[0].raw]
            pitch = max(4, -min(tops, default=-6) + 3)
        extra = [replace(lines[-1], base=lines[-1].base + pitch * (k + 1), rest_px={})
                 for k in range(len(words) - len(lines))]
        if len(lines) == 1:  # one English line: centre the block on it
            shift = -(pitch * len(extra)) // 2
            lines = [replace(ln, base=ln.base + shift) for ln in [lines[0], *extra]]
        else:
            lines = lines + extra
    elif len(words) < len(lines) and len(words) == 1 and len(lines) == 2:
        # one Estonian line for two English ones: the bigger English line (more glyphs) sets the font
        lines = [max(lines, key=lambda ln: (len(ln.glyphs), len(ln.raw)))]
    pix = out.load()
    x0, y0, x1, y1 = box
    fits, missing, made = True, [], []
    for line, word in zip(lines, words):
        placed, x = [], 0
        for i, ch in enumerate(word):
            if ch == " ":
                x += line.space
                continue
            got = letter(line, ch)
            if got is None:
                missing.append(ch)
                got = (placeholder(line, ch), None, "")
            elif got[2]:
                made.append(got[2])
            if placed and word[i - 1] != " ":
                x += line.spacing
            placed.append((x, got[0], got[1]))
            x += got[0].w
        left = line.x0 if line.rest_px else round(line.centre - x / 2)
        if line.rest_px:  # the leader gives way to a longer word
            fill_text(out, {p: c for p, c in line.rest_px.items() if p[0] < left + x + 3}, row_bg)
            dots = leader_dots(line)
            if dots:  # shared leader dots under a longer word go; a shorter word gets the leader extended
                row, step, first, colour = dots
                for lx in range(left, left + x + 3):
                    if pix[lx, row] == colour and row in row_bg:
                        pix[lx, row] = row_bg[row]
                for lx in range(first - step, left + x + 2, -step):
                    pix[lx, row] = colour
        for gx, g, pal in placed:
            recol = (lambda c: c) if pal is None or pal[:1] == line.palette[:1] else it.rank_map(pal, line.palette)
            for (px_, py), c in g.px.items():
                ax, ay = left + gx + px_, line.base + py
                if not (x0 <= ax < x1 and y0 <= ay < y1):
                    fits = False
                if 0 <= ax < out.width and 0 <= ay < out.height:
                    pix[ax, ay] = c if c == MISSING else recol(c)
    return Candidate(text, out, fits, "".join(sorted(set(missing))), made=list(dict.fromkeys(made)),
                     fonts=sorted({ln.font.name for ln in lines if ln.font is not None}))


def candidate_texts(entry: dict) -> list[str]:
    seen, out = set(), []
    for t in [entry.get("et"), *(entry.get("alternatives") or [])]:
        if not t:
            continue
        t = t.strip()
        if t.startswith("(") and t.endswith(")"):
            t = t[1:-1]
        key = re.sub(r"\s*\(.*\)$", "", t).strip() if not t.lower().startswith(("use ", "keep")) else t
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    return out[:4]


def asset_lines(content: it.Content, asset: str, regions: list[tuple[Rect, dict]]) -> list[Line]:
    """Every English line of every text region of the asset, with its glyphs (the pool other lines in the same
    font borrow letters from)."""
    out = []
    for rect, entry in regions:
        box = (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])
        out += harvest(content, asset, box, entry)
    return out


def detect_fonts(lines: list[Line], fonts: list) -> None:
    """Set ``line.font`` where the line is lettered in a game font: its paired letters (shape of their ink
    colour, or all their pixels) match the font's glyphs, or, for a line that could not be paired, its English
    wording laid out in the font reproduces the line's shape."""
    for line in lines:
        if line.glyphs:
            own = {c: g for c, (g, pal) in line.glyphs.items() if pal is None or pal[:1] == line.palette[:1]}
            for mode in ("all", "ink"):
                letters = {}
                for c, g in own.items():
                    ink = it.palette(g.px, 1)[0] if mode == "ink" else None
                    sh = gf.shape(g.px, ink)
                    if sh:
                        x0 = min(x for x, _ in sh)
                        letters[c] = {(x - x0, y) for x, y in sh}
                found = gf.best_font(fonts, letters)
                if found is not None:
                    line.font = found
                    break
        elif line.text and line.raw:
            shape = {(x - line.x0, y - line.base) for (x, y) in line.word_px}
            line.font = gf.match_line(fonts, line.text, shape, line.spacing)


# --- areas lettered in a game font ------------------------------------------------------------------------------


@dataclass
class Label:
    """One English line of the area found in a game font: its rows (one per wrapped row: a list of found words)."""
    text: str
    rows: list


def font_labels(content: it.Content, asset: str, box: Rect, entry: dict) -> list[Label]:
    """The English lines of the area found word by word in a game font (game_fonts.find_word), or [] when the
    area is not lettered in one. The font is the one that finds the most words; a line may wrap onto a second
    row (the controller maps wrap "Move Cursor / In Menu")."""
    en_text = entry.get("en") or ""
    lines = split_lines(en_text)
    if not lines:
        return []
    img = content.image(asset, "en")
    sets = gf.colour_sets(img, box)
    area = (box[2] - box[0]) * (box[3] - box[1])
    sets = {c: p for c, p in sets.items() if len(p) < 0.3 * area}
    words = sorted({w for ln in lines for w in ln.split() if sum(ch.isalnum() for ch in w) >= 2})
    best: tuple[int, list] = (0, [])
    for font in gf.load_cached(content.root):
        hits = []
        for w in words:
            if all(font.has(ch) for ch in w):
                hits += gf.find_word(font, w, sets)
        n = len({h.word for h in hits})
        if n > best[0]:
            best = (n, hits)
    n, hits = best
    if n < 2 and not (n == 1 and len(words) == 1 and len(words[0]) >= 3):
        return []
    # one font, one colour: the commonest among the hits
    colour = Counter(h.colour for h in hits).most_common(1)[0][0]
    hits = [h for h in hits if h.colour == colour]
    # rows: words on one baseline, close together
    hits.sort(key=lambda h: (h.base, h.x))
    rows: list[list] = []
    for h in hits:
        r = rows[-1] if rows else None
        if r and r[-1].base == h.base and 0 <= h.x - max(x for x, _ in r[-1].pixels) <= 3 * h.font.space + 2:
            r.append(h)
        else:
            rows.append([h])
    used: set[int] = set()
    out = []
    # a line may be drawn more than once (both bumpers say "Swap Tool"): keep matching until no row is left
    todo = sorted(lines, key=lambda t: -len(t.split()))

    def words_of(r):
        return [h.word for h in r]

    def centre(r):
        return (r[0].x + max(x for x, _ in r[-1].pixels)) / 2

    def full(ws):
        for i, r in enumerate(rows):
            if i in used:
                continue
            if words_of(r) == ws:
                return [i]
            k = len(r)
            if words_of(r) == ws[:k] and k < len(ws):
                for j, r2 in enumerate(rows):
                    if (j not in used and j != i and 0 < r2[0].base - r[0].base <= 30
                            and words_of(r2) == ws[k:] and abs(centre(r2) - centre(r)) <= 20):
                        return [i, j]
        return None
    matched = set()
    queue = list(todo)
    while queue:
        text = queue.pop(0)
        pick = full(text.split())
        if pick:
            used.update(pick)
            matched.add(text)
            out.append(Label(text, [rows[i] for i in pick]))
            queue.append(text)
    # second pass, for lines found nowhere: a row holding most of the line (a word whose letters are kerned
    # differently isn't found), the missing words cleared by their width
    second = [t for t in todo if t not in matched]
    while second:
        text = second.pop(0)
        ws = text.split()
        best = None
        for i, r in enumerate(rows):
            k = len(r)
            if i in used or k >= len(ws):
                continue
            starts = [j for j in range(len(ws) - k + 1) if ws[j:j + k] == words_of(r)]
            share = sum(len(w) for w in words_of(r)) / max(1, sum(len(w) for w in ws))
            if starts and share >= 0.5 and (best is None or share > best[0]):
                best = (share, i, starts[0], k)
        if best:
            _, i, j, k = best
            rows[i] = _extend(img, rows[i], ws[:j], ws[j + k:])
            used.add(i)
            out.append(Label(text, [rows[i]]))
            second.append(text)
    return out


def _extend(img: Image.Image, row: list, before: list[str], after: list[str]) -> list:
    """The row with the words it misses before and after it: the pixels of its ink colour where they would be
    (their width in the font, a space apart), on the rows its letters use."""
    f = row[0]
    font, colour, sp = f.font, f.colour, f.spacing
    ys = [y for h in row for _, y in h.pixels]
    y0, y1 = min(ys) - 2, max(ys) + 3
    px = img.load()
    out = list(row)
    x = row[0].x
    for w in reversed(before):
        _, width = gf.layout(font, w, sp)
        x1, x = x - font.space + 1, x - font.space - width - 3
        pix = {(a, b) for a in range(x, x1) for b in range(y0, y1)
               if 0 <= a < img.width and 0 <= b < img.height and px[a, b] == colour}
        out.insert(0, gf.Found(w, font, sp, colour, x, f.base, pix, {}))
    x = max(a for a, _ in row[-1].pixels) + 1
    for w in after:
        _, width = gf.layout(font, w, sp)
        x0 = x + font.space - 2
        x = x0 + width + 4
        pix = {(a, b) for a in range(x0, x) for b in range(y0, y1)
               if 0 <= a < img.width and 0 <= b < img.height and px[a, b] == colour}
        out.append(gf.Found(w, font, sp, colour, x0, f.base, pix, {}))
    return [h for h in out if h.pixels] or row


def _wrap(text: str, n: int, width=len) -> list[str]:
    """``text`` split at spaces into ``n`` rows (fewer when it has fewer words) whose widest row (``width``) is
    as narrow as possible."""
    ws = text.split()
    n = max(1, min(n, len(ws)))
    if n == 1:
        return [" ".join(ws)]
    best = None
    for cuts in combinations(range(1, len(ws)), n - 1):
        rows = [" ".join(ws[a:b]) for a, b in zip((0, *cuts), (*cuts, len(ws)))]
        key = (max(width(r) for r in rows), rows)
        if best is None or key < best:
            best = key
    return best[1]


def label_pitch(labels: list[Label], font) -> int:
    """Rows between two wrapped rows of one label (as the art wraps them), else the font's height plus one."""
    diffs = [b[0].base - a[0].base for lb in labels for a, b in zip(lb.rows, lb.rows[1:]) if b[0].base > a[0].base]
    if diffs:
        return min(diffs)
    ys = [y for g in font.glyphs.values() for _, y in g]
    return max(ys) - min(ys) + 2


def font_render(content: it.Content, asset: str, box: Rect, labels: list[Label], entry: dict,
                text: str, base: Image.Image | None = None) -> Candidate:
    """The Estonian lines set in the game font where the English ones were: each English line cleared (its
    pixels and its shade), the Estonian line centred on it on the same baseline, wrapped onto as many rows as the
    English. A line that doesn't fit so (it leaves the area, covers art or another label) is wrapped onto one or
    two more rows at the art's own row pitch, the block centred on the English label, when that fits."""
    en = content.image(asset, "en")
    out = (base or en).copy()
    found = [h for lb in labels for r in lb.rows for h in r]
    shade = gf.find_shade(found[0], en) if found else {}
    clear = {}
    for h in found:
        for p in h.pixels:
            clear[p] = h.colour
            for (dx, dy), c in shade.items():
                q = (p[0] + dx, p[1] + dy)
                if q not in h.pixels and en.getpixel(q) == c:
                    clear[q] = c
    if base is None:
        fill_text(out, clear)
    bg = Counter(out.getpixel(p) for p in clear).most_common(1)[0][0] if clear else None
    en_lines = split_lines(entry.get("en") or "")
    et_lines = split_lines(text)
    pix = out.load()
    fits = True
    font = found[0].font if found else None
    colour = found[0].colour if found else None
    pitch = label_pitch(labels, font) if font else 0
    missing: list[str] = []
    taken: set = set()  # pixels (and a 2 px margin) of the Estonian labels already set
    wrapped: list[str] = []
    index = {t: i for i, t in reversed(list(enumerate(en_lines)))}

    def set_rows(lb: Label, rows: list[str], align: str = "centre") -> dict:
        """Pixels of ``rows`` placed on the label: its own rows first, extra rows at ``pitch`` below, the whole
        block moved up by half the extra height so it stays centred on the English label."""
        sp = lb.rows[0][0].spacing
        bases = [r[0].base for r in lb.rows]
        centres = [(r[0].x + max(x for x, _ in r[-1].pixels) + 1) / 2 for r in lb.rows]
        mid = sum(centres) / len(centres)
        extra = len(rows) - len(bases)
        if extra > 0:
            bases = bases + [bases[-1] + pitch * (k + 1) for k in range(extra)]
            shift = {"centre": (pitch * extra) // 2, "below": 0, "above": pitch * extra}[align]
            bases = [b - shift for b in bases]
            centres = [mid] * len(rows)
        draw = {}
        for et_row, base, cx in zip(rows, bases, centres):
            lay, w = gf.layout(font, et_row, sp)
            left = round(cx - w / 2)
            draw.update({(left + x, base + y): colour for x, y in lay})
        for (dx, dy), c in shade.items():
            for (x, y) in list(draw):
                draw.setdefault((x + dx, y + dy), c)
        return draw

    def free(x: int, y: int) -> bool:
        return box[0] <= x < box[2] and box[1] <= y < box[3] and (pix[x, y] == bg or (x, y) in clear)

    def bad(draw: dict) -> int:
        """Pixels not on the background (or where English text was), on another label, or without a free pixel
        around them: a label must not touch the art or the edge."""
        return sum(not (free(x, y) and (x, y) not in taken
                        and all((x + dx, y + dy) in draw or free(x + dx, y + dy)
                                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))))
                   for (x, y) in draw)

    for lb in labels:
        i = index.get(lb.text)
        if i is None or i >= len(et_lines):
            continue
        line = et_lines[i]
        missing += [ch for ch in line if ch != " " and not font.has(ch)]
        sp = lb.rows[0][0].spacing

        def width(r, sp=sp):
            return gf.layout(font, r, sp)[1]
        n = len(lb.rows)
        draw = set_rows(lb, _wrap(line, n, width))
        best = (bad(draw), 0, draw, None)
        if best[0]:  # more rows: centred on the English label, or added below or above it; fewest clashes wins
            for more in (n + 1, n + 2):
                if more > len(line.split()):
                    break
                rows = _wrap(line, more, width)
                for k, align in enumerate(("centre", "below", "above")):
                    trial = set_rows(lb, rows, align)
                    key = (bad(trial), more * 3 + k, trial, " / ".join(rows))
                    if key[:2] < best[:2]:
                        best = key
        draw = best[2]
        if best[3]:
            wrapped.append(best[3])
        if best[0]:
            fits = False
        for (x, y), c in draw.items():
            if 0 <= x < out.width and 0 <= y < out.height:
                pix[x, y] = c
        taken |= {(x + dx, y + dy) for x, y in draw for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2)}
    made = [f"wrapped: {w}" for w in wrapped]
    return Candidate(text, out, fits, "".join(sorted(set(missing))), made=made, fonts=[font.name] if font else [])


def candidates(content: it.Content, asset: str, rect: Rect, entry: dict, pool: list[Line] = (),
               base: Image.Image | None = None) -> list[Candidate]:
    """Renders of the area's candidate texts; ``rect`` is (x, y, w, h) as in the inventory; ``pool`` the
    asset's other lines (see asset_lines)."""
    box = (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])
    lines = None
    labels = None
    out = []
    for text in candidate_texts(entry):
        low = text.lower()
        if low.startswith("keep"):
            out.append(Candidate(text, content.image(asset, "en"), True))
            continue
        if low.startswith("use ") and "international" in low:
            p = content.root / f"{asset}_international.png"
            if p.exists():
                out.append(Candidate(text, Image.open(p).convert("RGBA"), True))
            continue
        if labels is None:
            labels = font_labels(content, asset, box, entry)
        if labels:
            out.append(font_render(content, asset, box, labels, entry, text, base))
            continue
        if lines is None:
            lines = harvest(content, asset, box, entry)
            if callable(pool):
                pool = pool()
            for line in lines:
                line.pool = [o for o in pool if o.glyphs is not line.glyphs and line.same_font(o)]
            detect_fonts(lines, gf.load_cached(content.root))
        if not lines:
            out.append(Candidate(text, content.image(asset, "en"), False, "",
                                 "no automatic render: the English lines could not be matched to the text"))
            continue
        out.append(render_text(content, asset, box, lines, text, base))
    return out


# --- pages ----------------------------------------------------------------------------------------------------


def magnify(img: Image.Image, box: Rect, scale: int) -> Image.Image:
    crop = img.crop(box)
    bg = Image.new("RGBA", crop.size, (255, 0, 255, 255))
    bg.alpha_composite(crop)
    return bg.resize((crop.width * scale, crop.height * scale), Image.NEAREST)


def view_box(rect: Rect, img: Image.Image, pad: int = 6) -> Rect:
    x, y, w, h = rect
    return (max(0, x - pad), max(0, y - pad), min(img.width, x + w + pad), min(img.height, y + h + pad))


CSS = """
:root{--bg:#faf7f0;--fg:#222;--muted:#666;--line:#ddd;--card:#fff;--warn:#b03000}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#1c1c1c;--fg:#eee;--muted:#aaa;
 --line:#444;--card:#262626;--warn:#ff8a60}}
:root[data-theme="dark"]{--bg:#1c1c1c;--fg:#eee;--muted:#aaa;--line:#444;--card:#262626;--warn:#ff8a60}
body{font:14px/1.4 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 16px 40px}
h1{font-size:22px} h2{margin:28px 0 8px;font-size:17px;border-bottom:2px solid var(--line)}
.area{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:10px;margin:10px 0}
.row{display:flex;flex-wrap:wrap;gap:14px;align-items:flex-start}
figure{margin:0;max-width:100%} figcaption{font-size:12px;color:var(--muted)}
img{image-rendering:pixelated;display:block;max-width:100%;height:auto}
.warn{color:var(--warn)} .muted{color:var(--muted);font-size:12px}
"""


def _fig(path: Path, rel: str, caption: str) -> str:
    return f'<figure><img src="{rel}" alt=""><figcaption>{caption}</figcaption></figure>'


def write_page(phase: str, content: it.Content, images: Path, out: Path, scale: int = 4) -> dict:
    """Write ``out/<phase>/index.html``. Returns {"shipped": [...], "candidates": [(row label, [texts])]}."""
    import importlib

    import image_sheet

    d = out / phase
    d.mkdir(parents=True, exist_ok=True)
    cut = it.Cutter(content)
    parts = [f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
             f"<title>Images phase {phase}</title><style>{CSS}</style><h1>Images phase {phase}</h1>",
             f"<p class=muted>English above, Estonian below, {scale}× nearest-neighbour; magenta = transparent.</p>"]
    report: dict = {"shipped": [], "candidates": []}
    try:
        mod = importlib.import_module(f"image_areas_{phase.lower()}")
        areas = mod.AREAS
    except ModuleNotFoundError:
        mod, areas = None, []
    parts.append(f"<h2>Shipped: owner decided ({len(areas)})</h2>")
    for area in areas:
        en = content.image(area.asset, "en")
        et = it.render(cut, area)
        box = area.context or (area.box[0] - 6, area.box[1] - 6, area.box[2] + 6, area.box[3] + 6)
        magnify(en, box, scale).save(d / f"{area.id}.en.png")
        magnify(et, box, scale).save(d / f"{area.id}.et.png")
        report["shipped"].append(area.id)
        parts.append(f"<div class=area><b>{html.escape(area.id)}</b> → <b>{html.escape(area.word)}</b>"
                     f"<div class=muted>{html.escape(area.asset)} {list(area.box)}; {html.escape(area.note)}</div>"
                     f"<div class=row>{_fig(d, area.id + '.en.png', 'English')}"
                     f"{_fig(d, area.id + '.et.png', 'Estonian (shipped)')}</div></div>")
    inv = json.loads((images / "inventory.json").read_text(encoding="utf-8"))
    tx = json.loads((images / "transcriptions.json").read_text(encoding="utf-8"))
    dpath = images / "decisions.json"
    decisions = json.loads(dpath.read_text(encoding="utf-8"))["decisions"] if dpath.exists() else {}
    not_fitting = getattr(mod, "NOT_FITTING", {})
    rows = []
    for r in image_sheet.build_rows(inv, tx):
        if r["phase"] != phase or r["entry"]["kind"] != "text":
            continue
        dec = image_sheet.decision_for(r, decisions)
        why = next((not_fitting[g["id"]] for g in r["regions"] if g["id"] in not_fitting), None)
        if dec is None:
            rows.append(r)
        elif why is not None:  # decided, but it does not fit: its text first, then the alternatives
            e = dict(r["entry"], et=dec.get("text"))
            rows.append(dict(r, entry=e, why=why))
    parts.append(f"<h2>Waiting for the owner: candidates, not shipped ({len(rows)})</h2>"
                 "<p class=muted>Rows marked “owner decided, does not fit” show the decided text first.</p>")
    pools: dict[str, list[Line]] = {}
    text_rows = [r for r in image_sheet.build_rows(inv, tx) if r["entry"]["kind"] == "text"]
    for n, row in enumerate(rows):
        e, region = row["entry"], row["regions"][0]
        asset, rect = region["asset"], tuple(region["rect"])
        en = content.image(asset, "en")
        vb = view_box(rect, en)
        stem = f"cand{n:02d}"
        magnify(en, vb, scale).save(d / f"{stem}.en.png")
        figs = [_fig(d, f"{stem}.en.png", "English")]
        if asset not in pools:
            pools[asset] = asset_lines(content, asset, [(tuple(g["rect"]), r["entry"]) for r in text_rows
                                                        for g in r["regions"] if g["asset"] == asset])
        cands = candidates(content, asset, rect, e, pools[asset])
        texts = []
        for k, c in enumerate(cands):
            magnify(c.image, vb, scale).save(d / f"{stem}.c{k}.png")
            flags = [c.failed] if c.failed else []
            if not c.fits and not c.failed:
                flags.append("does not fit")
            if c.missing:
                flags.append(f"no letter for {c.missing} (red box)")
            cap = html.escape(c.label) + (f" <span class=warn>({'; '.join(flags)})</span>" if flags else "")
            figs.append(_fig(d, f"{stem}.c{k}.png", cap))
            texts.append(c.label + (f" [{'; '.join(flags)}]" if flags else ""))
        label = f"{e['en']} ({len(row['regions'])}× {asset})" + (" [owner decided, does not fit]" if "why" in row else "")
        if any(c.failed for c in cands):  # show the official variants: the owner sees the font and the room
            for lg in content.langs(asset, it.LATIN[1:]):
                magnify(content.image(asset, lg), vb, scale).save(d / f"{stem}.{lg}.png")
                figs.append(_fig(d, f"{stem}.{lg}.png", f"official {lg}"))
        report["candidates"].append((label, texts))
        regions = ", ".join(r["id"] for r in row["regions"])
        why = f"<div class=warn>Owner decided, does not fit: {html.escape(row['why'])}</div>" if "why" in row else ""
        parts.append(f"<div class=area><b>{html.escape(e['en'])}</b> <span class=muted>{html.escape(e['what'])}"
                     f"</span><div class=muted>{html.escape(regions)}</div>{why}<div class=row>{''.join(figs)}</div>"
                     "</div>")
    (d / "index.html").write_text("\n".join(parts), encoding="utf-8")
    return report


def e_rows(rows: list[dict], decisions: dict) -> list[dict]:
    """The phase E rows of the sheet (image_sheet.build_rows): every text row of phases B-D the owner has not
    decided, and the decided ones that don't fit (image_areas_e.DECIDED_NOT_FITTING), those with the owner's text
    first and shorter alternatives after it. Each row gets ``old_phase`` and, when decided, ``decided``. Cards the
    owner restarted (image_superseded.SUPERSEDED) are left out: their renders are on the E2 page."""
    import image_areas_e as ae
    import image_sheet
    import image_superseded

    out = []
    for r in rows:
        if r["phase"] not in "BCD" or r["entry"]["kind"] != "text":
            continue
        if image_superseded.superseded(g["id"] for g in r["regions"]):  # restarted on the E2 page
            continue
        dec = image_sheet.decision_for(r, decisions)
        rid = next((g["id"] for g in r["regions"] if g["id"] in ae.DECIDED_NOT_FITTING), None)
        if dec is None:
            out.append(dict(r, old_phase=r["phase"]))
        elif rid is not None:
            alts = ae.EXTRA_ALTERNATIVES.get(rid, []) + list(r["entry"].get("alternatives") or [])
            e = dict(r["entry"], et=ae.DECIDED_NOT_FITTING[rid], alternatives=alts)
            out.append(dict(r, entry=e, old_phase=r["phase"], decided=dec.get("text")))
    return out


def hand_candidates(cut: it.Cutter, cand, on_clean: bool = False) -> list[Candidate]:
    """Renders of a hand recipe (image_areas_e.Candidate): each text with its overrides; it fits when the strict
    render (the one that would ship) succeeds."""
    out = []
    for text, over in cand.texts:
        area = replace(cand.area, on_clean=on_clean, **over)
        if text.lower().startswith("keep"):
            out.append(Candidate(text, cut.content.image(area.asset, "en"), True))
            continue
        try:
            img, fits = it.render(cut, area, text), True
        except TextureError:
            img, fits = it.render(cut, area, text, strict=False), False
        label = text + (f" (spacing {over['spacing']})" if "spacing" in over else "")
        made = [v for k, v in cand.drawn.items() if k in text]
        out.append(Candidate(label, img, fits, made=made))
    return out


E_CSS = CSS + """
nav{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:13px} nav a{color:inherit}
.ok{color:#2a7a2a} @media (prefers-color-scheme: dark){:root:not([data-theme="light"]) .ok{color:#7c7}}
h3{margin:22px 0 6px;font-size:15px} .badge{font-size:12px;padding:1px 6px;border-radius:8px;border:1px solid var(--line)}
"""


def write_phase_e(content: it.Content, images: Path, out: Path, scale: int = 4) -> dict:
    """``out/E/index.html``: every area not shipped yet, grouped by image, English then each Estonian candidate,
    with its fit status and how its letters were made; the shipped changes of this phase (before/after) first."""
    import shutil

    import image_areas_c
    import image_areas_e as ae
    import image_clean
    import image_sheet

    d = out / "E"
    d.mkdir(parents=True, exist_ok=True)
    cut = it.Cutter(content)
    inv = json.loads((images / "inventory.json").read_text(encoding="utf-8"))
    tx = json.loads((images / "transcriptions.json").read_text(encoding="utf-8"))
    dpath = images / "decisions.json"
    decisions = json.loads(dpath.read_text(encoding="utf-8"))["decisions"] if dpath.exists() else {}
    all_rows = image_sheet.build_rows(inv, tx)
    rows = e_rows(all_rows, decisions)
    hand = {c.region: c for c in ae.CANDIDATES}
    clean_regions = set(image_clean.by_region())
    report: dict = {"rows": [], "changed": []}
    body = []
    # shipped changes: the RENTSEL L (owner feedback 2026-12-07)
    body.append("<h2 id=shipped>Shipped changes in this phase</h2>")
    for area in image_areas_c.AREAS:
        if not area.id.startswith("sign-sewer-"):
            continue
        box = area.context
        magnify(content.image(area.asset, "en"), box, scale).save(d / f"{area.id}.en.png")
        magnify(it.render(cut, area), box, scale).save(d / f"{area.id}.after.png")
        figs = [_fig(d, f"{area.id}.en.png", "English")]
        before = out / "C" / f"{area.id}.et.png"
        if before.exists():
            shutil.copy2(before, d / f"{area.id}.before.png")
            figs.append(_fig(d, f"{area.id}.before.png", "before (phase C)"))
        figs.append(_fig(d, f"{area.id}.after.png", "after: L as tall as the other letters"))
        report["changed"].append(area.id)
        body.append(f"<div class=area><b>{html.escape(area.id)}</b> → RENTSEL <div class=muted>The L is now en's E "
                    f"without its top and middle bars (it was tr's L, a row shorter).</div>"
                    f"<div class=row>{''.join(figs)}</div></div>")
    for area in ae.AREAS:  # the owner's exact text that now fits: shipped
        box = area.context
        magnify(content.image(area.asset, "en"), box, scale).save(d / f"{area.id}.en.png")
        magnify(it.render(cut, area), box, scale).save(d / f"{area.id}.after.png")
        figs = [_fig(d, f"{area.id}.en.png", "English"), _fig(d, f"{area.id}.after.png",
                                                             f"{html.escape(area.word)} — <span class=ok>fits, shipped</span>")]
        for k, (text, over) in enumerate(ae.SHIPPED_ALTERNATIVES.get(area.id, [])):
            try:
                img, fits = it.render(cut, replace(area, **over), text), True
            except TextureError:
                img, fits = it.render(cut, replace(area, **over), text, strict=False), False
            magnify(img, box, scale).save(d / f"{area.id}.alt{k}.png")
            status = "<span class=ok>fits</span>" if fits else "<span class=warn>does not fit</span>"
            figs.append(_fig(d, f"{area.id}.alt{k}.png", f"{html.escape(text)} — {status} (not shipped)"))
        report["changed"].append(area.id)
        body.append(f"<div class=area><b>{html.escape(area.id)}</b> → {html.escape(area.word)} <span class=badge>"
                    f"new patch</span><div class=muted>{html.escape(area.note)}</div>"
                    f"<div class=row>{''.join(figs)}</div></div>")
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r["regions"][0]["asset"], []).append(r)
    pools: dict[str, list] = {}
    text_rows = [r for r in all_rows if r["entry"]["kind"] == "text"]
    nav = []
    counts = {"areas": 0, "rendered": 0, "fits": 0, "rows": 0, "unusable": 0, "usable_fit": 0}
    for gi, (asset, grows) in enumerate(sorted(groups.items())):
        nav.append(f'<a href="#g{gi}">{html.escape(asset)} ({len(grows)})</a>')
        body.append(f"<h3 id=g{gi}>{html.escape(asset)}</h3>")
        for row in grows:
            n = counts["rows"]
            counts["rows"] += 1
            counts["areas"] += len(row["regions"])
            e, region = row["entry"], row["regions"][0]
            rect = ae.rect_of(region["id"], tuple(region["rect"]))
            en = content.image(asset, "en")
            stem = f"e{n:03d}"
            if region["id"] in hand:
                cands = hand_candidates(cut, hand[region["id"]], region["id"] in clean_regions)
                vb = hand[region["id"]].area.context or view_box(rect, en)
                note = hand[region["id"]].note
            else:
                vb = view_box(rect, en)
                note = ""

                def pool(asset=asset):
                    if asset not in pools:
                        pools[asset] = asset_lines(content, asset, [(tuple(g["rect"]), r["entry"]) for r in text_rows
                                                                    for g in r["regions"] if g["asset"] == asset])
                    return pools[asset]
                # areas with a clean base (tools/image_clean.py) are drawn on it, not cleared per render
                base = image_clean.clean_sheet(content, asset) if region["id"] in clean_regions else None
                cands = candidates(content, asset, rect, e, pool, base)
            magnify(en, vb, scale).save(d / f"{stem}.en.png")
            figs = [_fig(d, f"{stem}.en.png", "English")]
            texts = []
            for k, c in enumerate(cands):
                magnify(c.image, vb, scale).save(d / f"{stem}.c{k}.png")
                if c.failed:
                    status = f"<span class=warn>{html.escape(c.failed)}</span>"
                elif c.fits:
                    status = "<span class=ok>fits</span>"
                else:
                    status = "<span class=warn>does not fit</span>"
                extra = []
                if c.fonts:
                    extra.append("game font " + ", ".join(c.fonts))
                if c.made:
                    extra.append("built: " + "; ".join(c.made))
                if c.missing:
                    extra.append(f"no letter for {c.missing} (red box)")
                cap = (f"{html.escape(c.label)} — {status}"
                       + (f"<br><span class=muted>{html.escape(' · '.join(extra))}</span>" if extra else ""))
                figs.append(_fig(d, f"{stem}.c{k}.png", cap))
                texts.append({"text": c.label, "fits": c.fits and not c.failed, "failed": c.failed,
                              "fonts": c.fonts, "made": c.made, "missing": c.missing})
                if not c.failed and not c.label.lower().startswith(("keep", "use ")):
                    counts["rendered"] += 1
                    counts["fits"] += bool(c.fits)
            unusable = region["id"] in ae.UNUSABLE and region["id"] not in hand
            if unusable:  # checked by eye: show the official variants, the owner sees the font and the room
                counts["unusable"] += 1
                for lg in content.langs(asset, it.SRC_LANGS[1:]):
                    magnify(content.image(asset, lg), vb, scale).save(d / f"{stem}.{lg}.png")
                    figs.append(_fig(d, f"{stem}.{lg}.png", f"official {lg}"))
            elif any(t["fits"] for t in texts):
                counts["usable_fit"] += 1
            decided = ("<div class=warn>Automatic render unusable (checked by eye): needs a hand recipe; the "
                       "official variants are shown for the font and the room.</div>") if unusable else ""
            decided += (f"<div class=warn>Owner decided: {html.escape(row['decided'])} — does not fit as decided; "
                       "renders of it and of shorter alternatives below.</div>") if "decided" in row else ""
            regions = ", ".join(g["id"] for g in row["regions"])
            body.append(f"<div class=area><b>{html.escape(e['en'] or '')}</b> <span class=badge>was phase "
                        f"{row['old_phase']}</span> <span class=muted>{html.escape(e.get('what') or '')}</span>"
                        f"<div class=muted>{html.escape(regions)}</div>{decided}"
                        + (f"<div class=muted>{html.escape(note)}</div>" if note else "")
                        + f"<div class=row>{''.join(figs)}</div></div>")
            report["rows"].append({"en": e["en"], "regions": [g["id"] for g in row["regions"]], "unusable": unusable,
                                   "old_phase": row["old_phase"], "decided": row.get("decided"),
                                   "candidates": texts})
    head = (f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>Images phase E</title><style>{E_CSS}</style><h1>Images phase E</h1>"
            f"<p class=muted>Every image area not shipped yet ({counts['rows']} rows, {counts['areas']} areas), "
            f"grouped by image; {counts['unusable']} rows have an automatic render that is unusable (marked, with the "
            "official variants). English first, then each Estonian candidate at {scale}× (nearest neighbour; magenta "
            "= transparent), marked whether it fits. Letters come, in this order, from the area's own variants, the "
            "game font the area is lettered in, or are built from the area's letters (listed under each picture). "
            "Nothing here ships until the owner chooses.</p>"
            f"<nav><a href=#shipped>shipped changes</a>{''.join(nav)}</nav>")
    (d / "index.html").write_text(head + "\n".join(body), encoding="utf-8")
    (d / "report.json").write_text(json.dumps(dict(report, counts=counts), ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    report["counts"] = counts
    return report


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=list("BCDE"))
    ap.add_argument("--content", type=Path)
    ap.add_argument("--images", type=Path, default=Path("~/sdvet/images").expanduser())
    ap.add_argument("--out", type=Path, default=Path("~/sdvet/images/previews").expanduser())
    ap.add_argument("--scale", type=int, default=4)
    a = ap.parse_args(argv)
    content = it.Content(paths.game_content(a.content))
    if a.phase == "E":
        rep = write_phase_e(content, a.images, a.out, a.scale)
        print(f"{a.out / 'E' / 'index.html'}: {rep['counts']}")
        return
    rep = write_page(a.phase, content, a.images, a.out, a.scale)
    print(f"{a.out / a.phase / 'index.html'}: {len(rep['shipped'])} shipped, {len(rep['candidates'])} undecided")
    for label, texts in rep["candidates"]:
        print(f"  {label}: " + " | ".join(texts))


if __name__ == "__main__":
    main()
