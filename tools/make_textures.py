"""Generate the Estonian button textures by cutting letters out of the vanilla language variants.

Usage (from the repo root):
    uv run python tools/make_textures.py [--content CONTENT_UNPACKED] [--out src/sdvet/pack_assets] [--db STRINGS_DB]
    uv run python tools/make_textures.py --dump de-DE      # print the glyph segmentation of one variant

Needs the fully unpacked game content (StardewXnbHack output, PNG files). Writes:

- ``LanguageButton.png`` (174x78): the "EESTI" button for the language menu, normal state on top, hover below;
- ``TitleButtons.png`` (same size as vanilla ``Minigames/TitleButtons.png``): the vanilla sheet with only the
  New/Load/Co-op/Exit/Back text replaced, every other pixel identical;
- the official-variant copies (``VARIANT_PATCHES``), the text areas of ``tools/image_areas*.py`` (``Text_<id>.png``)
  and the E2 renders the owner picked (``tools/image_picks.py``, ``Pick_<region>.png``), each drawn on its clean base.

How it works: every vanilla variant draws the same button frame and only the text differs. For each button
rectangle the pixels that are identical in ALL variants are frame/background ("unanimous"); every other pixel
that is not the button's background colour belongs to the text of that variant. Text pixels are cut into glyphs
at empty columns, glyphs (with their own anti-aliasing, taken from the same normal/hover state) are laid out
left to right and centred, and the English text pixels are reset to the background colour first.

A run is atomic (``write_all``): it renders into ``.pack_assets.staging`` next to ``--out`` and replaces ``--out`` only
when every piece matches its approved fingerprint (the committed file, plus the master DB's approvals with
``--db``). On a difference ``--out`` stays as it was and the rebuild stays in the staging folder, where the Images
tab shows it next to the approved image with "Approve this rebuild"; approving stores the fingerprint in the DB and
the next run (with ``--db``) passes.

``--keep-approved`` builds a pack of approved images only while rebuilds wait for review: a piece whose rebuild
differs keeps the approved pixels already in ``--out`` (when they still match their approved fingerprint), a piece
with no approved version is left out (the game shows its English), and the rebuild stays staged for the Images tab.
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops

from sdvet import paths

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "src" / "sdvet" / "pack_assets"

TITLE_VARIANTS = ["", "de-DE", "fr-FR", "es-ES", "pt-BR", "it-IT", "hu-HU", "tr-TR", "ru-RU", "ja-JP", "ko-KR", "zh-CN"]
NON_LATIN = {"ru-RU", "ja-JP", "ko-KR", "zh-CN"}

# Title buttons: normal state at y=195, hover state 58 px lower; the text band sits above the icons.
TITLE_TEXT = {i: (i * 74 + 7, 197, i * 74 + 65, 222) for i in range(4)}
TITLE_HOVER_DY = 58
BACK_TEXT = (303, 259, 348, 274)
BACK_HOVER_DY = 27
# "Developed by" line of the ConcernedApe splash: plain version on the left, bold one 112 px to the right.
DEV_TEXT = (176, 315, 282, 333)
DEV_BOLD_DX = 112
DEV_NAME_Y = (340, 360)

# LanguageButtons.png: 2 columns x 14 rows of 174x39 buttons, (normal, hover) pairs per language.
LB_W, LB_H = 174, 39
LANG_BUTTONS = {  # name -> (column, row of the normal state)
    "English": (0, 0), "Espanol": (0, 2), "Portugues": (0, 4), "Russian": (0, 6), "Chinese": (0, 8),
    "Japanese": (0, 10), "Deutsch": (0, 12),
    "Francais": (1, 0), "Korean": (1, 2), "Turkce": (1, 4), "Italiano": (1, 6), "Magyar": (1, 8),
}


class TextureError(ValueError):
    pass


Rect = tuple[int, int, int, int]


def shift(rect: Rect, dy: int) -> Rect:
    return (rect[0], rect[1] + dy, rect[2], rect[3] + dy)


class Slot:
    """One button text area shared by several images/positions: knows the frame and the background."""

    def __init__(self, sources: list[tuple[Image.Image, Rect]], banded: bool = False):
        self.w = sources[0][1][2] - sources[0][1][0]
        self.h = sources[0][1][3] - sources[0][1][1]
        grids = []
        for img, (x0, y0, x1, y1) in sources:
            if (x1 - x0, y1 - y0) != (self.w, self.h):
                raise TextureError("slot rectangles differ in size")
            px = img.load()
            grids.append([[px[x0 + x, y0 + y] for x in range(self.w)] for y in range(self.h)])
        self.bg = Counter(c for g in grids for row in g for c in row).most_common(1)[0][0]
        # per-row background for ``banded`` slots (the splash panel is made of horizontal colour bands); buttons
        # have one flat background (their edge rows are mostly frame, so a per-row mode would pick the frame)
        self.bg_row = ([Counter(c for g in grids for c in g[y]).most_common(1)[0][0] for y in range(self.h)]
                       if banded else [self.bg] * self.h)
        self.uni = [[grids[0][y][x] if all(g[y][x] == grids[0][y][x] for g in grids) else None
                     for x in range(self.w)] for y in range(self.h)]

    def text(self, img: Image.Image, rect: Rect) -> dict[tuple[int, int], tuple]:
        px = img.load()
        out = {}
        for y in range(self.h):
            for x in range(self.w):
                c = px[rect[0] + x, rect[1] + y]
                if self.uni[y][x] is None and not self.is_bg(c, y):
                    out[(x, y)] = c
        return out

    def is_bg(self, c: tuple, y: int | None = None) -> bool:
        # some variants use a background one step off (e.g. 255,255,191 vs 255,255,192)
        bgs = {self.bg} if y is None else {self.bg, self.bg_row[y]}
        return any(max(abs(a - b) for a, b in zip(c, bg)) <= 4 for bg in bgs)

    def clear(self, img: Image.Image, rect: Rect, blank: dict | None = None) -> None:
        """Reset every non-frame pixel to the row's background (or to ``blank[(x, y)]`` where given)."""
        px = img.load()
        for y in range(self.h):
            for x in range(self.w):
                u = self.uni[y][x]
                if u is None or (self.text_like and self.text_like(u)):
                    px[rect[0] + x, rect[1] + y] = (blank or {}).get((x, y), self.bg_row[y])

    # optional predicate: unanimous pixels that are nevertheless text (every variant happens to draw a letter
    # pixel there) and must be cleared too
    text_like = None

    def blank_from(self, donor: Image.Image, rect: Rect, text_rows: tuple[int, int]) -> dict:
        """Blank button taken from a donor variant whose text stays inside ``text_rows``: its non-frame
        pixels outside those rows (e.g. a bevel that differs per variant) are kept, the rest is background."""
        px = donor.load()
        return {(x, y): px[rect[0] + x, rect[1] + y]
                for y in range(self.h) for x in range(self.w)
                if self.uni[y][x] is None and not text_rows[0] <= y < text_rows[1]}

    strict = True  # False: letters may cover unanimous non-background pixels (e.g. sparkles on the splash)

    def free(self, x: int, y: int) -> bool:
        if not (0 <= x < self.w and 0 <= y < self.h):
            return False
        return not self.strict or self.uni[y][x] is None or self.is_bg(self.uni[y][x], y)


class Glyph:
    """Pixels relative to (left edge, slot top). ``body`` = (top, bottom) rows of the letter without accents."""

    def __init__(self, px: dict[tuple[int, int], tuple], body: tuple[int, int] | None = None):
        if not px:
            raise TextureError("empty glyph")
        x0 = min(x for x, _ in px)
        self.px = {(x - x0, y): c for (x, y), c in px.items()}
        self.w = max(x for x, _ in self.px) + 1
        self.body = body or (self.top, self.bottom)

    @property
    def top(self) -> int:
        return min(y for _, y in self.px)

    @property
    def bottom(self) -> int:
        return max(y for _, y in self.px)

    def split_accent(self) -> tuple["Glyph", "Glyph", int]:
        """(accent above the letter, letter body, empty rows between them)."""
        rows = sorted({y for _, y in self.px})
        for a, b in zip(rows, rows[1:]):
            if b - a > 1:
                acc = Glyph({p: c for p, c in self.px.items() if p[1] <= a})
                body = Glyph({p: c for p, c in self.px.items() if p[1] >= b})
                return acc, body, b - a - 1
        raise TextureError("glyph has no separate accent")

    def with_accent(self, accent: "Glyph", gap: int) -> "Glyph":
        dx = (self.w - accent.w + 1) // 2
        dy = self.top - gap - 1 - accent.bottom
        px = dict(self.px)
        for (x, y), c in accent.px.items():
            px[(x + dx, y + dy)] = c
        return Glyph(px, self.body)

    def moved(self, dy: int) -> "Glyph":
        return Glyph({(x, y + dy): c for (x, y), c in self.px.items()}, (self.body[0] + dy, self.body[1] + dy))

    def centred(self, row: float) -> "Glyph":
        """Move vertically so the letter body is centred on ``row``."""
        return self.moved(round(row - (self.body[0] + self.body[1]) / 2))


def segment(px: dict[tuple[int, int], tuple], splits: tuple[int, ...] = ()) -> list[Glyph]:
    """Cut text pixels into glyphs at empty columns (and at the given extra x positions)."""
    cols = sorted({x for x, _ in px})
    groups, cur = [], []
    for x in cols:
        if cur and (x != cur[-1] + 1 or x in splits):
            groups.append(cur)
            cur = []
        cur.append(x)
    if cur:
        groups.append(cur)
    return [Glyph({p: c for p, c in px.items() if p[0] in set(g)}) for g in groups]


def layout(glyphs: list[Glyph], spacing: int, kern: bool = True) -> tuple[list[int], int]:
    """Left x of every glyph. With ``kern`` each glyph moves left until some row (with one row of tolerance
    above/below) is ``spacing`` empty pixels away from what is already placed; without it glyph boxes are
    ``spacing`` apart. Returns (xs, width)."""
    right: dict[int, int] = {}  # row -> rightmost placed pixel
    xs, x = [], 0
    for g in glyphs:
        if right and not kern:
            x = max(right.values()) + spacing + 1
        elif right:
            left = {}
            for (gx, gy), _ in g.px.items():
                left[gy] = min(left.get(gy, gx), gx)
            need = -10**6
            for gy, lx in left.items():
                for r in (gy - 1, gy, gy + 1):
                    if r in right:
                        need = max(need, right[r] + spacing + 1 - lx)
            x = need if need > -10**6 else max(right.values()) + spacing + 1
            # never tuck a glyph completely under the previous one
            x = max(x, xs[-1] + (glyphs[len(xs) - 1].w + 1) // 2)
        xs.append(x)
        for (gx, gy), _ in g.px.items():
            right[gy] = max(right.get(gy, -10**6), x + gx)
    width = max(right.values()) + 1 - min(xs)
    return xs, width


def compose(img: Image.Image, slot: Slot, rect: Rect, glyphs: list[Glyph], spacing: int = 2,
            center: float | None = None, kern: bool = True, blank: dict | None = None, clear: bool = True) -> None:
    """Lay the glyphs out centred in the slot. ``clear``: reset the slot's English text first (False: ``img`` is a
    clean base whose text is already gone, tools/image_clean_inpack.py)."""
    xs, total = layout(glyphs, spacing, kern)
    if center is None:
        center = slot.w / 2
    x0 = round(center - total / 2)
    for g, gx0 in zip(glyphs, xs):
        for (gx, gy) in g.px:
            if not slot.free(x0 + gx0 + gx, gy):
                raise TextureError(f"text does not fit: pixel ({x0 + gx0 + gx},{gy}) of a {total}px word in {slot.w}px")
    if clear:
        slot.clear(img, rect, blank)
    pix = img.load()
    for g, gx0 in zip(glyphs, xs):
        for (gx, gy), c in g.px.items():
            pix[rect[0] + x0 + gx0 + gx, rect[1] + gy] = c


# --- title buttons -------------------------------------------------------------------------------------


def load_title_variants(content: Path) -> dict[str, Image.Image]:
    out = {}
    for v in TITLE_VARIANTS:
        name = "TitleButtons" + (f".{v}" if v else "") + ".png"
        out[v or "en"] = Image.open(content / "Minigames" / name).convert("RGBA")
    return out


class TitleSource:
    def __init__(self, variants: dict[str, Image.Image]):
        self.variants = variants
        self.slots = {}
        for key, rect, dy in [*((i, r, TITLE_HOVER_DY) for i, r in TITLE_TEXT.items()), ("back", BACK_TEXT, BACK_HOVER_DY)]:
            # the CJK/Cyrillic Back buttons have a different bevel, so only Latin variants define its frame
            group = [im for v, im in variants.items() if key != "back" or v not in NON_LATIN]
            for hover in (False, True):
                r = shift(rect, dy if hover else 0)
                self.slots[(key, hover)] = (Slot([(im, r) for im in group]), r)
        group = [im for v, im in variants.items() if v not in NON_LATIN]
        for bold in (False, True):
            r = DEV_TEXT if not bold else (DEV_TEXT[0] + DEV_BOLD_DX, DEV_TEXT[1], DEV_TEXT[2] + DEV_BOLD_DX, DEV_TEXT[3])
            slot = Slot([(im, r) for im in group], banded=True)
            slot.strict = False
            slot.text_like = lambda c: min(c[:3]) >= 240  # the splash text is white; sparkles are pale blue
            self.slots[("dev", bold)] = (slot, r)
            # the "ConcernedApe" line below is the same in every variant: its letters are cut by colour
            n = (r[0], DEV_NAME_Y[0], r[2], DEV_NAME_Y[1])
            self.slots[("name", bold)] = (slot, n)

    def cut_name(self, x0: int, x1: int, bold: bool, threshold: int = 60) -> Glyph:
        """Letter of the "ConcernedApe" line between columns x0..x1, positioned for the "Developed by" slot:
        pixels clearly brighter than their row's background."""
        slot, rect = self.slots[("dev", bold)]
        _, n = self.slots[("name", bold)]
        px = self.variants["en"].load()
        out = {}
        for y in range(4, 17):  # letter rows of the name line (skips the sparkles and the underline)
            row = [px[n[0] + x, n[1] + y] for x in range(n[2] - n[0])]
            bg = Counter(row).most_common(1)[0][0]
            for x in range(x0, x1):
                c = row[x]
                if sum(c[:3]) - sum(bg[:3]) > threshold:
                    out[(x, y)] = c
        return Glyph(out)

    def glyphs(self, lang: str, button, hover: bool, splits: tuple[int, ...] = ()) -> list[Glyph]:
        slot, rect = self.slots[(button, hover)]
        return segment(slot.text(self.variants[lang], rect), splits)

    def cut(self, lang: str, button, x0: int, x1: int, hover: bool, y0: int = 0, y1: int = 999) -> Glyph:
        """The text pixels of a variant's button in slot columns x0..x1 and rows y0..y1 (ends exclusive).
        Normal and hover text sit at the same place in every vanilla variant."""
        slot, rect = self.slots[(button, hover)]
        return Glyph({p: c for p, c in slot.text(self.variants[lang], rect).items()
                      if x0 <= p[0] < x1 and y0 <= p[1] < y1})


# Glyph recipes: letter -> (variant, button, first column, end column[, first row, end row]) in slot
# coordinates (see --dump).
# LARGE = the New/Load/Co-op/Exit font, SMALL = the Back button font.
LARGE = {
    "U": ("de-DE", 0, 38, 54),     # NEU
    "S": ("es-ES", 3, 4, 15),      # SALIR
    "A": ("es-ES", 3, 15, 27),     # SALIR's A: narrow, and short enough to take the umlaut of Ä
    "I": ("es-ES", 3, 36, 41),     # SALIR's I: plain (EXIT's serif I is too wide for LAADI)
    "L": ("en", 1, 1, 12),         # LOAD
    "D": ("en", 1, 41, 57),
    "K": ("de-DE", 2, 6, 18),      # KOOP
    "O": ("de-DE", 2, 18, 29),
    "V": ("it-IT", 0, 34, 44),     # NUOVO
    "J": ("hu-HU", 0, 27, 43),     # ÚJ
    "Ü": ("tr-TR", 1, 13, 22),     # YÜKLE
}
SMALL = {  # rows limited to 1..13: the bevel below the text differs per variant
    "T": ("pt-BR", "back", 22, 28, 1, 14),  # VOLTAR
    "A": ("pt-BR", "back", 28, 34, 1, 14),
    "G": ("tr-TR", "back", 4, 14, 1, 14),   # GERİ
    "S": ("hu-HU", "back", 12, 19, 1, 14),  # VISSZA
    "I": ("it-IT", "back", 1, 3, 1, 14),    # INDIETRO
}
CENTRE_ROW = {"large": 12, "small": 7}  # rows of the slot the letter bodies are centred on

TITLE_LABELS = {0: "UUS", 1: "LAADI", 2: "KOOS", 3: "VÄLJU", "back": "TAGASI"}

# Splash "Developed by" -> "Arendanud" (ConcernedApe). Lower-case letters sit on a baseline, so they are
# bottom-aligned instead of centred. (variant or "name", plain x0, x1, bold x0, x1); "u" is an "n" turned
# 180 degrees (no variant has a u); "A" comes from the "ConcernedApe" line.
DEV_LABEL = "Arendanud"
DEV = {
    "A": ("name", 72, 79, 71, 78),
    "r": ("es-ES", 33, 37, 32, 36),     # Desarrollado
    "e": ("es-ES", 15, 20, 14, 19),
    "a": ("es-ES", 26, 32, 25, 31),
    "d": ("es-ES", 62, 68, 61, 67),
    "n": ("pt-BR", 33, 38, 32, 37),     # Desenvolvido
}
DEV_ROWS = (3, 16)                      # rows of the "Developed by" slot holding letters (no descenders used)
DEV_BASELINE = {False: 13, True: 14}    # bottom row of the letters: plain / bold
DEV_CENTRE_X = 50

# The Back button's bevel around the text differs between variants (and English text touches it), so its
# blank comes from a donor whose text keeps clear of the bevel: (variant, first text row, end text row).
BLANK_DONOR = {"back": ("pt-BR", 2, 12)}


def letter(src: TitleSource, table: dict, ch: str, hover: bool) -> Glyph:
    if ch == "Ä":
        acc, _, gap = letter(src, table, "Ü", hover).split_accent()
        return letter(src, table, "A", hover).with_accent(acc, gap)
    if ch not in table:
        raise TextureError(f"no glyph for {ch!r}")
    return src.cut(*table[ch][:4], hover, *table[ch][4:])


def clean_sheet(content: Path, asset: str) -> Image.Image:
    """The clean base of ``asset`` (tools/image_clean.py: every clean recipe of it applied to the English sheet)."""
    import image_clean
    import image_text

    return image_clean.clean_sheet(image_text.Content(content), asset)


def make_title_buttons(content: Path, labels: dict = TITLE_LABELS, on_clean: bool = True) -> Image.Image:
    """The title sheet with the Estonian labels, drawn on its clean base (``on_clean``; issue #81: the English
    labels are removed by the clean recipes of tools/image_clean_inpack.py) or on the English sheet, clearing each
    label first (how the clean base itself is made)."""
    src = TitleSource(load_title_variants(content))
    out = clean_sheet(content, "Minigames/TitleButtons") if on_clean else src.variants["en"].copy()
    for button, word in labels.items():
        table, row = (SMALL, CENTRE_ROW["small"]) if button == "back" else (LARGE, CENTRE_ROW["large"])
        for hover in (False, True):
            slot, rect = src.slots[(button, hover)]
            glyphs = [letter(src, table, ch, hover).centred(row) for ch in word]
            blank = None
            if button in BLANK_DONOR:
                donor, r0, r1 = BLANK_DONOR[button]
                blank = slot.blank_from(src.variants[donor], rect, (r0, r1))
            # the thin Back font reads better without kerning
            fit_compose(out, slot, rect, glyphs, kern=button != "back", blank=blank, clear=not on_clean)
    if DEV_LABEL:
        for bold in (False, True):
            slot, rect = src.slots[("dev", bold)]
            glyphs = [dev_letter(src, ch, bold) for ch in DEV_LABEL]
            compose(out, slot, rect, glyphs, spacing=1, center=DEV_CENTRE_X, kern=False, clear=not on_clean)
    return out


def dev_letter(src: TitleSource, ch: str, bold: bool) -> Glyph:
    key = "n" if ch == "u" else ch
    lang, *xs = DEV[key]
    x0, x1 = xs[2:] if bold else xs[:2]
    if lang == "name":
        g = src.cut_name(x0, x1, bold)
    else:
        g = src.cut(lang, "dev", x0, x1, bold, *DEV_ROWS)
    if ch == "u":
        g = Glyph({(g.w - 1 - x, -y): c for (x, y), c in g.px.items()})
    return g.moved(DEV_BASELINE[bold] - g.bottom)


def fit_compose(img: Image.Image, slot: Slot, rect: Rect, glyphs: list[Glyph], kern: bool = True,
                blank: dict | None = None, clear: bool = True) -> int:
    """Compose with the widest letter spacing (2, 1, 0) that fits; returns the spacing used."""
    for spacing in (2, 1, 0):
        try:
            compose(img, slot, rect, glyphs, spacing, kern=kern, blank=blank, clear=clear)
            return spacing
        except TextureError as e:
            err = e
    raise err


# --- language button -----------------------------------------------------------------------------------


LB_TEXT = (17, 5, 157, 34)  # text area inside one button, centred (the frame edges are left alone)


def _lb_rect(name: str, hover: bool, inner: bool = True) -> Rect:
    col, row = LANG_BUTTONS[name]
    x, y = col * LB_W, (row + hover) * LB_H
    if not inner:
        return (x, y, x + LB_W, y + LB_H)
    return (x + LB_TEXT[0], y + LB_TEXT[1], x + LB_TEXT[2], y + LB_TEXT[3])


def _lb_sheet(content: Path) -> Image.Image:
    sheet = Image.open(content / "LooseSprites" / "LanguageButtons.png").convert("RGBA")
    if sheet.size != (2 * LB_W, 14 * LB_H):
        raise TextureError(f"unexpected LanguageButtons size {sheet.size}")
    return sheet


# "EESTI": letters as (language button, first column, end column) in text-area coordinates (see --dump-lang).
LB_LETTERS = {"E": ("English", 18, 35), "S": ("English", 93, 105), "T": ("Turkce", 21, 37), "I": ("English", 80, 93)}
LB_LABEL = "EESTI"
LB_CENTRE_ROW = 14


def make_language_button(content: Path) -> Image.Image:
    sheet = _lb_sheet(content)
    out = Image.new("RGBA", (LB_W, 2 * LB_H))
    for hover in (False, True):
        slot = Slot([(sheet, _lb_rect(n, hover)) for n in LANG_BUTTONS])
        glyphs = []
        for ch in LB_LABEL:
            name, x0, x1 = LB_LETTERS[ch]
            px = slot.text(sheet, _lb_rect(name, hover))
            glyphs.append(Glyph({p: c for p, c in px.items() if x0 <= p[0] < x1}).centred(LB_CENTRE_ROW))
        base = sheet.crop(_lb_rect("English", hover, inner=False))
        compose(base, slot, LB_TEXT, glyphs, spacing=2)
        out.paste(base, (0, hover * LB_H))
    return out


def dump_lang(content: Path, names: list[str]) -> None:
    sheet = _lb_sheet(content)
    slot = Slot([(sheet, _lb_rect(n, False)) for n in LANG_BUTTONS])
    for name in names:
        tp = slot.text(sheet, _lb_rect(name, False))
        print(name)
        print("    " + "".join(str(x // 100) for x in range(slot.w)))
        print("    " + "".join(str(x // 10 % 10) for x in range(slot.w)))
        print("    " + "".join(str(x % 10) for x in range(slot.w)))
        for y in range(slot.h):
            print(f"{y:3d} " + "".join("#" if (x, y) in tp else ("." if slot.uni[y][x] is None else "-")
                                      for x in range(slot.w)))


# --- regions copied from a vanilla variant whose wording already suits Estonian ----------------------------

# (output file, asset, variant, search window): the patch is the part of the window where the variant differs
# from English, applied with EditImage onto the same area.
VARIANT_PATCHES = [
    # intro road sign: "STARDEW VALLEY 0.5 mi." -> "STARDEW VALLEY 0,8 km" (es-ES keeps the name, uses km)
    ("IntroSign.png", "Minigames/Intro", "es-ES", (40, 170, 120, 225)),
    # event Skip button: "SKIP>" -> the wordless ">>>" button of de-DE
    ("CursorsSkip.png", "LooseSprites/Cursors", "de-DE", (190, 400, 240, 430)),
    # letter "NEW" marker -> the wordless "!" of fr-FR (it-IT has the same)
    ("CursorsMailNew.png", "LooseSprites/Cursors", "fr-FR", (139, 436, 163, 451)),
]


def variant_area(content: Path, asset: str, variant: str, window: Rect) -> Rect:
    """The part of ``window`` where the variant differs from English."""
    en = Image.open(content / f"{asset}.png").convert("RGBA")
    va = Image.open(content / f"{asset}.{variant}.png").convert("RGBA")
    box = ImageChops.difference(en.crop(window), va.crop(window)).getbbox(alpha_only=False)
    if box is None:
        raise TextureError(f"{asset}.{variant} does not differ from English in {window}")
    return (window[0] + box[0], window[1] + box[1], window[0] + box[2], window[1] + box[3])


def variant_patch(content: Path, asset: str, variant: str, window: Rect,
                  on_clean: bool = True) -> tuple[Image.Image, Rect]:
    """(patch, area): the variant's art over the clean base of the area (``on_clean``, issue #81), every pixel of
    the variant that differs from the base. The variant replaces the whole area, so the patch is its crop either
    way; the clean base is what a later Estonian text would be drawn on."""
    area = variant_area(content, asset, variant, window)
    va = Image.open(content / f"{asset}.{variant}.png").convert("RGBA").crop(area)
    if not on_clean:
        return va, area
    out = clean_sheet(content, asset).crop(area)
    opx, vpx = out.load(), va.load()
    for y in range(out.height):
        for x in range(out.width):
            if opx[x, y] != vpx[x, y]:
                opx[x, y] = vpx[x, y]
    return out, area


def dump(content: Path, lang: str, buttons: list[str]) -> None:
    src = TitleSource(load_title_variants(content))
    for b in buttons or ["0", "1", "2", "3", "back"]:
        bold = b.endswith("+")  # "dev+" = the bold/hover state
        b = b.rstrip("+")
        button = b if b in ("back", "dev") else int(b)
        slot, rect = src.slots[(button, bold)]
        tp = slot.text(src.variants[lang], rect)
        print(f"{lang} {button}:")
        print("    " + "".join(str(x // 10) for x in range(slot.w)))
        print("    " + "".join(str(x % 10) for x in range(slot.w)))
        for y in range(slot.h):
            print(f"{y:3d} " + "".join("#" if (x, y) in tp else ("." if slot.uni[y][x] is None else "-")
                                      for x in range(slot.w)))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--content", type=Path, help=f"unpacked game content (default: ${paths.ENV} or ~/sdvet/content-unpacked, ...)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--dump", metavar="VARIANT", help="print the text pixels of a TitleButtons variant (en, de-DE, ...)")
    ap.add_argument("buttons", nargs="*", help="with --dump: buttons to print (0-3, back)")
    ap.add_argument("--allow-changed", action="store_true",
                    help="write the textures even when an area differs from its approved fingerprint "
                         "(local testing only: sdvet.build and releases refuse them)")
    ap.add_argument("--keep-approved", action="store_true",
                    help="install anyway, but ship only approved pixels: a piece whose rebuild differs keeps the "
                         "approved version already in --out (or is left out when there is none); the rebuild "
                         "stays staged for the Images tab")
    ap.add_argument("--dump-lang", action="store_true", help="print the text pixels of LanguageButtons (names as args)")
    ap.add_argument("--db", type=Path, help="master DB: its approved fingerprints (the Images tab's) count too, the "
                                            "newer approval of a piece winning over the committed file; its picks "
                                            "(table image_picks) replace the committed image-picks.json")
    a = ap.parse_args(argv)
    a.content = paths.game_content(a.content)
    if a.dump_lang:
        dump_lang(a.content, a.buttons or ["English", "Turkce"])
        return
    if a.dump:
        dump(a.content, a.dump, a.buttons)
        return
    try:
        picks = None
        if a.db is not None:  # the DB's picks (newer than the committed file), with its approved fingerprints
            import image_picks

            picks = image_picks.load(a.db)
        write_all(a.content, a.out, a.allow_changed, approved_fingerprints(a.db), keep_approved=a.keep_approved,
                  picks=picks)
    except Exception as e:
        # the recipe modules import ``make_textures`` again (this file runs as __main__): their TextureError is
        # that module's class, so match it by name
        if type(e).__name__ != "TextureError":
            raise
        raise SystemExit(f"error: {e}")


def write_text_areas(content: Path, out: Path, areas: list | None = None) -> list[dict]:
    """The small text areas of tools/image_areas.py (letters cut from the official variants, see
    tools/image_text.py): one PNG per area, one EditImage entry per copy of it. Areas waiting for an owner choice
    are not shipped."""
    import image_areas
    import image_text

    cut = image_text.Cutter(image_text.Content(content))
    entries = []
    for area in image_areas.AREAS if areas is None else areas:
        if area.owner:
            print(f"skipped {area.id}: needs owner choice {list(area.owner)}")
            continue
        name = f"Text_{area.id}.png"
        for i, (img, box) in enumerate(image_text.patches(cut, area)):
            if i == 0:
                img.save(out / name)
                print(f"wrote {out / name} {img.size}")
            entries.append({"file": name, "target": area.asset, "action": "EditImage",
                            "area": [box[0], box[1], box[2] - box[0], box[3] - box[1]], "size": list(img.size)})
    return entries


def write_picks(content: Path, out: Path, picks: dict | None = None) -> list[dict]:
    """The E2 renders the owner picked in the Images tab (``picks``, default tools/image_picks.py ``PICKS``: the
    committed data/translations/image-picks.json), each drawn on its clean base from its E2 recipe: one PNG and one
    EditImage entry per box."""
    import image_picks

    return image_picks.write_picks(content, out, picks)


def staging_dir(out: Path) -> Path:
    """Where a rebuild is made before it replaces ``out``: ``.<out name>.staging`` next to it (the Images tab shows a
    rebuild left there, sdvet.review.images)."""
    return out.parent / f".{out.name}.staging"


def write_all(content: Path, out: Path, allow_changed: bool = False, approved: dict | None = None,
              staging: Path | None = None, keep_approved: bool = False, picks: dict | None = None) -> list[dict]:
    """Write every texture plus ``textures.json`` (read by sdvet.build) and return its entries:
    ``{"file", "target", "action": "Load"|"EditImage", "area": [x, y, w, h] | None, "size": [w, h]}``.
    ``target`` None = the custom language button (its asset name is chosen by the build).

    Atomic: everything is rendered into ``staging`` (default ``staging_dir(out)``) and checked against the approved
    fingerprints (``approved``, default the committed file); only when they all match (or ``allow_changed``) does it
    replace the textures in ``out``. On a difference ``out`` is left exactly as it was and the rebuild stays in
    ``staging`` with its ``fingerprints.json``, so the Images tab can show it for approval.

    ``keep_approved``: on a difference, install a pack of approved pixels only (``keep_approved_pieces``) and leave
    the rebuild staged for review. ``picks``: the owner's picks to ship (default tools/image_picks.py ``PICKS``, the
    committed file)."""
    staging = staging or staging_dir(out)
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    entries = []

    def save(img: Image.Image, name: str, target: str | None, action: str, area: Rect | None = None):
        img.save(staging / name)
        entries.append({"file": name, "target": target, "action": action,
                        "area": None if area is None else [area[0], area[1], area[2] - area[0], area[3] - area[1]],
                        "size": list(img.size)})
        print(f"rendered {name} {img.size}")

    save(make_language_button(content), "LanguageButton.png", None, "Load")
    save(make_title_buttons(content), "TitleButtons.png", "Minigames/TitleButtons", "Load")
    for name, asset, variant, window in VARIANT_PATCHES:
        img, area = variant_patch(content, asset, variant, window)
        save(img, name, asset, "EditImage", area)
    entries += write_text_areas(content, staging)
    entries += write_picks(content, staging, picks)
    (staging / "textures.json").write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
    try:
        check_fingerprints(content, staging, entries, allow_changed, approved)
    except TextureError as e:
        if keep_approved:
            return keep_approved_pieces(content, staging, out, entries, approved)
        raise TextureError(f"{e}\n{out} is unchanged; the rebuild is kept in {staging} (the Images tab shows it next "
                           "to the approved image: approve it there, then run this again)") from e
    install(staging, out)
    return entries


def keep_approved_pieces(content: Path, staging: Path, out: Path, entries: list[dict],
                         approved: dict | None = None) -> list[dict]:
    """Install a pack of approved pixels only, from a rebuild in ``staging`` that differs from the approvals: every
    differing piece takes the approved pixels of the pack already in ``out`` (a whole EditImage file with its entries,
    or the region of a whole-sheet Load pasted into the new sheet) when they still match their approved fingerprint;
    a differing EditImage piece with no approved version is left out (the game shows its English). ``staging`` is
    left as it is (the Images tab offers its pieces for approval); raises when a whole-sheet region cannot be kept."""
    from sdvet import image_fingerprints as fp

    approved = fp.load() if approved is None else approved
    staged = fp.load(staging / fp.BUILT)
    differ = [k for k, r in staged.items() if r.get("status") == "changed"]
    old_entries = json.loads((out / "textures.json").read_text(encoding="utf-8")) \
        if (out / "textures.json").exists() else []
    old = fp.pieces(old_entries, out) if old_entries else {}
    good = {k for k, p in old.items() if approved.get(k, {}).get("fingerprint") == p["fingerprint"]}

    keep = staging.parent / f".{out.name}.keep"
    if keep.exists():
        shutil.rmtree(keep)
    shutil.copytree(staging, keep)
    entries = [dict(t) for t in entries]
    by_file = {t["file"]: t for t in entries}
    kept, dropped, problems = [], [], []
    for k in differ:
        file = staged[k]["file"]
        t = by_file.get(file)
        if t is None:  # its file was already swapped or dropped for another piece
            continue
        whole_sheet = t.get("action") == "Load" and t.get("target") is not None
        if whole_sheet:
            if k not in good:
                problems.append(f"{k}: on the whole sheet {file}, with no approved pixels in {out} to keep")
                continue
            x, y, w, h = old[k]["area"]
            sheet = Image.open(keep / file).convert("RGBA")
            sheet.paste(Image.open(out / old[k]["file"]).convert("RGBA").crop((x, y, x + w, y + h)), (x, y))
            sheet.save(keep / file)
            kept.append(k)
            continue
        olds = [o for o in old_entries if o["file"] == file]
        if olds and all(kk in good for kk, p in old.items() if p["file"] == file):
            shutil.copy2(out / file, keep / file)
            entries = [e for e in entries if e["file"] != file] + olds
            kept.append(k)
        else:
            (keep / file).unlink(missing_ok=True)
            entries = [e for e in entries if e["file"] != file]
            dropped.append(k)
        by_file.pop(file)
    if problems:
        shutil.rmtree(keep)
        raise TextureError("cannot keep the approved pixels:\n  " + "\n  ".join(problems)
                           + f"\n{out} is unchanged; the rebuild is kept in {staging}")
    (keep / "textures.json").write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
    try:
        check_fingerprints(content, keep, entries, False, approved)
    except TextureError as e:
        shutil.rmtree(keep)
        raise TextureError(f"the kept pack still differs: {e}\n{out} is unchanged") from e
    install(keep, out)
    print(f"--keep-approved: kept the approved pixels of {len(kept)} piece(s), left out {len(dropped)} with no "
          f"approved version: {', '.join(dropped) or '-'}; the rebuild of them stays in {staging} for review")
    return entries


def install(staging: Path, out: Path) -> None:
    """Replace the textures in ``out`` by the checked rebuild in ``staging`` (nothing of an earlier run stays)."""
    out.mkdir(parents=True, exist_ok=True)
    old = out / "textures.json"
    if old.exists():
        for t in json.loads(old.read_text(encoding="utf-8")):
            (out / t["file"]).unlink(missing_ok=True)
        old.unlink()
    (out / "fingerprints.json").unlink(missing_ok=True)
    for f in sorted(staging.iterdir()):
        if f.name not in ("textures.json", "fingerprints.json"):
            shutil.copy2(f, out / f.name)
    for f in ("fingerprints.json", "textures.json"):  # the index last: a half-installed pack has none
        shutil.copy2(staging / f, out / f)
    shutil.rmtree(staging)
    print(f"installed {len(json.loads((out / 'textures.json').read_text(encoding='utf-8')))} textures in {out}")


def approved_fingerprints(db: Path | None) -> dict:
    """The approved fingerprints: the committed file, merged with the master DB's when ``db`` has any (the Images
    tab stores approvals there; the newer approval of a key wins)."""
    from sdvet import image_fingerprints as fp

    committed = fp.load()
    if db is None or not db.expanduser().is_file():
        return committed
    from sdvet.db import Store

    return fp.merge(committed, fp.db_load(Store(db.expanduser(), readonly=True).db))


def check_fingerprints(content: Path, out: Path, entries: list[dict], allow_changed: bool = False,
                       approved: dict | None = None) -> list:
    """Fingerprint every packaged piece (sdvet.image_fingerprints), write ``fingerprints.json`` and compare with the
    approved fingerprints (default: the committed file): a difference raises (listing the pieces and the likely
    causes) unless ``allow_changed`` (local testing only)."""
    from sdvet import image_fingerprints as fp

    records = fp.built_records(entries, out, content)
    mismatches = fp.compare(records, fp.load() if approved is None else approved, content)
    fp.write_built(out, records, mismatches)
    if mismatches:
        if not allow_changed:
            raise TextureError(fp.report(mismatches))
        print("WARNING (--allow-changed, local testing only): " + fp.report(mismatches))
    else:
        print(f"{len(records)} packaged image areas match their approved fingerprints")
    return mismatches


if __name__ == "__main__":
    main()
