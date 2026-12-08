"""Estonian text for small text areas in game images, built from letters cut out of the official localized variants.

Used by ``tools/make_textures.py``; the area recipes live in ``tools/image_areas.py``.

How it works, per area (one rectangle of one asset):

- ``Src`` names a word drawn in an official variant: the asset, the language, the box around the word, the word
  itself and the baseline row. Its text pixels are the pixels that are neither background (the most common colour
  of their row in the box) nor identical in every Latin variant (frame, decorations). They are cut into glyphs at
  empty columns and paired with the letters of the word (spaces skipped); a count mismatch is an error, so a
  recipe can't silently take the wrong letter.
- A letter is a ``Glyph`` (see make_textures) whose rows are relative to its source baseline, plus the source it
  came from. Missing letters are put together from cut pieces (``part``, ``union``); nothing is drawn freehand.
- ``TextArea`` clears the English text inside its box (to the row background), lays the letters out with a fixed
  spacing, centred, on the target baseline, recolours letters that come from a differently coloured label, and
  fails with ``TextureError`` when a pixel would leave the box. The patch is the box, applied with EditImage.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from make_textures import Glyph, TextureError, segment
from PIL import Image

Rect = tuple[int, int, int, int]  # x0, y0, x1, y1 (end exclusive)
Colour = tuple[int, int, int, int]
LATIN = ("en", "de-DE", "fr-FR", "es-ES", "pt-BR", "it-IT", "tr-TR", "hu-HU")
# Sources also compare with ru-RU and zh-CN: their words rarely share a pixel with the Latin ones, so a letter
# pixel that every Latin variant happens to draw at the same place is still cut as text.
SRC_LANGS = LATIN + ("ru-RU", "zh-CN")


class Content:
    """The unpacked game content: ``image(asset, lang)`` loads ``<asset>.png`` / ``<asset>.<lang>.png`` as RGBA."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._cache: dict[tuple[str, str], Image.Image] = {}

    def image(self, asset: str, lang: str = "en") -> Image.Image:
        key = (asset, lang)
        if key not in self._cache:
            name = f"{asset}.png" if lang == "en" else f"{asset}.{lang}.png"
            path = self.root / name
            if not path.exists():
                raise TextureError(f"missing {path}")
            self._cache[key] = Image.open(path).convert("RGBA")
        return self._cache[key]

    def langs(self, asset: str, wanted: tuple[str, ...] = LATIN) -> list[str]:
        return [lang for lang in wanted if lang == "en" or (self.root / f"{asset}.{lang}.png").exists()]


def near(a: Colour, b: Colour, tol: int = 4) -> bool:
    if a[3] == 0 and b[3] == 0:
        return True
    return max(abs(x - y) for x, y in zip(a, b)) <= tol


def row_bg(img: Image.Image, box: Rect, banded: bool = False) -> list[Colour]:
    """Background of every row of ``box``: the most common colour of the box, or with ``banded`` (horizontal
    colour bands, e.g. a gradient button) of each row."""
    px = img.load()
    if not banded:
        bg = Counter(px[x, y] for y in range(box[1], box[3]) for x in range(box[0], box[2])).most_common(1)[0][0]
        return [bg] * (box[3] - box[1])
    return [Counter(px[x, y] for x in range(box[0], box[2])).most_common(1)[0][0] for y in range(box[1], box[3])]


class Frame:
    """What every Latin variant of ``asset`` has in common inside ``box``: those pixels are frame or decoration,
    never text. ``langs`` limits the variants (some redraw the frame too)."""

    def __init__(self, content: Content, asset: str, box: Rect, langs: tuple[str, ...] = LATIN):
        self.box = box
        imgs = [content.image(asset, lang).load() for lang in content.langs(asset, langs)]
        self.imgs = imgs
        x0, y0, x1, y1 = box
        self.uni = {(x, y): imgs[0][x, y] for y in range(y0, y1) for x in range(x0, x1)
                    if all(p[x, y] == imgs[0][x, y] for p in imgs[1:])}

    def bg(self, img: Image.Image, banded: bool = False) -> list[Colour]:
        """Background of every row: the most common colour among the pixels every variant shares (text differs
        between variants, the background doesn't), over the whole box or, with ``banded`` (horizontal colour
        bands such as a gradient button), per row. A row where no pixel is shared takes the most common colour
        of the variant in which that colour covers the most of the row (the one with the least text there)."""
        x0, y0, x1, y1 = self.box
        if not banded:
            shared = Counter(self.uni.values())
            bg = shared.most_common(1)[0][0] if shared else row_bg(img, self.box)[0]
            return [bg] * (y1 - y0)
        out = []
        for y in range(y0, y1):
            shared = Counter(c for (_, py), c in self.uni.items() if py == y)
            if shared:
                out.append(shared.most_common(1)[0][0])
                continue
            modes = [Counter(px[x, y] for x in range(x0, x1)).most_common(1)[0] for px in self.imgs]
            out.append(max(modes, key=lambda m: m[1])[0])
        return out

    def text(self, img: Image.Image, bg: list[Colour], tol: int = 4) -> dict[tuple[int, int], Colour]:
        """Absolute (x, y) -> colour of the text pixels of ``img`` in the box."""
        px = img.load()
        x0, y0, x1, y1 = self.box
        return {(x, y): px[x, y] for y in range(y0, y1) for x in range(x0, x1)
                if (x, y) not in self.uni and not near(px[x, y], bg[y - y0], tol)}


@dataclass(frozen=True)
class Src:
    """A word drawn in one variant: ``box`` holds the word and nothing else that varies; ``base`` is the absolute
    row of the baseline (the bottom row of capital letters). ``splits`` are extra absolute x positions where
    touching letters are cut apart; ``langs`` the variants that define the frame."""
    asset: str
    lang: str
    box: Rect
    word: str
    base: int
    splits: tuple[int, ...] = ()
    langs: tuple[str, ...] = SRC_LANGS
    tol: int = 4
    banded: bool = False
    ink_only: bool = False  # drop pixels far from the word's ink and shade (sparkles, snow, leaves)
    # letters touch through their bevel or outline: cut at the empty columns of the ink (the most common text
    # colour) and give every other pixel to the nearest ink glyph, the right one on a tie (a bevel sits left of
    # the stroke it belongs to)
    by_ink: bool = False
    # the box holds only the word on a flat plate: its text is every pixel not of the plate colour (the most
    # common one; with ``inks``: the pixels of those colours), without comparing variants (they share stroke
    # pixels at the same places)
    plain: bool = False
    # the background is the colour of this pixel of the English image (a box mostly filled by letters would
    # vote for the letter fill)
    bg_at: tuple[int, int] | None = None
    # only pixels of these exact colours are text (letters drawn over a busy background such as a horizon line)
    inks: tuple[Colour, ...] = ()


@dataclass
class Letter:
    glyph: Glyph       # rows relative to the baseline
    src: Src | None    # where its colours come from (None: already in the target colours)


class Cutter:
    def __init__(self, content: Content):
        self.content = content
        self._frames: dict = {}
        self._words: dict = {}

    def frame(self, asset: str, box: Rect, langs: tuple[str, ...] = LATIN) -> Frame:
        key = (asset, box, langs)
        if key not in self._frames:
            self._frames[key] = Frame(self.content, asset, box, langs)
        return self._frames[key]

    def bg(self, src: Src) -> list[Colour]:
        if src.bg_at is not None:
            return [self.content.image(src.asset, "en").getpixel(src.bg_at)] * (src.box[3] - src.box[1])
        return self.frame(src.asset, src.box, src.langs).bg(self.content.image(src.asset, "en"), src.banded)

    def pixels(self, src: Src) -> dict[tuple[int, int], Colour]:
        img = self.content.image(src.asset, src.lang)
        if src.plain:
            plate = row_bg(img, src.box)[0]
            pix = img.load()
            x0, y0, x1, y1 = src.box
            return {(x, y): pix[x, y] for y in range(y0, y1) for x in range(x0, x1)
                    if (pix[x, y] in src.inks if src.inks else not near(pix[x, y], plate, src.tol))}
        bg = self.bg(src)
        px = self.frame(src.asset, src.box, src.langs).text(img, bg, src.tol)
        if src.inks:
            px = {p: c for p, c in px.items() if c in src.inks}
        return ink_pixels(px) if src.ink_only else px

    def glyphs(self, src: Src) -> list[Glyph]:
        """The glyphs of the word, one per non-space character, rows relative to the baseline, x relative to the
        box."""
        if src not in self._words:
            px = self.pixels(src)
            rel = {(x - src.box[0], y - src.base): c for (x, y), c in px.items()}
            splits = tuple(s - src.box[0] for s in src.splits)
            gs = segment_by_ink(rel, splits) if src.by_ink else segment(rel, splits)
            want = [ch for ch in src.word if not ch.isspace()]
            if len(gs) != len(want):
                widths = [g.w for g in gs]
                raise TextureError(f"{src.asset}.{src.lang} {src.box}: {len(gs)} glyphs {widths} for "
                                   f"{len(want)} letters of {src.word!r}")
            self._words[src] = gs
        return self._words[src]

    def columns(self, src: Src, x0: int, x1: int, y0: int | None = None, y1: int | None = None) -> Letter:
        """The text pixels of the source in absolute columns x0..x1-1 and rows y0..y1-1: for joined scripts,
        where letters share no empty column. ``src.word`` is not checked."""
        px = {(x - x0, y - src.base): c for (x, y), c in self.pixels(src).items()
              if x0 <= x < x1 and (y0 is None or y0 <= y) and (y1 is None or y < y1)}
        if not px:
            raise TextureError(f"{src.asset}.{src.lang}: no text in columns {x0}..{x1}")
        return Letter(Glyph(px), src)

    def letter(self, src: Src, ch: str, nth: int = 0) -> Letter:
        """The ``nth`` occurrence of ``ch`` in the source word."""
        want = [c for c in src.word if not c.isspace()]
        idx = [i for i, c in enumerate(want) if c == ch]
        if len(idx) <= nth:
            raise TextureError(f"{ch!r} not in {src.word!r}")
        return Letter(self.glyphs(src)[idx[nth]], src)


def segment_by_ink(px: dict, splits: tuple[int, ...] = ()) -> list[Glyph]:
    """Glyphs cut at the empty columns of the ink (the most common colour); the other pixels join the nearest
    ink glyph, the right one on a tie."""
    ink = palette(px, 1)[0]
    cols = sorted({x for (x, _), c in px.items() if c == ink})
    groups: list[list[int]] = []
    for x in cols:
        if groups and (x != groups[-1][-1] + 1 or x in splits):
            groups.append([x])
        elif groups:
            groups[-1].append(x)
        else:
            groups.append([x])
    ranges = [(g[0], g[-1]) for g in groups]
    out: list[dict] = [{} for _ in ranges]

    def dist(x, r):
        return 0 if r[0] <= x <= r[1] else (r[0] - x if x < r[0] else x - r[1])
    for (x, y), c in px.items():
        best = min(range(len(ranges)), key=lambda i: (dist(x, ranges[i]), -i))
        out[best][(x, y)] = c
    return [Glyph(g) for g in out]


# --- pieces --------------------------------------------------------------------------------------------------


def part(letter: Letter, cols: tuple[int, int] | None = None, rows: tuple[int, int] | None = None) -> Letter:
    """The pixels of a letter in glyph columns cols[0]..cols[1]-1 and baseline rows rows[0]..rows[1]-1."""
    px = {(x, y): c for (x, y), c in letter.glyph.px.items()
          if (cols is None or cols[0] <= x < cols[1]) and (rows is None or rows[0] <= y < rows[1])}
    if not px:
        raise TextureError("empty part")
    # keep the original column offset so pieces can be re-assembled by their own coordinates
    g = Glyph(px)
    g.px = {(x + min(p[0] for p in px), y): c for (x, y), c in g.px.items()}
    g.w = max(x for x, _ in g.px) + 1
    return Letter(g, letter.src)


def union(*pieces: tuple[Letter, int, int]) -> Letter:
    """Lay pieces (letter, dx, dy) on top of each other; later pieces win. The colours come from the first."""
    px: dict = {}
    for letter, dx, dy in pieces:
        for (x, y), c in letter.glyph.px.items():
            px[(x + dx, y + dy)] = c
    return Letter(Glyph(px), pieces[0][0].src)


def mirror(letter: Letter) -> Letter:
    g = letter.glyph
    return Letter(Glyph({(g.w - 1 - x, y): c for (x, y), c in g.px.items()}), letter.src)


# --- colours -------------------------------------------------------------------------------------------------


def ink_pixels(px: dict, n: int = 2, dist: int = 50) -> dict:
    """The pixels whose colour (RGB) is near one of the ``n`` most common ones: the letters and their shade,
    without decorations in other colours."""
    inks = [c for c, _ in Counter(px.values()).most_common(n)]
    return {p: c for p, c in px.items() if any(max(abs(a - b) for a, b in zip(c[:3], i[:3])) <= dist for i in inks)}


def palette(px: dict, n: int = 6) -> list[Colour]:
    """Ink colours by frequency, most common (the letter body) first."""
    return [c for c, _ in Counter(px.values()).most_common(n)]


def rank_map(src: list[Colour], dst: list[Colour]) -> Callable[[Colour], Colour]:
    """Map the i-th most common source colour to the i-th most common target colour (the body to the body, the
    shade to the shade); other colours go through the nearest source colour."""
    def f(c: Colour) -> Colour:
        if c in src:
            i = src.index(c)
        else:
            i = min(range(len(src)), key=lambda k: sum((a - b) ** 2 for a, b in zip(c, src[k])))
        return dst[min(i, len(dst) - 1)]
    return f


def blend(c: Colour, bg: Colour, ink: Colour, bg2: Colour, ink2: Colour) -> Colour:
    """``c`` as a mix of ``bg`` and ``ink``, re-mixed from ``bg2`` and ``ink2``."""
    d = [i - b for i, b in zip(ink[:3], bg[:3])]
    n = sum(v * v for v in d) or 1
    t = max(0.0, min(1.0, sum((a - b) * v for a, b, v in zip(c[:3], bg[:3], d)) / n))
    if t > 0.97:
        return ink2
    return tuple(round(b + t * (i - b)) for b, i in zip(bg2[:3], ink2[:3])) + (c[3],)


# --- areas ---------------------------------------------------------------------------------------------------


@dataclass
class TextArea:
    """One text area to replace. ``box`` is cleared (``clear="box"``: every pixel to its row background;
    ``"text"``: only the English text pixels; ``"ink"``: only English text pixels near the word's ink and shade,
    so decorations in other colours stay; ``"plate"``: every pixel to the box's most common colour, for a flat
    sign whose variants share stroke pixels) and the word is drawn centred in it on row
    ``base``. ``letters`` builds the Letter for every character (a space is ``space`` pixels wide).
    ``recolour``: None (letters already have the target colours), "rank" (palette by frequency) or "blend"
    (two-colour text on an opaque, possibly banded background). ``copies``: (dx, dy) of identical copies of the
    area elsewhere in the asset that get the same patch. ``owner``: alternatives the owner must choose from
    instead of shipping (the word does not fit or is not decided); ``alts`` maps each alternative to its own
    ``letters`` function when it needs one."""
    id: str
    asset: str
    box: Rect
    base: int
    word: str
    letters: Callable[[Cutter, str], Letter]
    spacing: int = 1
    space: int = 3
    clear: str = "box"
    banded: bool = False
    recolour: str | None = None
    langs: tuple[str, ...] = LATIN
    copies: tuple[tuple[int, int], ...] = ()
    centre: float | None = None          # absolute x of the centre (default: centre of the box)
    owner: tuple[str, ...] = ()
    note: str = ""
    context: Rect | None = None          # region shown around the area in the review sheet
    kern: dict = field(default_factory=dict)  # (left char, right char) -> extra spacing
    # decorations (e.g. birds) of the English image moved to make room, as official variants do: (rect of the
    # English image, dx, dy); painted after clearing, before the letters. Use with clear="box".
    moves: tuple[tuple[Rect, int, int], ...] = ()
    # other placements shown on the review sheet next to the shipped one: (label, field overrides)
    options: tuple[tuple[str, dict], ...] = ()
    # where the background and ink colours are measured when the box reaches into frame highlights (same rows as
    # ``box``); default: the box itself
    bg_box: Rect | None = None
    # absolute x of the first text column: left-aligned text (form lines) instead of centred
    left: int | None = None
    # a dotted leader after the word (form lines "Bus.......40000g"): (row, step, x of its last dot). Its dots
    # are frame (every variant draws them) but may be cleared; they are redrawn every ``step`` columns from the
    # last dot leftwards, up to ``LEADER_GAP`` columns from the word.
    leader: tuple[int, int, int] | None = None
    # exact colour swaps for letters from a variant that draws them in another shade (winter signs): (from, to)
    remap: tuple[tuple[Colour, Colour], ...] = ()
    bg_at: tuple[int, int] | None = None  # as Src.bg_at
    inks: tuple[Colour, ...] = ()          # with clear="inks": the colours of the English letters
    # several lines: the word is split at " / ", one (baseline row, centre x or None) per line
    lines: tuple[tuple[int, float | None], ...] = ()
    # with clear="plate": keep what every variant (also ru-RU and zh-CN) draws the same, e.g. a bubble's border
    keep_frame: bool = False
    # with clear="inks": every pixel of the ink colours in the box is English text, without comparing variants
    # (an asset with one variant that draws its letters over the same places)
    plain: bool = False
    # with clear="inks": single ink pixels with no ink neighbour (stars in a night sky) are not text and stay
    keep_specks: bool = False
    # start from the clean base of the asset (tools/image_clean.py: the English text already removed and the art
    # under it rebuilt) instead of clearing the English letters here; ``clear`` is then not used
    on_clean: bool = False

    @property
    def colour_box(self) -> Rect:
        if self.bg_box is None:
            return self.box
        if (self.bg_box[1], self.bg_box[3]) != (self.box[1], self.box[3]):
            raise TextureError(f"{self.id}: bg_box {self.bg_box} must have the rows of the box {self.box}")
        return self.bg_box

    @property
    def rect(self) -> list[int]:
        x0, y0, x1, y1 = self.box
        return [x0, y0, x1 - x0, y1 - y0]

    def boxes(self) -> list[Rect]:
        x0, y0, x1, y1 = self.box
        return [self.box] + [(x0 + dx, y0 + dy, x1 + dx, y1 + dy) for dx, dy in self.copies]


LEADER_GAP = 4  # en: "Minecarts" ends 4 columns before its first leader dot


def area_bg(cut: Cutter, area: TextArea) -> list[Colour]:
    """Row backgrounds of the area (see Frame.bg), or the colour at ``area.bg_at``."""
    en = cut.content.image(area.asset, "en")
    if area.bg_at is not None:
        return [en.getpixel(area.bg_at)] * (area.box[3] - area.box[1])
    return cut.frame(area.asset, area.colour_box, area.langs).bg(en, area.banded)


def target_colours(cut: Cutter, area: TextArea) -> tuple[list[Colour], list[Colour]]:
    """(row backgrounds, ink palette) of the English text in the area."""
    img = cut.content.image(area.asset, "en")
    frame = cut.frame(area.asset, area.colour_box, area.langs)
    bg = area_bg(cut, area)
    px = frame.text(img, bg)
    if area.clear == "ink":
        px = ink_pixels(px)
    if area.clear == "inks":
        px = {p: c for p, c in px.items() if c in area.inks}
    return bg, palette(px)


@dataclass
class DrawnArea:
    """A letter no official variant draws, given as a pixel pattern: ``rows`` of characters from ``origin``, each
    character a colour picked from the English sheet at ``colours[ch]`` (so the pattern is new drawing in the
    image's own palette), "." transparent. The box is cleared to transparent first, then the pattern painted."""
    id: str
    asset: str
    box: Rect
    origin: tuple[int, int]
    rows: tuple[str, ...]
    colours: dict[str, tuple[int, int]]
    word: str = ""
    note: str = ""
    copies: tuple = ()
    owner: tuple = ()
    context: Rect | None = None
    opaque: bool = False  # the pattern covers the box (no "."): painted over the sheet, nothing cleared first
    on_clean: bool = False  # painted on the clean base of the asset (tools/image_clean.py), as TextArea.on_clean

    def boxes(self) -> list[Rect]:
        return [self.box]

    def paint(self, sheet: Image.Image, english: Image.Image | None = None) -> Image.Image:
        """The pattern painted on ``sheet``; its colours are picked from ``english`` (the English sheet; default
        ``sheet``), so a clean base under the box does not change them."""
        out = sheet.copy()
        x0, y0, x1, y1 = self.box
        palette = {ch: (english or sheet).getpixel(xy) for ch, xy in self.colours.items()}
        for y in range(y0, y1):
            for x in range(x0, x1):
                if not self.opaque:
                    out.putpixel((x, y), (0, 0, 0, 0))
        for dy, row in enumerate(self.rows):
            for dx, ch in enumerate(row):
                x, y = self.origin[0] + dx, self.origin[1] + dy
                if not (x0 <= x < x1 and y0 <= y < y1):
                    raise TextureError(f"{self.id}: pattern pixel ({x}, {y}) outside the box {self.box}")
                if ch == ".":
                    continue
                if ch not in palette:
                    raise TextureError(f"{self.id}: no colour for {ch!r}")
                out.putpixel((x, y), palette[ch])
        return out


def _set_line(cut: Cutter, area: TextArea, word: str, base: int, centre: float | None, bg, ink):
    """(pixels, width, left x) of one line of ``word`` on row ``base``, centred on ``centre`` (default: the
    English text's centre) or starting at ``area.left``."""
    letters = [None if ch == " " else area.letters(cut, ch) for ch in word]
    # layout: glyph boxes ``spacing`` apart, a space adds ``space`` pixels
    xs, x = [], 0
    prev = None
    for ch, letter in zip(word, letters):
        if letter is None:
            x += area.space
            prev = None
            continue
        if prev is not None:
            x += area.spacing + area.kern.get((prev, ch), 0)
        xs.append(x)
        x += letter.glyph.w
        prev = ch
    placed = [lt for lt in letters if lt is not None]
    if area.left is not None:
        left = area.left
    else:
        c = centre if centre is not None else english_centre(cut, area)
        left = round(c - x / 2)
    pixels: dict[tuple[int, int], Colour] = {}
    for letter, gx in zip(placed, xs):
        f = colour_fn(cut, area, letter, bg, ink)
        for (px_, py), c in letter.glyph.px.items():
            pixels[(left + gx + px_, base + py)] = f(c, py)
    return pixels, x, left


def render(cut: Cutter, area: TextArea | DrawnArea, word: str | None = None, img: Image.Image | None = None,
           strict: bool = True) -> Image.Image:
    """The English image with ``word`` (default ``area.word``) drawn into the area and its copies. With
    ``strict=False`` (previews of alternatives that don't fit) letters may spill out of the box."""
    if area.on_clean and img is None:
        import image_clean
        img = image_clean.clean_sheet(cut.content, area.asset)
    if isinstance(area, DrawnArea):
        return area.paint(img or cut.content.image(area.asset, "en"), cut.content.image(area.asset, "en"))
    word = area.word if word is None else word
    out = (img or cut.content.image(area.asset, "en")).copy()
    bg, ink = target_colours(cut, area)
    if area.lines:
        parts = [w.strip() for w in word.split(" / ")]
        if len(parts) != len(area.lines):
            raise TextureError(f"{area.id}: {word!r} has {len(parts)} lines for {len(area.lines)}")
        pixels, total, left = {}, 0, area.box[0]
        for part_word, (base, centre) in zip(parts, area.lines):
            px_, w, _ = _set_line(cut, area, part_word, base, centre, bg, ink)
            pixels.update(px_)
            total = max(total, w)
    else:
        pixels, total, left = _set_line(cut, area, word, area.base, area.centre, bg, ink)
    x0, y0, x1, y1 = area.box
    if area.leader is not None:
        row, step, last = area.leader
        dot = cut.content.image(area.asset, "en").getpixel((last, row))
        right = max((p[0] for p in pixels), default=left - LEADER_GAP)
        for lx in range(last, right + LEADER_GAP - 1, -step):
            pixels.setdefault((lx, row), dot)
    outside = [p for p in pixels if not (x0 <= p[0] < x1 and y0 <= p[1] < y1)]
    if outside and strict:
        raise TextureError(f"{area.id}: {word!r} does not fit: {total}px wide in a {x1 - x0}px box, "
                           f"{len(outside)} pixels outside {area.box}")
    en_px = cut.content.image(area.asset, "en").load()
    decor = {(x + mx, y + my): en_px[x, y] for (rx0, ry0, rx1, ry1), mx, my in area.moves
             for y in range(ry0, ry1) for x in range(rx0, rx1) if en_px[x, y][3]}
    stray = [p for p in decor if not (x0 <= p[0] < x1 and y0 <= p[1] < y1)]
    if stray:
        raise TextureError(f"{area.id}: moved decoration leaves the box {area.box} at {stray[0]}")
    # on a clean base the decorations are still in place (only letters were removed): the ones the area moves are
    # taken away first, to what clearing the English text there gives (the row background). Only decorations the
    # clean base still holds unchanged: a base that removed one with the letters (the Mysterium diamond: some of
    # its pixels differ from the English) needs no lifting, and such an area may not be clearable from the English
    # at all (clear="box" over a poster raises, which left the Mysterium render blank after #82)
    lifted = {}
    if area.on_clean and any(mx or my for _r, mx, my in area.moves):
        opx = out.load()
        held = []
        for (rx0, ry0, rx1, ry1), mx, my in area.moves:
            pts = [(x, y) for y in range(ry0, ry1) for x in range(rx0, rx1) if en_px[x, y][3]]
            if (mx or my) and all(opx[p] == en_px[p] for p in pts):
                held += pts
        if held:
            cleared = cut.content.image(area.asset, "en").copy()
            clear(cut, area, cleared)
            cpx = cleared.load()
            lifted = {p: cpx[p] for p in held}
    for dx, dy in [(0, 0), *area.copies]:
        if not area.on_clean:
            clear(cut, area, out, dx, dy)
        pix = out.load()
        for (px_, py), c in lifted.items():
            pix[px_ + dx, py + dy] = c
        for (px_, py), c in decor.items():
            pix[px_ + dx, py + dy] = c
        for (px_, py), c in pixels.items():
            if 0 <= px_ + dx < out.width and 0 <= py + dy < out.height:
                pix[px_ + dx, py + dy] = c
    return out


def english_centre(cut: Cutter, area: TextArea) -> float:
    """Centre column of the English text in the area (the box centre when there is none)."""
    img = cut.content.image(area.asset, "en")
    frame = cut.frame(area.asset, area.colour_box, area.langs)
    px = frame.text(img, area_bg(cut, area))
    if area.clear == "ink":
        px = ink_pixels(px)
    if area.clear == "inks":
        px = {p: c for p, c in px.items() if c in area.inks}
    if not px:
        return (area.box[0] + area.box[2]) / 2
    xs = [x for x, _ in px]
    return (min(xs) + max(xs) + 1) / 2


def colour_fn(cut: Cutter, area: TextArea, letter: Letter, bg: list[Colour], ink: list[Colour]):
    f = _colour_fn(cut, area, letter, bg, ink)
    if not area.remap:
        return f
    swap = dict(area.remap)
    return lambda c, y: swap.get(f(c, y), f(c, y))


def _colour_fn(cut: Cutter, area: TextArea, letter: Letter, bg: list[Colour], ink: list[Colour]):
    if letter.src is None or area.recolour is None:
        return lambda c, y: c
    src = letter.src
    src_px = cut.pixels(src)
    src_ink = palette(src_px)
    if area.recolour == "rank":
        if src_ink[:1] == ink[:1]:
            return lambda c, y: c
        f = rank_map(src_ink, ink)
        return lambda c, y: f(c)
    if area.recolour == "blend":
        sbg = cut.bg(src)

        def g(c, y):
            sy = src.base + y - src.box[1]
            ty = area.base + y - area.box[1]
            sb = sbg[max(0, min(sy, len(sbg) - 1))]
            tb = bg[max(0, min(ty, len(bg) - 1))]
            if sb == tb and src_ink[0] == ink[0]:
                return c
            return blend(c, sb, src_ink[0], tb, ink[0])
        return g
    raise ValueError(area.recolour)


def clear(cut: Cutter, area: TextArea, img: Image.Image, dx: int = 0, dy: int = 0) -> None:
    x0, y0, x1, y1 = area.box
    en = cut.content.image(area.asset, "en")
    bg = area_bg(cut, area)
    pix = img.load()
    if area.clear == "plate":  # a flat plate holding only the text: every pixel to the plate colour
        plate = row_bg(en, area.colour_box)[0]
        keep = cut.frame(area.asset, area.box, SRC_LANGS).uni if area.keep_frame else {}
        for y in range(y0, y1):
            for x in range(x0, x1):
                if (x, y) not in keep:
                    pix[x + dx, y + dy] = plate
        return
    if area.clear == "box":
        frame = cut.frame(area.asset, area.box, area.langs)
        leader = area.leader[0] if area.leader else None
        kept = [p for p, c in frame.uni.items() if not near(c, bg[p[1] - y0]) and p[1] != leader]
        if kept:
            raise TextureError(f"{area.id}: box {area.box} holds {len(kept)} frame pixels (e.g. {kept[0]}): "
                               f"shrink it or use clear='text'")
        for y in range(y0, y1):
            for x in range(x0, x1):
                pix[x + dx, y + dy] = bg[y - y0]
        return
    if area.plain:
        epx = en.load()
        text = {(x, y): epx[x, y] for y in range(y0, y1) for x in range(x0, x1)}
    else:
        text = cut.frame(area.asset, area.colour_box, area.langs).text(en, bg)
    if area.clear == "inks":  # only the letters' own colours, to the row background (banded: the horizon line)
        text = {p: c for p, c in text.items() if c in area.inks}
        if area.keep_specks:
            text = {(x, y): c for (x, y), c in text.items()
                    if any((x + i, y + j) in text for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j)}
    if area.clear == "ink":
        text = ink_pixels(text)
    for (x, y) in text:
        pix[x + dx, y + dy] = bg[y - y0]


def patches(cut: Cutter, area: TextArea | DrawnArea, word: str | None = None) -> list[tuple[Image.Image, Rect]]:
    """(patch image, target box) for the area and each copy."""
    full = render(cut, area, word)
    return [(full.crop(b), b) for b in area.boxes()]


def dump(content: Content, asset: str, lang: str, box: Rect, langs: tuple[str, ...] = LATIN,
         banded: bool = False) -> str:
    """Text pixels of one variant in a box, with the glyph segmentation, for writing recipes."""
    cut = Cutter(content)
    img = content.image(asset, lang)
    frame = cut.frame(asset, box, langs)
    px = frame.text(img, frame.bg(content.image(asset), banded))
    rel = {(x - box[0], y - box[1]): c for (x, y), c in px.items()}
    gs = segment(rel) if rel else []
    pal = {c: i for i, c in enumerate(palette(px, 30))}
    marks = "123456789abcdefghijklmnopqrstu"
    lines = [f"{asset}.{lang} {box}: {len(gs)} glyphs, widths {[g.w for g in gs]}",
             "     " + "".join(str((box[0] + x) // 10 % 10) for x in range(box[2] - box[0])),
             "     " + "".join(str((box[0] + x) % 10) for x in range(box[2] - box[0]))]
    for y in range(box[3] - box[1]):
        lines.append(f"{box[1] + y:4d} " + "".join(
            marks[pal[rel[(x, y)]]] if (x, y) in rel else "." for x in range(box[2] - box[0])))
    lines.append("palette: " + ", ".join(f"{marks[i]}={c}" for c, i in pal.items()))
    return "\n".join(lines)


if __name__ == "__main__":  # python tools/image_text.py CONTENT ASSET LANG x0,y0,x1,y1 [LANGS]
    import sys
    c = Content(Path(sys.argv[1]).expanduser())
    b = tuple(int(v) for v in sys.argv[4].split(","))
    langs = tuple(sys.argv[5].split(",")) if len(sys.argv) > 5 and sys.argv[5] else LATIN
    print(dump(c, sys.argv[2], sys.argv[3], b, langs, banded=len(sys.argv) > 6))
