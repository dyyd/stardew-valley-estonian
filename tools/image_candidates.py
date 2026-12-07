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
from pathlib import Path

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
                if lang == "en":
                    return []
                continue
        for i, (band, word) in enumerate(zip(bs, words)):
            chars = [c for c in word if not c.isspace()]
            gs = match(band, chars)
            if gs is None:
                if lang == "en":
                    lines.append(_line_from(_strip_tail(columns(band)) or columns(band), None, band))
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
        base = max(y for _, y in band)
    word_px = {p: c for g in gs for p, c in g.items()}
    rest = {p: c for p, c in band.items() if p not in word_px}
    x1 = max(x for x, _ in word_px) + 1 if rest else max(xs) + 1
    return Line(base, min(xs), x1, max(0, spacing), space, it.palette(band), word_px=word_px, rest_px=rest)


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


def letter(line: Line, ch: str) -> tuple[Glyph, list] | None:
    """The glyph for ``ch`` (rows relative to the baseline) and the palette it comes in, or None."""
    if ch in line.glyphs:
        return line.glyphs[ch]
    for other in line.pool:
        if ch in other.glyphs:
            return other.glyphs[ch]
    base = BASE_OF.get(ch)
    if base is None or letter(line, base) is None:
        return None
    g, pal = letter(line, base)
    if ch in "ÄÖÜäöü":
        acc = accent_of(line, DIAERESIS)
    elif ch in "Õõ":
        acc = accent_of(line, TILDE)
    else:
        acc = accent_of(line, CARON) or accent_of(line, CIRCUMFLEX, flip=True)
    if acc is None:
        return None
    return g.with_accent(*acc), pal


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


def render_text(content: it.Content, asset: str, box: Rect, lines: list[Line], text: str) -> Candidate:
    out = content.image(asset, "en").copy()
    en_text = text_pixels(content, asset, box, "en")
    kept = {p for ln in lines for p in ln.rest_px}
    row_bg = rows_bg(content.image(asset, "en"), box, en_text)
    fill_text(out, {p: c for p, c in en_text.items() if p not in kept}, row_bg)
    words = split_lines(text)
    if len(words) > len(lines):
        pitch = (lines[1].base - lines[0].base) if len(lines) > 1 else 0
        if not pitch:
            pitch = max(4, -min((g.top for g, _ in lines[0].glyphs.values()), default=-6) + 3)
        extra = [replace(lines[-1], base=lines[-1].base + pitch * (k + 1), rest_px={})
                 for k in range(len(words) - len(lines))]
        if len(lines) == 1:  # one English line: centre the block on it
            shift = -(pitch * len(extra)) // 2
            lines = [replace(ln, base=ln.base + shift) for ln in [lines[0], *extra]]
        else:
            lines = lines + extra
    elif len(words) < len(lines) and len(words) == 1 and len(lines) == 2:
        # one Estonian line for two English ones: the bigger English line (more glyphs) sets the font
        lines = [max(lines, key=lambda ln: len(ln.glyphs))]
    pix = out.load()
    x0, y0, x1, y1 = box
    fits, missing = True, []
    for line, word in zip(lines, words):
        placed, x = [], 0
        for i, ch in enumerate(word):
            if ch == " ":
                x += line.space
                continue
            got = letter(line, ch)
            if got is None:
                missing.append(ch)
                got = (placeholder(line, ch), None)
            if placed and word[i - 1] != " ":
                x += line.spacing
            placed.append((x, *got))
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
    total = sum(1 for w in words for ch in w if not ch.isspace())
    if total and len(missing) > total * 0.4:
        return Candidate(text, content.image(asset, "en"), False, "", "no automatic render: the letters of this "
                         "area could not be cut from the variants")
    return Candidate(text, out, fits, "".join(sorted(set(missing))))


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
    return out[:3]


def asset_lines(content: it.Content, asset: str, regions: list[tuple[Rect, dict]]) -> list[Line]:
    """Every English line of every text region of the asset, with its glyphs (the pool other lines in the same
    font borrow letters from)."""
    out = []
    for rect, entry in regions:
        box = (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])
        out += harvest(content, asset, box, entry)
    return out


def candidates(content: it.Content, asset: str, rect: Rect, entry: dict, pool: list[Line] = ()) -> list[Candidate]:
    """Renders of the area's candidate texts; ``rect`` is (x, y, w, h) as in the inventory; ``pool`` the
    asset's other lines (see asset_lines)."""
    box = (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])
    lines = None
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
        if lines is None:
            lines = harvest(content, asset, box, entry)
            for line in lines:
                line.pool = [o for o in pool if o.glyphs is not line.glyphs and line.same_font(o)]
        if not lines:
            out.append(Candidate(text, content.image(asset, "en"), False, "",
                                 "no automatic render: the English lines could not be matched to the text"))
            continue
        out.append(render_text(content, asset, box, lines, text))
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


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=list("BCD"))
    ap.add_argument("--content", type=Path)
    ap.add_argument("--images", type=Path, default=Path("~/sdvet/images").expanduser())
    ap.add_argument("--out", type=Path, default=Path("~/sdvet/images/previews").expanduser())
    ap.add_argument("--scale", type=int, default=4)
    a = ap.parse_args(argv)
    content = it.Content(paths.game_content(a.content))
    rep = write_page(a.phase, content, a.images, a.out, a.scale)
    print(f"{a.out / a.phase / 'index.html'}: {len(rep['shipped'])} shipped, {len(rep['candidates'])} undecided")
    for label, texts in rep["candidates"]:
        print(f"  {label}: " + " | ".join(texts))


if __name__ == "__main__":
    main()
