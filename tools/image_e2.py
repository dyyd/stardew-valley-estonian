"""Phase E step 2: Estonian text drawn onto the clean bases of the phase E problem areas, for the owner to review.

Usage (from the repo root):
    uv run python tools/image_e2.py [--content ~/sdvet/content-unpacked] [--images ~/sdvet/images]
                                    [--out ~/sdvet/images/previews] [--scale 4] [--only REGION ...]

Writes the review page ``<out>/E2/index.html`` with its PNGs and ``report.json`` (outside git: they show game
art). Nothing here ships: the pack and ``tools/make_textures.py`` don't read these recipes.

Every area with a clean base (``tools/image_clean.py``) gets a recipe in a ``tools/image_e2_<group>.py`` module
(every such module's ``RECIPES``):

- ``Alphabet``: the letters of the area's lettering, cut from words that the English art and the official variants
  draw in it (``image_text.Src``: the word is cut into glyphs at empty columns and paired with its letters), so
  every letter keeps the art's size, stroke, colours, shade and outline. Letters no word has are built, in this
  order: by a hand rule of the recipe from cut letters (``build``: an R from a P and a K's leg), by
  ``glyph_build`` from the cut letters (accents from another letter or dots in the letters' own stroke, L and F
  from E, I from T, P from R), and from the game font the area is lettered in, when its capitals are as tall. A
  letter none of these give is a red box (never a scaled or made-up letter). The page lists where every letter
  came from.
- ``Recipe``: the ``image_text.TextArea`` the text is set in (baseline, centre or left edge, spacing, lines) and
  the options to render, the first being the owner's text or the proposed one, then shorter texts, line breaks and
  alternative bases (``Clean.variant``, e.g. a wider banner). ``room``: where letters may go (default the area's
  box); an option fits when no letter pixel leaves it. Text is never squeezed to fit.
- ``Auto``: areas lettered in a game font (``image_candidates.font_labels``) are set by ``image_candidates`` in
  that font on the clean base.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import glyph_build as gb
import image_clean
import image_text as it
from make_textures import Glyph, TextureError
from PIL import Image

Rect = tuple[int, int, int, int]
MISSING = (230, 0, 0, 255)


# --- letters -----------------------------------------------------------------------------------------------------


def src_name(src: it.Src) -> str:
    return f"{src.lang} {src.word}"


Build = Callable[[Callable[[str], it.Letter]], it.Letter]


@dataclass(frozen=True)
class Cols:
    """One letter cut from absolute columns ``x0..x1-1`` of a source (``src.word`` is a label, not checked): for
    words whose letters touch or whose glyph count does not match."""
    ch: str
    src: it.Src
    x0: int
    x1: int

    @property
    def word(self) -> str:
        return self.ch


class Alphabet:
    """The letters of one lettering style. ``words``: sources cut into letters (the first word that has a letter
    gives it); ``build``: ch -> (how, fn) where ``fn(get)`` puts the letter together from others (``get(ch)``
    gives any letter of this alphabet, ``get(ch)`` inside the rule for ``ch`` the cut one); a rule replaces a cut
    letter of the same character; ``derive``: let glyph_build make accented letters, L, F, I, P and the
    hyphen from the cut letters; ``font``: a game font name (game_fonts) used for letters still missing, when its
    capitals are as tall as the cut ones. ``swap``: colour -> colour for every letter (letters cut from a sign
    lettered in another colour take this one's)."""

    def __init__(self, words: Sequence[it.Src | Cols], build: dict[str, tuple[str, Build]] | None = None,
                 derive: bool = True, font: str | None = None, swap: dict | None = None):
        self.words = list(words)
        self.swap = dict(swap or {})
        self.build = dict(build or {})
        self.derive = derive
        self.font = font
        self._cache: dict[int, dict[str, tuple[it.Letter, str] | None]] = {}

    def _cut(self, cut: it.Cutter) -> dict[str, tuple[it.Letter, str]]:
        """Every letter the words give (first word wins)."""
        memo = self._cache.setdefault(id(cut), {})
        if "\0cut" not in memo:
            got: dict[str, tuple[it.Letter, str]] = {}
            for src in self.words:
                if isinstance(src, Cols):
                    if src.ch not in got:
                        got[src.ch] = (cut.columns(src.src, src.x0, src.x1), f"{src.src.lang} {src.src.word}")
                    continue
                for ch in dict.fromkeys(c for c in src.word if not c.isspace()):
                    if ch not in got:
                        got[ch] = (cut.letter(src, ch), src_name(src))
            memo["\0cut"] = got  # type: ignore[assignment]
        return memo["\0cut"]  # type: ignore[return-value]

    def get(self, cut: it.Cutter, ch: str, _stack: tuple = ()) -> tuple[it.Letter, str] | None:
        memo = self._cache.setdefault(id(cut), {})
        if ch in memo:
            return memo[ch]
        got = self._make(cut, ch, _stack)
        memo[ch] = got
        return got

    def _make(self, cut: it.Cutter, ch: str, stack: tuple) -> tuple[it.Letter, str] | None:
        cutl = self._cut(cut)
        if ch in self.build and ch not in stack:  # a rule wins over a cut letter (and may start from it)
            how, fn = self.build[ch]

            def g(c: str) -> it.Letter:
                r = self._make(cut, c, stack + (ch,)) if c in stack + (ch,) else self.get(cut, c, stack + (ch,))
                if r is None:
                    raise TextureError(f"{ch!r} needs {c!r}, which this alphabet has not")
                return r[0]
            return fn(g), f"built: {how}"
        if ch in cutl:
            return cutl[ch]
        if not self.derive:
            return self._font(cut, ch)
        have = {c: lt.glyph.px for c, (lt, _) in cutl.items()}
        src_of = {c: lt.src for c, (lt, _) in cutl.items()}
        base_ch = gb.ACCENT_BASE.get(ch)
        if base_ch and (base_ch in self.build or base_ch not in have) and base_ch not in stack:
            b = self.get(cut, base_ch, stack + (ch,))  # an accent goes on the base letter as this alphabet has it
            if b is not None:
                have[base_ch], src_of[base_ch] = b[0].glyph.px, b[0].src
        try:
            m, model = gb.Metrics.measure(have), gb.StyleModel.learn(list(have.values()))
        except ValueError:
            m = model = None
        made = gb.accented(ch, have, have, m, model) or gb.derive(ch, have)
        if made is not None:
            base = gb.ACCENT_BASE.get(ch) or made[1][0]
            return it.Letter(Glyph(made[0]), src_of.get(base)), f"built: {made[1]}"
        return self._font(cut, ch)

    def _font(self, cut: it.Cutter, ch: str) -> tuple[it.Letter, str] | None:
        if not self.font:
            return None
        import game_fonts as gf
        font = next((f for f in gf.load_cached(cut.content.root) if f.name == self.font), None)
        cutl = self._cut(cut)
        if font is None or ch not in font.glyphs or not cutl:
            return None
        have = {c: lt.glyph.px for c, (lt, _) in cutl.items()}
        m, model = gb.Metrics.measure(have), gb.StyleModel.learn(list(have.values()))
        caps = [c for c in have if c.isupper() and c in font.glyphs]
        if not caps:
            return None
        ref = caps[0]
        f_h = -min(y for _, y in font.glyphs[ref])
        a_h = -min(y for _, y in have[ref]) - m.outline
        if f_h != a_h:
            return None  # the font's letters are another size: no letter rather than a scaled one
        px = model.paint(gb.dilate(set(font.glyphs[ch]), m.outline))
        return it.Letter(Glyph(px), None), f"game font {self.font}"

    def __call__(self, cut: it.Cutter, ch: str) -> it.Letter:
        got = self.get(cut, ch)
        if got is None:
            raise TextureError(f"no letter {ch!r}")
        return recoloured(got[0], self.swap) if self.swap else got[0]

    def source(self, cut: it.Cutter, ch: str) -> str:
        try:
            got = self.get(cut, ch)
        except TextureError as e:
            return f"error: {e}"
        return got[1] if got else "missing"


# helpers for ``build`` rules: pieces of letters (image_text.part / union / mirror do the rest)


def accent(base: it.Letter, donor: it.Letter, gap: int | None = None) -> it.Letter:
    """``base`` with the accent (the part above an empty row) of ``donor`` centred over it."""
    acc, _, g = donor.glyph.split_accent()
    return it.Letter(base.glyph.with_accent(acc, g if gap is None else gap), base.src)


def without(letter: it.Letter, pixels) -> it.Letter:
    """The letter without some of its pixels (glyph coordinates)."""
    drop = set(pixels)
    return it.Letter(Glyph({p: c for p, c in letter.glyph.px.items() if p not in drop}), letter.src)


def recoloured(letter: it.Letter, swap: dict) -> it.Letter:
    return it.Letter(Glyph({p: swap.get(c, c) for p, c in letter.glyph.px.items()}), letter.src)


# --- recipes -----------------------------------------------------------------------------------------------------


@dataclass
class Option:
    """One text to render: ``over`` overrides fields of the recipe's TextArea (lines, spacing, centre, ...),
    ``base`` names an alternative clean base (``Clean.variant``), ``room`` replaces the recipe's room.
    ``superseded``: why a newer option replaces this one (an owner change request); it still renders, so its file
    and an earlier pick of it stay, but the page and the Images tab mark it and it no longer counts as fitting.
    Options are only ever appended (and superseded, never removed or reordered): the page names their files by
    position (``<area>.c<j>.png``) and the Images tab's picks point at those files."""
    text: str
    over: dict = field(default_factory=dict)
    base: str = ""
    note: str = ""
    room: tuple[Rect, ...] = ()
    superseded: str = ""


@dataclass
class Review:
    """The owner's review of an area: ``revised``: what changed after it (the page lists and marks these);
    ``ask``: a question still open, with ``recommend``ation (listed under "Needs owner"); ``deferred``: the area
    waits for a later phase (why); ``approved``: the owner's final text, shipped in the next step."""
    revised: str = ""
    ask: str = ""
    recommend: str = ""
    deferred: str = ""
    approved: str = ""  # the owner's final text (ships in the next step); the first option renders it


@dataclass
class Recipe:
    """The Estonian text for one clean region (``region``, the inventory id). ``clean=False``: the area has no
    clean base and clears its own English (TextArea.clear). ``decided``: the owner's text, shown on the page."""
    region: str
    area: it.TextArea
    options: list[Option]
    room: tuple[Rect, ...] = ()
    note: str = ""
    decided: str = ""
    clean: bool = True
    review: Review | None = None

    @property
    def asset(self) -> str:
        return self.region.split("@")[0]


@dataclass
class Auto:
    """An area lettered in a game font: ``image_candidates`` sets each text in that font on the clean base."""
    region: str
    texts: list[str]
    note: str = ""
    decided: str = ""
    review: Review | None = None

    @property
    def asset(self) -> str:
        return self.region.split("@")[0]


def groups() -> list[str]:
    return sorted(p.stem for p in Path(__file__).parent.glob("image_e2_*.py"))


def recipes(strict: bool = True) -> list:
    """Every recipe of every group module. ``strict=False`` (the page): a module that fails to import is reported
    and skipped."""
    import importlib
    import sys
    out: list = []
    for name in groups():
        try:
            out += importlib.import_module(name).RECIPES
        except Exception as e:  # noqa: BLE001
            if strict:
                raise
            print(f"warning: {name} not loaded: {type(e).__name__}: {e}", file=sys.stderr)
    return out


def covered(rs) -> set[str]:
    """The regions the recipes ``rs`` set text in: each recipe's region and its area's copies elsewhere on the
    sheet (``TextArea.copies``: the same text, e.g. the four controller copies)."""
    out = set()
    for r in rs:
        out.add(r.region)
        asset, rect = r.region.split("@")
        x, y, w, h = (int(v) for v in rect.split(","))
        out |= {f"{asset}@{x + dx},{y + dy},{w},{h}" for dx, dy in getattr(getattr(r, "area", None), "copies", ())}
    return out


# --- rendering ---------------------------------------------------------------------------------------------------


@dataclass
class Result:
    label: str
    image: Image.Image
    base: Image.Image
    fits: bool
    outside: int = 0          # letter pixels outside the room
    width: int = 0            # widest line, px
    room_w: int = 0
    missing: str = ""
    sources: list = field(default_factory=list)   # (char, how) for every distinct letter
    error: str = ""
    note: str = ""
    same_text: bool = False   # the option sets the first option's words (perhaps on more lines or another base)
    bands: list = field(default_factory=list)  # height in px of every text line (rows with changed pixels)
    superseded: str = ""      # Option.superseded
    blank: bool = False       # no letter drawn (an error, or the render equals its base): never fits, never picked


_BASES: dict = {}


def base_image(content: it.Content, asset: str, variant: str = "") -> Image.Image:
    """The clean sheet of ``asset`` (every main recipe applied), with the alternative base ``variant`` of one of
    its regions applied on top."""
    key = (str(content.root), asset, variant)
    if key not in _BASES:
        sheet = image_clean.clean_sheet(content, asset)
        if variant:
            rs = [r for r in image_clean.recipes() if r.asset == asset and r.variant == variant]
            if not rs:
                raise TextureError(f"{asset}: no alternative base {variant!r}")
            w = image_clean.Work(content, asset, sheet)
            image_clean.apply(w, rs[0])
            sheet = w.img
        _BASES[key] = sheet
    return _BASES[key].copy()


def words_of(text: str) -> str:
    return " ".join(text.replace(" / ", " ").replace("- ", "").split())


def inside(p, rects) -> bool:
    return any(r[0] <= p[0] < r[2] and r[1] <= p[1] < r[3] for r in rects)


def draw(cut: it.Cutter, area: it.TextArea, word: str | None = None, img: Image.Image | None = None,
         strict: bool = True) -> Image.Image:
    """``image_text.render``, or the area's own ``draw(cut, word, img, strict)`` when it has one (letters that are
    not painted, e.g. lamp light brightening a wall)."""
    own = getattr(area, "draw", None)
    if callable(own):
        return own(cut, word, img, strict)
    return it.render(cut, area, word, img, strict)


def placeholder(cut: it.Cutter, area: it.TextArea) -> it.Letter:
    """A red box as tall as the area's capitals (or 5 rows), 3 wide: the length shows, no made-up letter."""
    h = 5
    for ch in "AEHOT":
        try:
            h = -area.letters(cut, ch).glyph.top
            break
        except TextureError:
            continue
    return it.Letter(Glyph({(x, y): MISSING for x in range(3) for y in range(-h, 1) if x != 1 or y in (-h, 0)}),
                     None)


def render_option(cut: it.Cutter, recipe: Recipe, opt: Option, first: str) -> Result:
    res = _render_option(cut, recipe, opt, first)
    res.superseded = opt.superseded
    if not kept(opt.text):
        res.blank = bool(res.error) or not res.bands
        res.fits = res.fits and not res.blank
    return res


def _render_option(cut: it.Cutter, recipe: Recipe, opt: Option, first: str) -> Result:
    if kept(opt.text):  # leave the English art as it is
        en = cut.content.image(recipe.asset, "en")
        base = base_image(cut.content, recipe.asset, opt.base) if recipe.clean else en
        return Result(opt.text, en, base, True, note=opt.note or "no patch: the English stays")
    area = replace(recipe.area, on_clean=recipe.clean, **opt.over)
    room = opt.room or recipe.room or (area.box,)
    missing: list[str] = []
    real = area.letters

    def letters(c: it.Cutter, ch: str) -> it.Letter:
        try:
            return real(c, ch)
        except TextureError:
            if ch not in missing:
                missing.append(ch)
            return placeholder(c, replace(area, letters=real))
    area = replace(area, letters=letters)
    base = base_image(cut.content, recipe.asset, opt.base) if recipe.clean else None
    res = Result(opt.text, base, base, False, note=opt.note, same_text=words_of(opt.text) == words_of(first))
    try:
        img = draw(cut, area, opt.text, img=base.copy() if base is not None else None, strict=False)
    except TextureError as e:
        res.error = str(e)
        if base is None:
            res.image = res.base = cut.content.image(recipe.asset, "en")
        return res
    if base is None:  # the area clears its own English: the base is the render with no letters
        base = draw(cut, area, "", strict=False) if not area.lines else _blank(cut, area)
    res.image, res.base = img, base
    moved = tuple((r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy) for r, dx, dy in area.moves)
    measure(res, room, moved)
    res.bands = bands(img, base, _union(room))
    res.fits = res.fits and not missing
    res.missing = "".join(missing)
    res.sources = [(ch, _source(cut, real, ch)) for ch in dict.fromkeys(c for c in opt.text if c not in " /")]
    return res


def fingerprints(recipe, res: Result) -> dict[str, str]:
    """{piece key: fingerprint} of a render at 1x (issue #81): the pixels of every box the patch would cover (the
    area and its copies), as sdvet.image_fingerprints hashes a packaged patch. Picking the render in the Images tab
    stores them as the approved fingerprints."""
    from sdvet.image_fingerprints import piece_key, pixel_hash

    area = getattr(recipe, "area", None)
    boxes = area.boxes() if area is not None and hasattr(area, "boxes") else [_region_rect(recipe)]
    return {piece_key(recipe.asset, (b[0], b[1], b[2] - b[0], b[3] - b[1])): pixel_hash(res.image.crop(b))
            for b in boxes}


def _union(rects) -> Rect:
    return (min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects))


def measure(res: Result, room: Sequence[Rect], moved: Sequence[Rect] = (), pad: int = 40) -> None:
    """Set ``fits``, ``outside``, ``width`` and ``room_w`` from the pixels the render changed near the room
    (decorations put back or moved, ``moved``, are not letters)."""
    img, base = res.image, res.base
    a, b = img.load(), base.load()
    x0, y0, x1, y1 = (min(r[0] for r in room), min(r[1] for r in room), max(r[2] for r in room),
                      max(r[3] for r in room))
    changed = [(x, y) for y in range(max(0, y0 - pad), min(img.height, y1 + pad))
               for x in range(max(0, x0 - pad), min(img.width, x1 + pad))
               if a[x, y] != b[x, y] and not inside((x, y), moved)]
    out = [p for p in changed if not inside(p, room)]
    res.outside, res.fits = len(out), not out
    if changed:
        res.width = max(x for x, _ in changed) - min(x for x, _ in changed) + 1
    res.room_w = x1 - x0


def bands(img: Image.Image, base: Image.Image, box: Rect, pad: int = 12) -> list[int]:
    """Heights of the runs of rows (near ``box``) where ``img`` differs from ``base``: the height of each text line,
    accents included."""
    a, b = img.load(), base.load()
    x0, y0, x1, y1 = box
    rows = [any(a[x, y] != b[x, y] for x in range(max(0, x0 - pad), min(img.width, x1 + pad)))
            for y in range(max(0, y0 - pad), min(img.height, y1 + pad))]
    out, run = [], 0
    for r in rows + [False]:
        if r:
            run += 1
        elif run:
            out.append(run)
            run = 0
    return out


def _blank(cut: it.Cutter, area: it.TextArea) -> Image.Image:
    n = len(area.lines)
    return draw(cut, area, " / ".join([" "] * n), strict=False)


def _source(cut: it.Cutter, letters, ch: str) -> str:
    if isinstance(letters, Alphabet):
        return letters.source(cut, ch)
    try:
        letters(cut, ch)
        return "hand recipe"
    except TextureError:
        return "missing"


def render_auto(content: it.Content, recipe: Auto, entry: dict) -> list[Result]:
    import image_candidates as ic
    asset = recipe.asset
    rect = tuple(int(v) for v in recipe.region.split("@")[1].split(","))
    base = base_image(content, asset)
    out = []
    first = recipe.texts[0] if recipe.texts else ""
    for text in recipe.texts:
        e = dict(entry, et=text, alternatives=None)
        cands = ic.candidates(content, asset, rect, e, (), base)
        for c in cands:
            res = Result(c.label, c.image, base, False, missing=c.missing, error=c.failed,
                         sources=[("all", "game font " + ", ".join(c.fonts))] + [("", m) for m in c.made],
                         same_text=words_of(text) == words_of(first))
            # fit by the pixels the text changed: inside the region (the English may touch its edges too)
            x, y, w, h = rect
            measure(res, ((x, y, x + w, y + h),))
            res.bands = bands(res.image, base, (x, y, x + w, y + h))
            res.blank = bool(c.failed) or not res.bands
            res.fits = res.fits and not c.missing and not c.failed and not res.blank
            out.append(res)
    return out


def kept(text: str) -> bool:
    """An option that leaves the English art as it is ("keep ARCADE")."""
    return text.lower().startswith("keep")


def status(results: list[Result]) -> str:
    """fits: the first text fits (as it is, on more lines or on another base); shorter: only a shorter text fits;
    owner: nothing fits, the owner has to give a text. Keeping the English is the owner's call, not a fit."""
    results = [r for r in results if not kept(r.label) and not r.superseded]
    if any(r.fits and r.same_text for r in results):
        return "fits"
    if any(r.fits for r in results):
        return "shorter"
    return "owner"


# --- page --------------------------------------------------------------------------------------------------------


CSS = image_clean.CSS + """
.st-fits{background:#2a7a2a;color:#fff} .st-shorter{background:#e0a000;color:#000} .st-owner{background:#b03000;color:#fff}
.src{font-size:12px;color:var(--muted);max-width:420px}
.st-deferred{background:#666;color:#fff} .st-revised{background:#2050c0;color:#fff}
.st-approved{background:#106030;color:#fff;font-weight:bold}
.area.revised{border-left:4px solid #2050c0;padding-left:8px}
.review li{margin:2px 0}
"""
STATUS_TEXT = {"fits": "fits", "shorter": "needs a shorter text", "owner": "needs owner text",
               "deferred": "deferred"}
ORDER = ("fits", "shorter", "owner", "deferred")


def _region_rect(recipe) -> Rect:
    x, y, w, h = (int(v) for v in recipe.region.split("@")[1].split(","))
    return (x, y, x + w, y + h)


def view_box(recipe, results: list[Result], img: Image.Image, pad: int = 6) -> Rect:
    if isinstance(recipe, Recipe) and recipe.area.context:
        x0, y0, x1, y1 = recipe.area.context
    else:
        x, y, w, h = (int(v) for v in recipe.region.split("@")[1].split(","))
        x0, y0, x1, y1 = x - pad, y - pad, x + w + pad, y + h + pad
    for r in results:
        a, b = r.image.load(), r.base.load()
        for y in range(max(0, y0 - 30), min(img.height, y1 + 30)):
            for x in range(max(0, x0 - 60), min(img.width, x1 + 60)):
                if a[x, y] != b[x, y]:
                    x0, y0, x1, y1 = min(x0, x - 2), min(y0, y - 2), max(x1, x + 3), max(y1, y + 3)
    return (max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1))


def _fig(rel: str, cap: str) -> str:
    return f'<figure><img src="{html.escape(rel)}" alt=""><figcaption>{cap}</figcaption></figure>'


def size_text(hs: list[int]) -> str:
    return "+".join(str(h) for h in hs) + " px" if hs else ""


def caption(r: Result, en_bands: list[int] | None = None) -> str:
    old = f"<span class=warn>superseded: {html.escape(r.superseded)}</span><br>" if r.superseded else ""
    return old + _caption(r, en_bands)


def _caption(r: Result, en_bands: list[int] | None = None) -> str:
    if r.error:
        st = f"<span class=warn>error: {html.escape(r.error)}</span>"
    elif r.blank:
        st = "<span class=warn>does not fit: no letters drawn (blank render)</span>"
    elif r.fits:
        st = "<span class=ok>fits</span>"
    else:
        why = []
        if r.outside:
            why.append(f"{r.width} px wide for {r.room_w} px of room, {r.outside} px outside")
        if r.missing:
            why.append(f"no letter for {r.missing} (red box)")
        st = f"<span class=warn>does not fit: {html.escape('; '.join(why))}</span>"
    built = [f"{ch} {how}" if ch else how for ch, how in r.sources if how.startswith(("built", "game font", "missing", "error"))]
    cut = sorted({how for _, how in r.sources if not how.startswith(("built", "game font", "missing", "error"))})
    src = ""
    if cut:
        src += "cut from: " + html.escape(", ".join(cut))
    if built:
        src += ("<br>" if src else "") + "built: " + html.escape("; ".join(built))
    note = f"<br>{html.escape(r.note)}" if r.note else ""
    size = ""
    if r.bands and not kept(r.label):
        size = f"<br>line heights {size_text(r.bands)}"
        if en_bands:
            size += f" (English {size_text(en_bands)})"
            # line by line, only when both have as many lines (labels at other heights merge into one run)
            if len(r.bands) == len(en_bands) and any(o > e + 2 for o, e in zip(r.bands, en_bands)):
                size += " <span class=warn>taller than the English</span>"
    return f"<b>{html.escape(r.label)}</b> — {st}{note}{size}<div class=src>{src}</div>"


def entries(images: Path) -> tuple[dict, dict]:
    """(region id -> the sheet entry (English, what, candidates) of its text row, region id -> the owner's text
    for it from decisions.json)."""
    import image_sheet
    inv = json.loads((images / "inventory.json").read_text(encoding="utf-8"))
    tx = json.loads((images / "transcriptions.json").read_text(encoding="utf-8"))
    dpath = images / "decisions.json"
    decisions = json.loads(dpath.read_text(encoding="utf-8"))["decisions"] if dpath.exists() else {}
    out, dec = {}, {}
    for r in image_sheet.build_rows(inv, tx):
        d = image_sheet.decision_for(r, decisions)
        for g in r["regions"]:
            out[g["id"]] = r["entry"]
            if d and d.get("text"):
                dec[g["id"]] = d["text"]
    return out, dec


def stable_stem(region: str, seen: dict[str, int]) -> str:
    """The file stem of a recipe's renders, from its region (a second recipe of the same region gets ``_2``): file
    names that do not move when areas are added or removed, so the owner's picks keep pointing at the same render."""
    base = "r-" + re.sub(r"[^A-Za-z0-9]+", "_", region).strip("_")
    seen[base] = seen.get(base, 0) + 1
    return base if seen[base] == 1 else f"{base}_{seen[base]}"


def option_file(stem: str, label: str, used: set[str]) -> str:
    """An option's render file, from its text (another option with the same text gets ``_2``, ``_3``)."""
    name = f"{stem}.o{hashlib.sha1(label.encode('utf-8')).hexdigest()[:8]}"
    n, out = 1, name
    while out in used:
        n += 1
        out = f"{name}_{n}"
    used.add(out)
    return out + ".png"


def write_page(content: it.Content, images: Path, out: Path, scale: int = 4, only: list[str] | None = None) -> dict:
    d = out / "E2"
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob("*.png"):
        old.unlink()
    cut = it.Cutter(content)
    ents, decided = entries(images)
    rs = [r for r in recipes(strict=False) if not only or r.region in only]
    have = covered(rs)
    if not only:  # every clean region must have a recipe; list the ones still without
        missing = [c.region for c in image_clean.recipes() if not c.variant and c.region not in have]
    else:
        missing = []
    groups: dict[str, list] = {}
    for r in rs:
        groups.setdefault(r.asset, []).append(r)
    counts = {"areas": 0, "fits": 0, "shorter": 0, "owner": 0, "deferred": 0, "built": 0, "revised": 0,
              "no_recipe": len(missing)}
    revised_list: list[str] = []
    approved_list: list[str] = []
    asks: dict[tuple, list[str]] = {}  # (question, recommendation) -> links (seasons share one question)
    report = []
    body, nav = [], []
    worst: dict[str, str] = {}  # region -> its worst status (a region with two texts, e.g. sign and label, needs both)
    built: set = set()
    anchors: set = set()
    stems: dict[str, int] = {}
    for gi, (asset, grs) in enumerate(sorted(groups.items())):
        nav.append(f'<a href="#g{gi}">{html.escape(asset)} ({len(grs)})</a>')
        body.append(f"<h2 id=g{gi}>{html.escape(asset)}</h2>")
        for k, r in enumerate(grs):
            entry = ents.get(r.region, {})
            if isinstance(r, Auto):
                results = render_auto(content, r, entry)
            else:
                # the text the others are compared with: the first option still current (not superseded)
                first = next((o.text for o in r.options if not o.superseded), r.options[0].text)
                results = [render_option(cut, r, o, first) for o in r.options]
            rv = r.review or Review()
            st = "deferred" if rv.deferred else status(results)
            worst[r.region] = max(worst.get(r.region, "fits"), st, key=ORDER.index)
            en = content.image(r.asset, "en")
            vb = view_box(r, results, en)
            stem = stable_stem(r.region, stems)
            used: set[str] = set()
            image_clean.magnify(en, vb, scale).save(d / f"{stem}.en.png")
            base0 = base_image(content, r.asset) if getattr(r, "clean", True) else (results[0].base if results else en)
            en_bands = bands(en, base0, _region_rect(r))
            figs = [_fig(f"{stem}.en.png", "English" + (f"<br>line heights {size_text(en_bands)}" if en_bands else ""))]
            image_clean.magnify(base0, vb, scale).save(d / f"{stem}.clean.png")
            figs.append(_fig(f"{stem}.clean.png", "clean base" if getattr(r, "clean", True) else "English cleared"))
            rep = []
            for j, res in enumerate(results):
                file = option_file(stem, res.label, used)
                image_clean.magnify(res.image, vb, scale).save(d / file)
                figs.append(_fig(file, caption(res, en_bands)))
                built.update((r.region, ch) for ch, how in res.sources if how.startswith("built"))
                rep.append({"text": res.label, "fits": res.fits, "outside": res.outside, "width": res.width,
                            "room": res.room_w, "missing": res.missing, "error": res.error,
                            "sources": res.sources, "bands": res.bands, "file": file,
                            "superseded": res.superseded, "blank": res.blank,
                            "fingerprints": fingerprints(r, res)})
            owner = r.decided or decided.get(r.region, "")
            dec = f"owner decided: {html.escape(owner)}" if owner else "proposed text (no owner decision yet)"
            note = f"<div class=muted>{html.escape(r.note)}</div>" if r.note else ""
            anchor = f"r-{r.region}" + (f"-{k}" if f"r-{r.region}" in anchors else "")
            anchors.add(anchor)
            label = html.escape(entry.get("en") or r.region)
            link = f"<a href='#{html.escape(anchor)}'>{label}</a> <span class=muted>{html.escape(r.region)}</span>"
            extra = ""
            if rv.approved:
                approved_list.append(f"<li>{link}: <b>{html.escape(rv.approved)}</b></li>")
                extra += f"<div><span class='badge st-approved'>APPROVED</span> {html.escape(rv.approved)}</div>"
            if rv.revised:
                revised_list.append(f"<li>{link}: {html.escape(rv.revised)}</li>")
                extra += f"<div><span class='badge st-revised'>revised</span> {html.escape(rv.revised)}</div>"
            if rv.deferred:
                asks.setdefault(("deferred: " + rv.deferred, ""), []).append(link)
                extra += f"<div><span class='badge st-deferred'>deferred</span> {html.escape(rv.deferred)}</div>"
            fit_alt = next((x.label for x in results if x.fits and not kept(x.label) and not x.superseded), "")
            if rv.ask or (st == "owner" and not rv.deferred and not rv.approved):
                q = rv.ask or "no option fits: the owner has to give a text"
                recommend = rv.recommend or fit_alt
                rec = f" <i>Recommendation: {html.escape(recommend)}</i>" if recommend else ""
                asks.setdefault((q, recommend), []).append(link)
                extra += f"<div><b>Needs owner:</b> {html.escape(q)}{rec}</div>"
            cls = "area revised" if rv.revised else "area"
            body.append(f"<div class='{cls}' id='{html.escape(anchor)}'><b>{html.escape(entry.get('en') or '')}</b> "
                        f"<span class='badge st-{st}'>{STATUS_TEXT[st]}</span> <span class=muted>"
                        f"{html.escape(r.region)} · {dec}</span>{extra}{note}<div class=row>{''.join(figs)}</div></div>")
            report.append({"region": r.region, "status": st, "decided": owner, "revised": rv.revised,
                           "approved": rv.approved,
                           "ask": rv.ask, "recommend": rv.recommend, "deferred": rv.deferred,
                           "en_bands": en_bands, "options": rep})
    counts["areas"] = len(worst)
    for st in worst.values():
        counts[st] += 1
    counts["built"] = len(built)
    counts["revised"] = len(revised_list)
    counts["approved"] = len(approved_list)
    review = ""
    if approved_list:
        review += (f"<h2>APPROVED by the owner: ships in the next step ({len(approved_list)})</h2>"
                   f"<ul class=review>{''.join(approved_list)}</ul>")
    if revised_list:
        review += f"<h2>Revised after owner review ({len(revised_list)})</h2><ul class=review>{''.join(revised_list)}</ul>"
    if asks:
        items = "".join(f"<li>{'; '.join(links)}: {html.escape(q)}"
                        + (f" <i>Recommendation: {html.escape(rec)}</i>" if rec else "") + "</li>"
                        for (q, rec), links in asks.items())
        review += f"<h2>Needs owner ({len(asks)})</h2><ul class=review>{items}</ul>"
    head = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>Images E2 text</title>"
            f"<style>{CSS}</style><h1>Phase E step 2: Estonian text on the clean bases</h1>"
            f"<p class=muted>{counts['areas']} areas: <span class='badge st-fits'>{counts['fits']} fit</span> "
            f"<span class='badge st-shorter'>{counts['shorter']} need a shorter text</span> "
            f"<span class='badge st-owner'>{counts['owner']} need owner text</span> "
            f"<span class='badge st-deferred'>{counts['deferred']} deferred</span>"
            + (f" · <span class=warn>{len(missing)} clean areas have no text recipe yet</span>" if missing else "")
            + f". Per area at {scale}× (nearest neighbour; magenta = transparent): the English original, the clean "
            "base, then each Estonian option: the owner's text (or the proposed one) first, then shorter texts, line "
            "breaks and wider bases. Letters are cut from the area's own art and its official variants at their true "
            "size; letters no variant draws are built from those letters (listed under each picture), never scaled. "
            "An option fits when every letter pixel stays in the free room of the sign. Line heights (accents "
            "included) are given for the English and every option, to compare letter sizes. Nothing here ships.</p>"
            f"<nav>{''.join(nav)}</nav>" + review)
    tail = ""
    if missing:
        tail = "<h2>No text recipe yet</h2><ul>" + "".join(f"<li>{html.escape(m)}</li>" for m in missing) + "</ul>"
    (d / "index.html").write_text(head + "\n".join(body) + tail, encoding="utf-8")
    (d / "report.json").write_text(json.dumps({"counts": counts, "areas": report, "no_recipe": missing},
                                              ensure_ascii=False, indent=1), encoding="utf-8")
    return {"counts": counts, "areas": report, "no_recipe": missing}


def main(argv: list[str] | None = None) -> None:
    from sdvet import paths

    ap = argparse.ArgumentParser()
    ap.add_argument("--content", type=Path)
    ap.add_argument("--images", type=Path, default=Path("~/sdvet/images").expanduser())
    ap.add_argument("--out", type=Path, default=Path("~/sdvet/images/previews").expanduser())
    ap.add_argument("--scale", type=int, default=4)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args(argv)
    content = it.Content(paths.game_content(a.content))
    rep = write_page(content, a.images, a.out, a.scale, a.only)
    print(f"{a.out / 'E2' / 'index.html'}: {rep['counts']}")
    for r in rep["areas"]:
        print(f"  {r['status']:8s} {r['region']}: " + " | ".join(
            f"{o['text']}{'' if o['fits'] else ' ✗'}" for o in r["options"]))


if __name__ == "__main__":
    import image_e2  # the recipe modules import image_e2: run that module, not a second copy of it

    image_e2.main()
