"""Clean bases for the phase E image areas: the English text removed and the art under it rebuilt, no new text.

Usage (from the repo root):
    uv run python tools/image_clean.py [--content ~/sdvet/content-unpacked] [--images ~/sdvet/images]
                                       [--out ~/sdvet/images/previews] [--scale 4] [--only REGION ...]

Writes ``<images>/clean/<area>.png`` (the cleaned area: the region's box, grown to every pixel a recipe changed)
and the review page ``<out>/clean/index.html`` (English | clean | changed pixels, per sheet). Both stay outside
git: they show game art.

Every problem area of phase E (``image_areas_e.UNUSABLE`` and ``image_areas_e.NOTHING_FITS``) has a hand recipe
here or in ``image_clean_<group>.py``: a short list of operations applied in order to the English sheet. The work
image keeps a set of *holes* (pixels whose art is not known yet); an area is finished when no hole is left (any
left are filled by ``Inpaint`` and counted as guessed).

- ``Vote``: the art under the text from the official variants. Every variant draws the same picture and only its
  own words differ, so a pixel's art is the most common value among the variants that have no letter on it (their
  value is not one of the letter colours, ``inks``). Pixels where every variant has a letter become holes.
- ``Fill``, ``Rows``, ``Cols``, ``Copy``, ``Tile``, ``Line``, ``Pixels``: drawn by hand, in colours taken from
  the image itself (a colour is given as a pixel of the English sheet, or as an RGBA tuple already in it).
- ``Hole``: pixels to rebuild (a box, or the pixels of given colours in a box), ``Inpaint``: holes take the most
  common colour of their known neighbours, from the edge inwards (no blending: the palette stays the image's).

``clean_sheet(content, asset)`` gives the English sheet with every recipe of the asset applied: later renders
start from it instead of clearing the English letters themselves (``image_text.TextArea.on_clean``).
Coordinates are absolute pixels of the vanilla asset; boxes are (x0, y0, x1, y1) with exclusive ends.
"""

from __future__ import annotations

import argparse
import html
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from image_text import Content
from PIL import Image

Rect = tuple[int, int, int, int]
Colour = tuple[int, int, int, int]
Point = tuple[int, int]
ALL_LANGS = ("en", "de-DE", "fr-FR", "es-ES", "pt-BR", "it-IT", "tr-TR", "hu-HU", "ru-RU", "zh-CN", "ja-JP", "ko-KR")
ColourRef = Colour | Point  # an RGBA tuple, or (x, y) of a pixel of the English sheet


class CleanError(Exception):
    pass


class Work:
    """The sheet being cleaned: the image, the holes, and the variants to read the art from."""

    def __init__(self, content: Content, asset: str, img: Image.Image | None = None):
        self.content = content
        self.asset = asset
        self.en = content.image(asset, "en")
        self.img = (img or self.en).copy()
        self.px = self.img.load()
        self.holes: set[Point] = set()
        self.guessed: set[Point] = set()
        self.changed: set[Point] = set()

    def variants(self, langs: tuple[str, ...]) -> list[tuple[str, object]]:
        out = []
        for lg in self.content.langs(self.asset, langs):
            im = self.content.image(self.asset, lg)
            if im.size == self.en.size:
                out.append((lg, im.load()))
        return out

    def colour(self, ref: ColourRef) -> Colour:
        if len(ref) == 4:
            return tuple(ref)
        return self.en.getpixel(tuple(ref))

    def set(self, p: Point, c: Colour) -> None:
        self.px[p] = c
        self.holes.discard(p)
        self.changed.add(p)


def pixels_of(box: Rect):
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        for x in range(x0, x1):
            yield x, y


def auto_inks(w: Work, box: Rect, langs: tuple[str, ...] = ALL_LANGS, frac: float = 0.6,
              min_count: int = 3) -> set[Colour]:
    """Colours of the English letters in ``box``: colours most of whose English pixels some variant draws
    differently (the letters move between languages, the art under them does not)."""
    vs = [px for lg, px in w.variants(langs) if lg != "en"]
    en = w.en.load()
    total, moved = Counter(), Counter()
    for p in pixels_of(box):
        c = en[p]
        total[c] += 1
        if any(v[p] != c for v in vs):
            moved[c] += 1
    area = sum(total.values())
    common = total.most_common(1)[0][0] if total else None
    # the commonest colour (and any covering a third of the box) is the plate the letters sit on, even when
    # every variant writes over most of it
    return {c for c, n in total.items() if n >= min_count and moved[c] / n >= frac and c != common
            and n < area / 3}


# --- operations -------------------------------------------------------------------------------------------------


@dataclass
class Vote:
    """Every pixel of ``box`` takes the most common value among the variants (and English) whose value there is not
    a letter colour; pixels where every variant has a letter become holes. ``inks``: the letter colours (default:
    ``auto_inks``), plus ``more_inks``, minus ``not_inks``. ``only_ink``: change only pixels that are a letter
    colour in English. ``mask``: change only pixels inside these boxes as well."""
    box: Rect
    inks: tuple = ()
    more_inks: tuple = ()
    not_inks: tuple = ()
    langs: tuple[str, ...] = ALL_LANGS
    only_ink: bool = False
    min_votes: int = 1

    def ink_set(self, w: Work) -> set[Colour]:
        inks = {w.colour(c) for c in self.inks} if self.inks else auto_inks(w, self.box, self.langs)
        inks |= {w.colour(c) for c in self.more_inks}
        inks -= {w.colour(c) for c in self.not_inks}
        return inks

    def apply(self, w: Work) -> None:
        inks = self.ink_set(w)
        vs = [px for _, px in w.variants(self.langs)]
        en = w.en.load()
        for p in pixels_of(self.box):
            if self.only_ink and en[p] not in inks:
                continue
            votes = Counter(v[p] for v in vs if v[p] not in inks)
            if votes and votes.most_common(1)[0][1] >= self.min_votes:
                best = votes.most_common(1)[0][1]
                # a tie goes to English, then to the order of the languages
                c = next(v[p] for v in vs if votes.get(v[p]) == best)
                if c != w.px[p]:
                    w.set(p, c)
                else:
                    w.holes.discard(p)
            else:
                w.holes.add(p)


@dataclass
class Hole:
    """Pixels to rebuild: the whole box, or only its pixels of the given colours (in the work image)."""
    box: Rect
    colours: tuple = ()

    def apply(self, w: Work) -> None:
        cs = {w.colour(c) for c in self.colours}
        for p in pixels_of(self.box):
            if not cs or w.px[p] in cs:
                w.holes.add(p)


@dataclass
class Unshared:
    """Pixels of the colours ``inks`` in ``box`` that some official variant draws differently (letters: every
    variant writes its own words there) take ``colour``; ink pixels every variant draws the same (art in the
    letters' colour, such as a wrench or an underline) stay."""
    box: Rect
    inks: tuple
    colour: ColourRef
    langs: tuple[str, ...] = ALL_LANGS

    def apply(self, w: Work) -> None:
        inks = {w.colour(c) for c in self.inks}
        c = w.colour(self.colour)
        vs = [px for lg, px in w.variants(self.langs) if lg != "en"]
        en = w.en.load()
        for p in pixels_of(self.box):
            if en[p] in inks and any(v[p] != en[p] for v in vs):
                w.set(p, c)


@dataclass
class Keep:
    """Pixels that are art after all: the holes in the box (or of these colours there) keep their value."""
    box: Rect
    colours: tuple = ()

    def apply(self, w: Work) -> None:
        cs = {w.colour(c) for c in self.colours}
        for p in list(w.holes):
            x, y = p
            if self.box[0] <= x < self.box[2] and self.box[1] <= y < self.box[3] and (not cs or w.px[p] in cs):
                w.holes.discard(p)


@dataclass
class Fill:
    """The box in one colour (``holes_only``: only its holes)."""
    box: Rect
    colour: ColourRef
    holes_only: bool = False

    def apply(self, w: Work) -> None:
        c = w.colour(self.colour)
        for p in pixels_of(self.box):
            if not self.holes_only or p in w.holes:
                w.set(p, c)


@dataclass
class Pixels:
    """Single pixels: (x, y) -> colour."""
    points: dict

    def apply(self, w: Work) -> None:
        for p, c in self.points.items():
            w.set(tuple(p), w.colour(c))


@dataclass
class Line:
    """A straight horizontal or vertical run of one colour from ``a`` to ``b`` (inclusive)."""
    a: Point
    b: Point
    colour: ColourRef

    def apply(self, w: Work) -> None:
        (x0, y0), (x1, y1) = self.a, self.b
        if x0 != x1 and y0 != y1:
            raise CleanError(f"Line {self.a}-{self.b} is not straight")
        c = w.colour(self.colour)
        for y in range(min(y0, y1), max(y0, y1) + 1):
            for x in range(min(x0, x1), max(x0, x1) + 1):
                w.set((x, y), c)


@dataclass
class Rows:
    """Every hole (``all``: every pixel) of the box takes the most common non-hole colour of its row in
    ``sample`` (default: the box): a horizontal band or gradient."""
    box: Rect
    sample: Rect | None = None
    all: bool = False

    def apply(self, w: Work) -> None:
        sx0, _, sx1, _ = self.sample or self.box
        for y in range(self.box[1], self.box[3]):
            cnt = Counter(w.px[x, y] for x in range(sx0, sx1) if (x, y) not in w.holes)
            if not cnt:
                continue
            c = cnt.most_common(1)[0][0]
            for x in range(self.box[0], self.box[2]):
                if self.all or (x, y) in w.holes:
                    w.set((x, y), c)


@dataclass
class Cols:
    """As ``Rows``, per column: a vertical band or gradient."""
    box: Rect
    sample: Rect | None = None
    all: bool = False

    def apply(self, w: Work) -> None:
        _, sy0, _, sy1 = self.sample or self.box
        for x in range(self.box[0], self.box[2]):
            cnt = Counter(w.px[x, y] for y in range(sy0, sy1) if (x, y) not in w.holes)
            if not cnt:
                continue
            c = cnt.most_common(1)[0][0]
            for y in range(self.box[1], self.box[3]):
                if self.all or (x, y) in w.holes:
                    w.set((x, y), c)


@dataclass
class Copy:
    """The pixels of ``src`` (of the work image, or of variant ``lang``) put at ``to`` (its top left)
    (``holes_only``: only onto holes). ``flip``: mirrored left to right."""
    src: Rect
    to: Point
    lang: str | None = None
    holes_only: bool = False
    flip: bool = False

    def apply(self, w: Work) -> None:
        sx0, sy0, sx1, sy1 = self.src
        if self.lang:
            src = w.content.image(w.asset, self.lang).crop(self.src)
        else:
            src = w.img.crop(self.src)
        spx = src.load()
        for y in range(sy1 - sy0):
            for x in range(sx1 - sx0):
                p = (self.to[0] + x, self.to[1] + y)
                if self.holes_only and p not in w.holes:
                    continue
                sx = (sx1 - sx0 - 1 - x) if self.flip else x
                w.set(p, spx[sx, y])


@dataclass
class Tile:
    """A repeating pattern: every hole of the box (``all``: every pixel) takes the pixel ``(dx, dy)`` away (one
    period of the pattern), repeated until no hole that has a known source is left."""
    box: Rect
    dx: int
    dy: int
    all: bool = False

    def apply(self, w: Work) -> None:
        todo = [p for p in pixels_of(self.box) if self.all or p in w.holes]
        if self.all:
            for p in todo:
                w.holes.add(p)
        for _ in range(64):
            left = []
            for p in todo:
                q = (p[0] + self.dx, p[1] + self.dy)
                if not (0 <= q[0] < w.img.width and 0 <= q[1] < w.img.height):
                    left.append(p)
                    continue
                if q in w.holes:
                    left.append(p)
                    continue
                w.set(p, w.px[q])
            if len(left) == len(todo):
                break
            todo = left


@dataclass
class Inpaint:
    """Holes in the box (default: all) take the most common colour among their known neighbours within
    ``radius`` (nearer ones count more), from the edge inwards. ``axis``: "x" looks only along the row, "y" only
    along the column."""
    box: Rect | None = None
    radius: int = 1
    axis: str = ""

    def apply(self, w: Work) -> None:
        inpaint(w, self.box, self.radius, self.axis)


def inpaint(w: Work, box: Rect | None = None, radius: int = 1, axis: str = "", guessed: bool = False) -> None:
    def inside(p):
        return box is None or (box[0] <= p[0] < box[2] and box[1] <= p[1] < box[3])
    r = radius
    offs = [(dx, dy) for dy in range(-r, r + 1) for dx in range(-r, r + 1) if (dx or dy)
            and (axis != "x" or dy == 0) and (axis != "y" or dx == 0)]
    for _ in range(4096):
        todo = [p for p in w.holes if inside(p)]
        if not todo:
            return
        fills = {}
        for (x, y) in todo:
            score: Counter = Counter()
            for dx, dy in offs:
                q = (x + dx, y + dy)
                if q in w.holes or not (0 <= q[0] < w.img.width and 0 <= q[1] < w.img.height):
                    continue
                score[w.px[q]] += 1.0 / (abs(dx) + abs(dy))
            if score:
                fills[(x, y)] = max(score.items(), key=lambda kv: (kv[1], kv[0]))[0]
        if not fills:
            if radius >= 8:
                return
            inpaint(w, box, radius + 1, axis, guessed)
            return
        for p, c in fills.items():
            w.set(p, c)
            if guessed:
                w.guessed.add(p)


# --- recipes ----------------------------------------------------------------------------------------------------


@dataclass
class Clean:
    """The recipe of one area (``region``: the inventory id ``asset@x,y,w,h``): operations applied in order.
    ``uncertain``: what had to be guessed (the review page flags it); ``impossible``: the art can't be rebuilt
    (the clean base is a best effort). ``variant``: an alternative base of the same region (e.g. a wider plate
    from an official variant) for the text step to choose from; the base without a variant is the one
    ``clean_sheet`` uses. ``revised``: what changed after an owner review (highlighted on the page)."""
    region: str
    ops: list
    note: str = ""
    uncertain: str = ""
    impossible: str = ""
    variant: str = ""
    revised: str = ""

    @property
    def asset(self) -> str:
        return self.region.split("@")[0]

    @property
    def rect(self) -> Rect:
        """The region's text box (image_areas_e.RECT_FIXES when the inventory rect misses part of the text)."""
        import image_areas_e
        x, y, w, h = (int(v) for v in self.region.split("@")[1].split(","))
        x, y, w, h = image_areas_e.rect_of(self.region, (x, y, w, h))
        return (x, y, x + w, y + h)

    @property
    def name(self) -> str:
        stem = self.region.replace("/", "_")
        if not self.variant:
            return stem
        return stem + "~" + "".join(c if c.isalnum() else "-" for c in self.variant.lower()).strip("-")


def seasonal(regions: list[str], ops, **kw) -> list[Clean]:
    """The same recipe for each region (the four seasons of a map sheet); ``ops`` is a list, or a function of the
    asset returning one."""
    return [Clean(r, ops(r.split("@")[0]) if callable(ops) else list(ops), **kw) for r in regions]


def apply(w: Work, recipe: Clean) -> None:
    for op in recipe.ops:
        op.apply(w)
    inpaint(w, guessed=True)


def clean(content: Content, recipe: Clean) -> Work:
    w = Work(content, recipe.asset)
    apply(w, recipe)
    return w


def out_box(recipe: Clean, w: Work) -> Rect:
    """The region's box grown to every pixel the recipe changed."""
    x0, y0, x1, y1 = recipe.rect
    for x, y in w.changed:
        x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x + 1), max(y1, y + 1)
    return (x0, y0, x1, y1)


GROUPS = ("cursors", "movies", "minigames", "interior", "town", "townjoja", "festivals", "inpack")


def recipes() -> list[Clean]:
    import importlib
    out: list[Clean] = []
    for group in GROUPS:
        out += importlib.import_module(f"image_clean_{group}").RECIPES
    return out


def by_region() -> dict[str, Clean]:
    """The main base of every region (alternatives left out)."""
    return {r.region: r for r in recipes() if not r.variant}


_SHEETS: dict = {}


def clean_sheet(content: Content, asset: str) -> Image.Image:
    """The English sheet of ``asset`` with every clean recipe of it applied (cached per content root)."""
    key = (str(content.root), asset)
    if key not in _SHEETS:
        w = Work(content, asset)
        for r in recipes():
            if r.asset == asset and not r.variant:
                apply(w, r)
        _SHEETS[key] = w.img
    return _SHEETS[key].copy()


def has_clean(region_or_asset: str) -> bool:
    return any(r.region == region_or_asset or r.asset == region_or_asset for r in recipes() if not r.variant)


# --- review page ------------------------------------------------------------------------------------------------


def magnify(img: Image.Image, box: Rect, scale: int) -> Image.Image:
    crop = img.crop(box)
    bg = Image.new("RGBA", crop.size, (255, 0, 255, 255))
    bg.alpha_composite(crop)
    return bg.resize((crop.width * scale, crop.height * scale), Image.NEAREST)


def diff_mask(w: Work, box: Rect, scale: int) -> Image.Image:
    """Unchanged pixels as dim grey English, changed ones white, guessed ones (inpainted) orange."""
    en = w.en.load()
    m = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]))
    mp = m.load()
    for x, y in pixels_of(box):
        p = (x, y)
        if p in w.guessed:
            c = (255, 140, 0, 255)
        elif w.px[p] != en[p]:
            c = (255, 255, 255, 255)
        else:
            r, g, b, a = en[p]
            v = (r + g + b) // 3 * a // 255 // 4 + 16
            c = (v, v, v, 255)
        mp[x - box[0], y - box[1]] = c
    return m.resize((m.width * scale, m.height * scale), Image.NEAREST)


CSS = """
:root{--bg:#faf7f0;--fg:#222;--muted:#666;--line:#ddd;--card:#fff;--warn:#b03000;--ok:#2a7a2a}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#1c1c1c;--fg:#eee;--muted:#aaa;
 --line:#444;--card:#262626;--warn:#ff8a60;--ok:#7c7}}
:root[data-theme="dark"]{--bg:#1c1c1c;--fg:#eee;--muted:#aaa;--line:#444;--card:#262626;--warn:#ff8a60;--ok:#7c7}
body{font:14px/1.4 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 16px 40px}
h1{font-size:22px} h2{margin:28px 0 8px;font-size:17px;border-bottom:2px solid var(--line)}
.area{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:10px;margin:10px 0}
.row{display:flex;flex-wrap:wrap;gap:14px;align-items:flex-start}
figure{margin:0;max-width:100%} figcaption{font-size:12px;color:var(--muted)}
img{image-rendering:pixelated;display:block;max-width:100%;height:auto}
.warn{color:var(--warn)} .ok{color:var(--ok)} .muted{color:var(--muted);font-size:12px}
nav{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:13px} nav a{color:inherit}
.badge{font-size:12px;padding:1px 6px;border-radius:8px;border:1px solid var(--line)}
.revised{border:3px solid #e0a000;box-shadow:0 0 0 3px rgba(224,160,0,.25)} .rev{background:#e0a000;color:#000}
.alt{margin-left:28px;border-style:dashed}
"""


def write_all(content: Content, images: Path, out: Path, scale: int = 4, only: list[str] | None = None) -> dict:
    """Clean every recipe's area into ``images/clean`` and write ``out/clean/index.html``."""
    import image_areas_e as ae

    cdir = images / "clean"
    cdir.mkdir(parents=True, exist_ok=True)
    d = out / "clean"
    d.mkdir(parents=True, exist_ok=True)
    rs = [r for r in recipes() if not only or r.region in only]
    groups: dict[str, list[Clean]] = {}
    for r in rs:
        groups.setdefault(r.asset, []).append(r)
    counts = {"areas": 0, "clean": 0, "uncertain": 0, "impossible": 0, "guessed_px": 0, "alternatives": 0,
              "revised": 0}
    report = []
    body, nav, revised, needs = [], [], [], []
    # Areas where something was guessed or can't be rebuilt (with their alternative bases) are shown together
    # in one section at the top; their sheet keeps a link to them.
    flagged = {r.region for r in rs if r.uncertain or r.impossible}
    problem = {**{k: "unusable" for k in ae.UNUSABLE}, **{k: "nothing fits" for k in ae.NOTHING_FITS}}
    for gi, (asset, grs) in enumerate(sorted(groups.items())):
        nav.append(f'<a href="#g{gi}">{html.escape(asset)} ({len(grs)})</a>')
        body.append(f"<h2 id=g{gi}>{html.escape(asset)}</h2>")
        for r in grs:
            w = clean(content, r)
            box = out_box(r, w)
            w.img.crop(box).save(cdir / f"{r.name}.png")
            pad = 6
            vb = (max(0, box[0] - pad), max(0, box[1] - pad), min(w.img.width, box[2] + pad),
                  min(w.img.height, box[3] + pad))
            magnify(w.en, vb, scale).save(d / f"{r.name}.en.png")
            magnify(w.img, vb, scale).save(d / f"{r.name}.clean.png")
            diff_mask(w, vb, scale).save(d / f"{r.name}.diff.png")
            status = "impossible" if r.impossible else ("uncertain" if r.uncertain else "clean")
            if r.variant:
                counts["alternatives"] += 1
            else:
                counts["areas"] += 1
                counts[status] += 1
            counts["guessed_px"] += len(w.guessed)
            flag = {"clean": "<span class=ok>clean</span>",
                    "uncertain": f"<span class=warn>uncertain: {html.escape(r.uncertain)}</span>",
                    "impossible": f"<span class=warn>impossible: {html.escape(r.impossible)}</span>"}[status]
            figs = "".join(f'<figure><img src="{html.escape(r.name)}.{k}.png" alt=""><figcaption>{cap}</figcaption>'
                           f"</figure>" for k, cap in (("en", "English"), ("clean", "clean base"),
                                                       ("diff", "changed (white), guessed (orange)")))
            why = problem.get(r.region)
            anchor = f"a-{r.name}".replace("@", "-").replace(",", "-").replace("~", "-")
            rev = ""
            if r.revised:
                counts["revised"] += 1
                revised.append(f'<li><a href="#{anchor}">{html.escape(r.region)}'
                               + (f" ({html.escape(r.variant)})" if r.variant else "")
                               + f"</a>: {html.escape(r.revised)}</li>")
                rev = f"<span class='badge rev'>revised: {html.escape(r.revised)}</span> "
            cls = "area" + (" revised" if r.revised else "") + (" alt" if r.variant else "")
            alt = f"<span class=badge>alternative base: {html.escape(r.variant)}</span> " if r.variant else ""
            card = (f"<div class='{cls}' id='{anchor}'><b>{html.escape(r.region)}</b> " + alt + rev
                        + (f"<span class=badge>{why}</span> " if why and not r.variant else "")
                        + f"{flag}<div class=muted>{len(w.changed)} px changed, {len(w.guessed)} guessed"
                        + (f"; {html.escape(r.note)}" if r.note else "") + f"</div><div class=row>{figs}</div></div>")
            if r.region in flagged:
                needs.append(card)
                body.append(f"<p class=muted><a href='#{anchor}'>{html.escape(r.region)}"
                            + (f" ({html.escape(r.variant)})" if r.variant else "")
                            + "</a>: in “Needs a closer look” at the top</p>")
            else:
                body.append(card)
            report.append({"region": r.region, "variant": r.variant, "revised": r.revised, "status": status, "uncertain": r.uncertain,
                           "impossible": r.impossible, "changed": len(w.changed), "guessed": len(w.guessed),
                           "box": list(box)})
    head = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>Clean image bases</title>"
            f"<style>{CSS}</style><h1>Clean bases: phase E areas without their English text</h1>"
            f"<p class=muted>{counts['areas']} areas: {counts['clean']} clean, {counts['uncertain']} uncertain, "
            f"{counts['impossible']} impossible; {counts['alternatives']} alternative bases (dashed). Per area at {scale}× (nearest neighbour; magenta = transparent): "
            "the English original, the clean base (no text: new text goes on it in a later step), and the pixels "
            "the recipe changed (white) or had to guess from their neighbours (orange). The art under the letters "
            "comes from the official variants where any of them shows it, otherwise it is drawn by hand from the "
            "surrounding pattern; every colour is one the image already has.</p>"
            f"<nav>{'<a href=#needs>Needs a closer look</a>' if flagged else ''}{''.join(nav)}</nav>"
            + (f"<h2>Revised after the owner's review ({counts['revised']}, framed in amber)</h2><ul>{''.join(revised)}"
               "</ul>" if revised else "")
            + (f"<h2 id=needs>Needs a closer look ({len(flagged)} areas: uncertain or impossible)</h2>"
               + "".join(needs) if needs else ""))
    (d / "index.html").write_text(head + "\n".join(body), encoding="utf-8")
    (d / "report.json").write_text(json.dumps({"counts": counts, "areas": report}, indent=1), encoding="utf-8")
    return {"counts": counts, "areas": report}


def main(argv: list[str] | None = None) -> None:
    from sdvet import paths

    ap = argparse.ArgumentParser()
    ap.add_argument("--content", type=Path)
    ap.add_argument("--images", type=Path, default=Path("~/sdvet/images").expanduser())
    ap.add_argument("--out", type=Path, default=Path("~/sdvet/images/previews").expanduser())
    ap.add_argument("--scale", type=int, default=4)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args(argv)
    content = Content(paths.game_content(a.content))
    rep = write_all(content, a.images, a.out, a.scale, a.only)
    print(f"{a.out / 'clean' / 'index.html'}: {rep['counts']}")
    for r in rep["areas"]:
        if r["status"] != "clean":
            print(f"  {r['status']}: {r['region']}: {r['uncertain'] or r['impossible']}")


if __name__ == "__main__":
    main()


__all__ = ["Clean", "Vote", "Hole", "Unshared", "Keep", "Fill", "Pixels", "Line", "Rows", "Cols", "Copy", "Tile", "Inpaint",
           "seasonal", "clean", "clean_sheet", "has_clean", "recipes", "by_region"]
