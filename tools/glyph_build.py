"""Missing letters for image text, built in the lettering style of the area they go into.

Used by ``tools/image_candidates.py`` (phase E previews) and the hand recipes of ``tools/image_areas_e.py``. A glyph
here is a dict ``(x, y) -> RGBA`` with rows relative to the baseline (0 = bottom row of a capital), as elsewhere.

Order of preference when a letter is missing (see ``image_candidates.letter``):

1. a letter cut from the area or another official variant of it (``image_text`` / the harvest),
2. a game font that the area is lettered in (``tools/game_fonts.py``),
3. a derivation from the area's own letters (``derive``): an accented letter from its base plus the accent of
   another letter, or drawn dots / tilde / caron in the letters' own stroke; F and L from E, P from R or B, a
   hyphen from E's middle bar, I from the stem of T or L, V from U,
4. a letter drawn new (``synth``): a 5x7 pixel skeleton scaled to the line's capital height, x-height and letter
   width, stroked as thick as the line's stems, given the line's outline and coloured by ``StyleModel``, which
   learns from the line's letters which colour sits where in a stroke (outline, shade, highlight, fill).

Every derived or drawn letter is reported, so the owner can see which letters were not cut from game art.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

Px = dict[tuple[int, int], tuple]

# --- skeleton font -------------------------------------------------------------------------------------------
# 5 columns (fewer for narrow letters); capitals rows -6..0, lowercase x-height rows -4..0, ascenders from -6,
# descenders to 2. Only used to draw letters no variant or game font has; "#" is the centre line of a stroke.

CAPS = {
    "A": ".###.|#...#|#...#|#####|#...#|#...#|#...#", "B": "####.|#...#|#...#|####.|#...#|#...#|####.",
    "C": ".###.|#...#|#....|#....|#....|#...#|.###.", "D": "####.|#...#|#...#|#...#|#...#|#...#|####.",
    "E": "#####|#....|#....|####.|#....|#....|#####", "F": "#####|#....|#....|####.|#....|#....|#....",
    "G": ".###.|#...#|#....|#.###|#...#|#...#|.###.", "H": "#...#|#...#|#...#|#####|#...#|#...#|#...#",
    "I": "###|.#.|.#.|.#.|.#.|.#.|###", "J": "..###|...#.|...#.|...#.|#..#.|#..#.|.##..",
    "K": "#...#|#..#.|#.#..|##...|#.#..|#..#.|#...#", "L": "#....|#....|#....|#....|#....|#....|#####",
    "M": "#...#|##.##|#.#.#|#.#.#|#...#|#...#|#...#", "N": "#...#|##..#|#.#.#|#..##|#...#|#...#|#...#",
    "O": ".###.|#...#|#...#|#...#|#...#|#...#|.###.", "P": "####.|#...#|#...#|####.|#....|#....|#....",
    "Q": ".###.|#...#|#...#|#...#|#.#.#|#..#.|.##.#", "R": "####.|#...#|#...#|####.|#.#..|#..#.|#...#",
    "S": ".####|#....|#....|.###.|....#|....#|####.", "T": "#####|..#..|..#..|..#..|..#..|..#..|..#..",
    "U": "#...#|#...#|#...#|#...#|#...#|#...#|.###.", "V": "#...#|#...#|#...#|#...#|#...#|.#.#.|..#..",
    "W": "#...#|#...#|#...#|#.#.#|#.#.#|##.##|#...#", "X": "#...#|#...#|.#.#.|..#..|.#.#.|#...#|#...#",
    "Y": "#...#|#...#|.#.#.|..#..|..#..|..#..|..#..", "Z": "#####|....#|...#.|..#..|.#...|#....|#####",
    "0": ".###.|#...#|#..##|#.#.#|##..#|#...#|.###.", "1": ".#.|##.|.#.|.#.|.#.|.#.|###",
    "2": ".###.|#...#|....#|...#.|..#..|.#...|#####", "3": "####.|....#|....#|.###.|....#|....#|####.",
    "4": "...#.|..##.|.#.#.|#..#.|#####|...#.|...#.", "5": "#####|#....|####.|....#|....#|#...#|.###.",
    "6": ".###.|#....|#....|####.|#...#|#...#|.###.", "7": "#####|....#|...#.|..#..|..#..|..#..|..#..",
    "8": ".###.|#...#|#...#|.###.|#...#|#...#|.###.", "9": ".###.|#...#|#...#|.####|....#|....#|.###.",
    "!": "#|#|#|#|#|.|#", "?": ".###.|#...#|....#|...#.|..#..|.....|..#..", "-": "...|...|...|###|...|...|...",
    ".": ".|.|.|.|.|.|#", ",": ".|.|.|.|.|#|#", "'": "#|#|.|.|.|.|.", ":": ".|.|#|.|.|.|#", "&": ".#..|#.#.|.#..|#.#.|#..#|#.#.|.#.#",
}
# lowercase: 9 rows, -6..2
LOWER = {
    "a": ".....|.....|.###.|....#|.####|#...#|.####|.....|.....",
    "b": "#....|#....|####.|#...#|#...#|#...#|####.|.....|.....",
    "c": ".....|.....|.###.|#....|#....|#....|.###.|.....|.....",
    "d": "....#|....#|.####|#...#|#...#|#...#|.####|.....|.....",
    "e": ".....|.....|.###.|#...#|#####|#....|.###.|.....|.....",
    "f": "..##|.#..|###.|.#..|.#..|.#..|.#..|....|....",
    "g": ".....|.....|.####|#...#|#...#|.####|....#|....#|.###.",
    "h": "#....|#....|####.|#...#|#...#|#...#|#...#|.....|.....",
    "i": "#|.|#|#|#|#|#|.|.", "j": "..#|...|..#|..#|..#|..#|..#|#.#|.#.",
    "k": "#...|#...|#..#|#.#.|##..|#.#.|#..#|....|....", "l": "#|#|#|#|#|#|#|.|.",
    "m": ".....|.....|####.|#.#.#|#.#.#|#.#.#|#.#.#|.....|.....",
    "n": ".....|.....|####.|#...#|#...#|#...#|#...#|.....|.....",
    "o": ".....|.....|.###.|#...#|#...#|#...#|.###.|.....|.....",
    "p": ".....|.....|####.|#...#|#...#|#...#|####.|#....|#....",
    "q": ".....|.....|.####|#...#|#...#|#...#|.####|....#|....#",
    "r": "....|....|#.##|##..|#...|#...|#...|....|....",
    "s": ".....|.....|.####|#....|.###.|....#|####.|.....|.....",
    "t": "....|.#..|###.|.#..|.#..|.#..|..##|....|....",
    "u": ".....|.....|#...#|#...#|#...#|#...#|.####|.....|.....",
    "v": ".....|.....|#...#|#...#|#...#|.#.#.|..#..|.....|.....",
    "w": ".....|.....|#...#|#...#|#.#.#|#.#.#|.#.#.|.....|.....",
    "x": ".....|.....|#...#|.#.#.|..#..|.#.#.|#...#|.....|.....",
    "y": ".....|.....|#...#|#...#|#...#|.####|....#|....#|.###.",
    "z": ".....|.....|#####|...#.|..#..|.#...|#####|.....|.....",
}
ACCENT_BASE = {"Ä": "A", "Ö": "O", "Ü": "U", "Õ": "O", "Š": "S", "Ž": "Z", "ä": "a", "ö": "o", "ü": "u",
               "õ": "o", "š": "s", "ž": "z"}
ACCENT_KIND = {**{c: "dots" for c in "ÄÖÜäöü"}, "Õ": "tilde", "õ": "tilde", **{c: "caron" for c in "ŠŽšž"}}


def skeleton(ch: str) -> tuple[list[str], int] | None:
    """(rows, row of the first row relative to the baseline) of the skeleton of ``ch``, or None."""
    if ch in CAPS:
        return CAPS[ch].split("|"), -6
    if ch in LOWER:
        return LOWER[ch].split("|"), -6
    return None


# --- measuring a line's letters ------------------------------------------------------------------------------


def runs(px: Px) -> dict[tuple[int, int], tuple[int, int, int, int]]:
    """(up, down, left, right): how many letter pixels follow each pixel in each direction before the edge."""
    out = {}
    for (x, y) in px:
        d = []
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            n, cx, cy = 0, x + dx, y + dy
            while (cx, cy) in px:
                n += 1
                cx, cy = cx + dx, cy + dy
            d.append(n)
        out[(x, y)] = tuple(d)
    return out


def stroke_width(glyphs: list[Px]) -> int:
    """The commonest stem thickness: per pixel the shorter of its horizontal and vertical run, the mode."""
    cnt: Counter = Counter()
    for g in glyphs:
        for (u, d, lf, r) in runs(g).values():
            cnt[min(u + d + 1, lf + r + 1)] += 1
    return cnt.most_common(1)[0][0] if cnt else 1


def stems(glyphs: list[Px]) -> tuple[int, int]:
    """(thickness of vertical strokes, thickness of horizontal strokes): a pixel whose vertical run is the longer
    one sits in a vertical stroke, whose width is its horizontal run; and the other way round."""
    v: Counter = Counter()
    h: Counter = Counter()
    for g in glyphs:
        for (u, d, lf, r) in runs(g).values():
            vr, hr = u + d + 1, lf + r + 1
            if vr > hr:
                v[hr] += 1
            elif hr > vr:
                h[vr] += 1
    sv = v.most_common(1)[0][0] if v else stroke_width(glyphs)
    sh = h.most_common(1)[0][0] if h else sv
    return sv, min(sh, sv)


def outline_depth(glyphs: list[Px]) -> int:
    """1 when the letters have an outline (their edge pixels are drawn in colours the inside never uses), else 0."""
    edge, inner = Counter(), Counter()
    for g in glyphs:
        for p, (u, d, lf, r) in runs(g).items():
            (edge if min(u, d, lf, r) == 0 else inner)[g[p]] += 1
    if not inner:
        return 0
    only_edge = sum(n for c, n in edge.items() if c not in inner)
    return 1 if only_edge >= 0.7 * sum(edge.values()) else 0


def _key(r: tuple[int, int, int, int], cap: int = 3) -> tuple[int, ...]:
    return tuple(min(v, cap) for v in r)


@dataclass
class StyleModel:
    """Which colour a letter pixel gets, from how far it is from the letter's edge upwards, downwards, left and
    right (capped at 3): an outline sits at distance 0, a shade on the lower or right side, a highlight on the
    upper left, the fill inside. Learnt by majority from the line's letters."""
    table: dict
    default: tuple

    @classmethod
    def learn(cls, glyphs: list[Px]) -> "StyleModel":
        votes: dict = {}
        allc: Counter = Counter()
        for g in glyphs:
            for p, r in runs(g).items():
                votes.setdefault(_key(r), Counter())[g[p]] += 1
                allc[g[p]] += 1
        if not allc:
            raise ValueError("no letters to learn a style from")
        return cls({k: v.most_common(1)[0][0] for k, v in votes.items()}, allc.most_common(1)[0][0])

    def colour(self, r: tuple[int, int, int, int]) -> tuple:
        k = _key(r)
        if k in self.table:
            return self.table[k]
        best = min(self.table, key=lambda t: (sum(abs(a - b) for a, b in zip(t, k)), t))
        return self.table[best]

    def paint(self, mask: set[tuple[int, int]]) -> Px:
        px = {p: 1 for p in mask}
        return {p: self.colour(r) for p, r in runs(px).items()}


@dataclass
class Metrics:
    """How a line's letters are built: capital height and x-height (rows above the baseline, inclusive of row 0),
    descender depth, the width of an M-wide letter, stem thickness without the outline, outline depth."""
    cap: int
    xh: int
    desc: int
    width: int
    stem: int
    outline: int
    hstem: int = 0      # thickness of horizontal strokes (default: as ``stem``)
    lwidth: int = 0     # width of a lowercase n (default: from ``width``)

    @classmethod
    def measure(cls, glyphs: dict[str, Px]) -> "Metrics":
        gs = list(glyphs.values())
        if not gs:
            raise ValueError("no letters to measure")
        o = outline_depth(gs)
        sv, sh = stems(gs)
        s, hs = max(1, sv - 2 * o), max(1, sh - 2 * o)

        def height(chars):
            hs = [-min(y for _, y in g) + 1 for c, g in glyphs.items() if c in chars]
            return Counter(hs).most_common(1)[0][0] if hs else None
        cap = height("ABDEFHIKLMNPRTUVWXYZ0123456789") or height("bdfhklt") or max(-min(y for _, y in g) + 1 for g in gs)
        xh = height("acemnorsuvwxz") or round(cap * 0.7)
        ws = [max(x for x, _ in g) + 1 for c, g in glyphs.items() if c.isalpha() and c not in "IJLilfjtr1"]
        caps_w = [w for c, w in zip([c for c, g in glyphs.items() if c.isalpha() and c not in "IJLilfjtr1"], ws)
                  if c.isupper()]
        low_w = [max(x for x, _ in g) + 1 for c, g in glyphs.items() if c in "acenosuvxz"]
        width = Counter(caps_w or ws).most_common(1)[0][0] if (caps_w or ws) else max(3, round(cap * 0.7))
        lwidth = Counter(low_w).most_common(1)[0][0] if low_w else max(3, round(width * 0.85))
        desc = max([max(y for _, y in g) for c, g in glyphs.items() if c in "gjpqy"] or [max(1, round(cap / 4))])
        return cls(cap - 2 * o if o else cap, xh - 2 * o if o else xh, max(1, desc - o), width - 2 * o, s, o,
                   hs, lwidth - 2 * o)


def _interp(points: list[tuple[float, float]], v: float) -> float:
    for (a, fa), (b, fb) in zip(points, points[1:]):
        if v <= b:
            return fa + (fb - fa) * (v - a) / (b - a) if b != a else fa
    return points[-1][1]


def _draw_core(rows: list[str], top: int, m: Metrics, lower: bool = False) -> set[tuple[int, int]]:
    """The skeleton stroked (``m.stem`` wide verticals, ``m.hstem`` thick horizontals) and scaled to the metrics
    (core, without the outline)."""
    t, th = m.stem, m.hstem or m.stem
    ws = len(rows[0])
    full = (m.lwidth or m.width) if lower else m.width
    gw = t if ws == 1 else max(t + 1, round(t + (ws - 1) / 4 * (full - t)))
    ys = [(-6, -(m.cap - 1)), (-4, -(m.xh - 1)), (0, -(th - 1)), (2, m.desc - (th - 1))]

    def pos(sx, sy):
        x = 0 if ws == 1 else sx * (gw - t) / (ws - 1)
        return x, _interp(ys, sy)
    pts = [(sx, top + sy) for sy, row in enumerate(rows) for sx, c in enumerate(row) if c == "#"]
    core: set[tuple[int, int]] = set()

    def stamp(x, y):
        for i in range(t):
            for j in range(th):
                core.add((round(x) + i, round(y) + j))
    have = set(pts)
    for sx, sy in pts:
        stamp(*pos(sx, sy))
        for dx, dy in ((1, 0), (0, 1), (1, 1), (-1, 1)):
            if (sx + dx, sy + dy) in have:
                (x0, y0), (x1, y1) = pos(sx, sy), pos(sx + dx, sy + dy)
                n = max(1, math.ceil(max(abs(x1 - x0), abs(y1 - y0))))
                for k in range(1, n):
                    stamp(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n)
    return core


def dilate(mask: set[tuple[int, int]], depth: int) -> set[tuple[int, int]]:
    out = set(mask)
    for _ in range(depth):
        out |= {(x + dx, y + dy) for x, y in out for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    return out


def synth(ch: str, m: Metrics, style: StyleModel) -> Px | None:
    """``ch`` drawn new in the line's style, or None when the skeleton font has no such letter."""
    sk = skeleton(ch)
    if sk is None:
        return None
    rows, top = sk
    mask = dilate(_draw_core(rows, top, m, lower=ch in LOWER), m.outline)
    x0 = min(x for x, _ in mask)
    return style.paint({(x - x0, y) for x, y in mask})


# --- accents and derivations ---------------------------------------------------------------------------------


def _shift(g: Px, dx: int = 0, dy: int = 0) -> Px:
    return {(x + dx, y + dy): c for (x, y), c in g.items()}


def _norm(g: Px) -> Px:
    x0 = min(x for x, _ in g)
    return _shift(g, -x0)


def width(g: Px) -> int:
    return max(x for x, _ in g) - min(x for x, _ in g) + 1


def drawn_accent(kind: str, base: Px, m: Metrics, style: StyleModel) -> Px:
    """Dots, tilde or caron in the letters' own stroke thickness and style, one stroke apart, above ``base``."""
    t, o = m.stem, m.outline
    w = width(base) - 2 * o
    if kind == "dots":
        gap = max(1, w - 2 * t - 2 * max(1, w // 5))
        left = (w - (2 * t + gap)) // 2
        core = {(left + i, j) for i in range(t) for j in range(t)} | {(left + t + gap + i, j) for i in range(t)
                                                                      for j in range(t)}
    elif kind == "tilde":
        n = max(4, w)
        core = set()
        for i in range(n):
            phase = (i * 4) // n  # up, up, down, down: a wave over the letter's width
            y = 0 if phase in (1, 2) and i not in (0, n - 1) else 1
            y = 1 - y if phase >= 2 else y
            for j in range(t):
                core.add((i, y + j))
        core = {(x + (w - n) // 2, y) for x, y in core}
    else:  # caron: a small v
        half = max(1, w // 2)
        core = set()
        for i in range(half + 1):
            for j in range(t):
                core.add((i, i * 2 // max(1, half) + j))
                core.add((w - 1 - i, i * 2 // max(1, half) + j))
    acc = style.paint(dilate(core, o))
    top = min(y for _, y in base)
    gap = max(1, t)
    bottom = max(y for _, y in acc)
    return _shift(acc, o, top - gap - 1 - bottom)


def with_accent(base: Px, acc: Px, gap: int | None = None) -> Px:
    """``base`` with the accent glyph ``acc`` centred over it, ``gap`` empty rows between (default: as given)."""
    out = dict(base)
    bw, aw = width(base), width(acc)
    acc = _norm(acc)
    dx = (bw - aw + 1) // 2
    dy = 0 if gap is None else (min(y for _, y in base) - gap - 1 - max(y for _, y in acc))
    for (x, y), c in acc.items():
        out[(x + dx, y + dy)] = c
    return out


def _stem_cols(g: Px) -> int:
    """Columns of the left stem: the leftmost columns that run most of the letter's height."""
    h = max(y for _, y in g) - min(y for _, y in g) + 1
    x0 = min(x for x, _ in g)
    n = 0
    while sum(1 for (x, _y) in g if x == x0 + n) >= 0.8 * h:
        n += 1
    return max(1, n)


def _bar_rows(g: Px, which: str) -> tuple[int, int]:
    """(first, last+1) rows of E's top / middle / bottom bar: rows wider than the stem, grouped."""
    s = _stem_cols(g) + min(x for x, _ in g)
    rows = sorted({y for (x, y) in g if x >= s})
    groups: list[list[int]] = []
    for y in rows:
        if groups and y == groups[-1][-1] + 1:
            groups[-1].append(y)
        else:
            groups.append([y])
    if not groups:
        raise ValueError("no bars")
    pick = {"top": groups[0], "bottom": groups[-1], "middle": groups[len(groups) // 2]}[which]
    return pick[0], pick[-1] + 1


def derive(ch: str, have: dict[str, Px]) -> tuple[Px, str] | None:
    """``ch`` cut together from the line's own letters (``have``), with a note of how, or None."""
    try:
        return _derive(ch, have)
    except (ValueError, KeyError):  # the donor is not shaped as expected (no bars, no stem): draw it instead
        return None


def _derive(ch: str, have: dict[str, Px]) -> tuple[Px, str] | None:
    E = have.get("E")
    if ch == "L" and E:
        s = _stem_cols(E) + min(x for x, _ in E)
        b0, _ = _bar_rows(E, "bottom")
        return _norm({p: c for p, c in E.items() if p[0] < s or p[1] >= b0}), "L: E's stem and bottom bar"
    if ch == "F" and E:
        s = _stem_cols(E) + min(x for x, _ in E)
        b0, _ = _bar_rows(E, "bottom")
        return _norm({p: c for p, c in E.items() if p[0] < s or p[1] < b0}), "F: E without its bottom bar"
    if ch == "-" and E:
        s = _stem_cols(E) + min(x for x, _ in E)
        m0, m1 = _bar_rows(E, "middle")
        bar = {p: c for p, c in E.items() if p[0] >= s and m0 <= p[1] < m1}
        return (_norm(bar), "hyphen: E's middle bar") if bar else None
    if ch == "I" and ("T" in have or "L" in have):
        src = have.get("T") or have["L"]
        if "T" in have:  # T's stem: the columns its bottom row covers, over the whole height
            bottom = max(y for _, y in src)
            xs = {x for (x, y) in src if y == bottom}
            col = {p: c for p, c in src.items() if p[0] in xs}
        else:
            s = _stem_cols(src) + min(x for x, _ in src)
            col = {p: c for p, c in src.items() if p[0] < s}
        return _norm(col), "I: the stem of " + ("T" if "T" in have else "L")
    if ch == "P":
        for donor in ("R", "B"):
            g = have.get(donor)
            if not g:
                continue
            ys = sorted({y for _, y in g})
            mid = ys[len(ys) // 2]
            s = _stem_cols(g) + min(x for x, _ in g)
            return _norm({p: c for p, c in g.items() if p[1] <= mid or p[0] < s}), f"P: {donor}'s bowl on its stem"
    if ch == "V" and "U" in have:
        return None  # a V needs a narrowing bottom; drawn new instead
    return None


def accented(ch: str, have: dict[str, Px], donors: dict[str, Px], m: Metrics | None,
             style: StyleModel | None) -> tuple[Px, str] | None:
    """Ä Ö Ü Õ Š Ž (and lowercase) from the base letter: the accent of a donor letter of the same kind (``donors``:
    letters with accents in the area), else drawn in the letters' own stroke."""
    base_ch = ACCENT_BASE.get(ch)
    if base_ch is None or base_ch not in have:
        return None
    base = have[base_ch]
    kind = ACCENT_KIND[ch]
    want = {"dots": "ÄÖÜËÏäöüëïÿ", "tilde": "ÃÕÑãõñ", "caron": "ŠŽČšžčĞğ"}[kind]
    for d in want:
        g = donors.get(d)
        if g is None:
            continue
        rows = sorted({y for _, y in g})
        for a, b in zip(rows, rows[1:]):
            if b - a > 1:
                acc = {p: c for p, c in g.items() if p[1] <= a}
                return with_accent(base, acc, b - a - 1), f"{ch}: {base_ch} + accent of {d}"
    if m is None or style is None:
        return None
    return with_accent(base, drawn_accent(kind, base, m, style)), f"{ch}: {base_ch} + {kind} drawn in its stroke"
