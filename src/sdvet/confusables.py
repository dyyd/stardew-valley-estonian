"""Look-alike letters in the game fonts, and shipped words that can be misread as rude ones (issue #45).

    uv run python -m sdvet.confusables fonts [--content ~/sdvet/content-unpacked] [--glyphs DIR] [--top 25]
                                             [--threshold 0.78] [--write] [--render DIR]
    uv run python -m sdvet.confusables check [--db ~/sdvet/work/strings.db] [--groups ...]

In one of the fonts "a" is an "o" with a one-pixel tail, so the bundle name "Koka pakk" read as "kaka pakk".

**Fonts** (``fonts``): every lower-case letter is compared with every other lower-case letter of the same font, and
upper case with upper case (a-z, õ ä ö ü, and š ž from the pack's Font Smasher glyph bundle when it is there):

- the fonts the text is drawn with: SpriteText (``LooseSprites/font_bold``, ``font_colored``) and the SpriteFonts
  ``SpriteFont1``, ``SmallFont``, ``tinyFont``, read as ``tools/font_audit.py`` reads them. SpriteFont glyphs are
  placed on the line box at their ``Cropping`` offset, so letters keep their height and baseline;
- *ink* is alpha >= 128; in ``font_bold`` only the dark pixels count (the light ones are the drop shadow);
- *size*: pixel-art fonts are drawn at a whole-number scale (SpriteFont1 3x, SmallFont 2x); each font is reduced to
  one pixel per art pixel (the gcd of all run lengths), so scores compare across fonts;
- two letters are compared only when their ink spans the same rows (±1 px): readers tell letters apart by
  ascenders, descenders and accent marks first, so h/n and o/ö are not confusable however similar the rest is;
  a letter and the same letter with an accent mark (o/ö, A/Ä, s/š) are never compared, also where the mark fits
  inside the cap height (SmallFont's Ä); two different marks (õ/ö) are;
- the score is the best intersection-over-union of the two bitmaps, aligned on their centres and shifted ±1 px
  sideways. 1.0 is the same glyph.

``THRESHOLD`` (0.78) was set by looking at the pairs rendered at ×8 (``--render``): in SpriteText the a/o pair the
owner misread scores 0.79; the pairs just above (SmallFont a/c, g/y, tinyFont g/q) still look alike at game size,
the ones below (SmallFont C/O 0.75, n/r 0.71, tinyFont e/o 0.76) are clearly different shapes. ``--write`` stores the
pairs above the threshold, per font, in ``data/confusable_pairs.json`` (letters and scores only, no game art), so the
word check runs without the game files or Pillow.

**Words** (``check``, and the "confusable" kind of ``sdvet.consistency``): ``data/confusable_words.txt`` lists
embarrassing, rude and toilet words with their common forms. For each word of a shipped line, every variant made by
swapping up to ``MAX_SWAPS`` letters for look-alikes of one font is compared with the list, as the whole word and,
for list words marked ``kaka-``, as the first part of a compound ("kokaraamat" -> "kaka…"). A word on the list itself
is not reported. The letter pairs are those of the fonts the line is probably drawn with (``location``: asset/key
heuristics), all fonts when unknown. Nothing is changed: the owner decides.
"""

from __future__ import annotations

import argparse
import json
import math
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAIRS_FILE = ROOT / "data" / "confusable_pairs.json"
WORDS_FILE = ROOT / "data" / "confusable_words.txt"
GLYPH_BUNDLE = Path(__file__).parent / "pack_assets" / "glyphs"
CONTENT = Path("~/sdvet/content-unpacked").expanduser()

LOWER = "abcdefghijklmnopqrstuvwxyzõäöüšž"
UPPER = LOWER.upper()
BUNDLE_CHARS = "šžŠŽ"  # drawn from the glyph bundle (Font Smasher), not the vanilla fonts
THRESHOLD = 0.78
EXTENT_TOLERANCE = 1  # rows the top or bottom of the ink may differ by
SHIFT = 1  # sideways shift tried around the centre alignment
MAX_SWAPS = 2
COMPOUND_REST = 3  # letters that must follow a listed compound head ("kaka-") for it to count

SPRITEFONTS = ("SpriteFont1", "SmallFont", "tinyFont")
SPRITETEXT = ("font_bold", "font_colored")
FONTS = SPRITETEXT + SPRITEFONTS
# Font Smasher asset of each font in the glyph bundle (tools/make_glyphs.py)
BUNDLE_TARGET = {"font_bold": "BoldFont", "font_colored": "BoldFont", "SpriteFont1": "SpriteFont1",
                 "SmallFont": "SmallFont", "tinyFont": "TinyFont"}

Bitmap = frozenset  # of (x, y) ink pixels on the font's line box


# --- glyph bitmaps -------------------------------------------------------------------------------------------


def bitmap(rows: list[str] | str, ink: str = "#") -> Bitmap:
    """A bitmap from text rows ('#' = ink), for tests and debugging."""
    if isinstance(rows, str):
        rows = rows.strip("\n").splitlines()
    return frozenset((x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c in ink)


def _runs(values: list[int]):
    values = sorted(values)
    start = prev = values[0]
    for v in values[1:]:
        if v != prev + 1:
            yield prev - start + 1
            start = v
        prev = v
    yield prev - start + 1


def pixel_scale(glyphs: dict[str, Bitmap]) -> int:
    """The art pixel size of a font: the gcd of the lengths of every horizontal and vertical ink run."""
    g = 0
    for bm in glyphs.values():
        rows, cols = defaultdict(list), defaultdict(list)
        for x, y in bm:
            rows[y].append(x)
            cols[x].append(y)
        for line in (*rows.values(), *cols.values()):
            for n in _runs(line):
                g = math.gcd(g, n)
                if g == 1:
                    return 1
    return g or 1


def downscale(bm: Bitmap, s: int) -> Bitmap:
    return frozenset((x // s, y // s) for x, y in bm) if s > 1 else bm


def normalise(glyphs: dict[str, Bitmap]) -> dict[str, Bitmap]:
    s = pixel_scale(glyphs)
    return {c: downscale(bm, s) for c, bm in glyphs.items()}


def extent(bm: Bitmap) -> tuple[int, int]:
    ys = [y for _, y in bm]
    return min(ys), max(ys)


def same_extent(a: Bitmap, b: Bitmap, tolerance: int = EXTENT_TOLERANCE) -> bool:
    (ta, ba), (tb, bb) = extent(a), extent(b)
    return abs(ta - tb) <= tolerance and abs(ba - bb) <= tolerance


def similarity(a: Bitmap, b: Bitmap, shift: int = SHIFT) -> float:
    """Best intersection-over-union of `a` and `b` with `b` moved sideways onto `a`'s centre (±`shift` px)."""
    if not a or not b:
        return 0.0
    base = round(sum(x for x, _ in a) / len(a) - sum(x for x, _ in b) / len(b))
    best = 0.0
    for dx in range(base - shift, base + shift + 1):
        moved = {(x + dx, y) for x, y in b}
        best = max(best, len(a & moved) / len(a | moved))
    return best


@dataclass(frozen=True)
class Pair:
    a: str
    b: str
    score: float

    def __str__(self) -> str:
        return f"{self.a}/{self.b} {self.score:.2f}"


def base_letter(c: str) -> str:
    return unicodedata.normalize("NFD", c)[0]


def comparable(a: str, b: str) -> bool:
    """A letter and the same letter with an accent mark (o/ö, A/Ä, s/š) are not compared: the mark is what sets
    them apart, and a reader sees it. Two different marks (õ/ö) are compared."""
    return base_letter(a) != base_letter(b) or (a != base_letter(a) and b != base_letter(b))


def score_pairs(glyphs: dict[str, Bitmap]) -> list[Pair]:
    """All same-case pairs of different base letters whose ink spans the same rows, best score first. `glyphs`
    should be ``normalise``d."""
    out = []
    for group in (LOWER, UPPER):
        have = [c for c in group if glyphs.get(c)]
        for a, b in combinations(have, 2):
            if comparable(a, b) and same_extent(glyphs[a], glyphs[b]):
                out.append(Pair(a, b, round(similarity(glyphs[a], glyphs[b]), 3)))
    return sorted(out, key=lambda p: (-p.score, p.a, p.b))


def confusable(glyphs: dict[str, Bitmap], threshold: float = THRESHOLD) -> list[Pair]:
    return [p for p in score_pairs(glyphs) if p.score >= threshold]


# --- reading the game fonts (Pillow; dev dependency) -------------------------------------------------------------


def _alpha_ink(img, box, dark_only: bool) -> set[tuple[int, int]]:
    x0, y0, w, h = box
    out = set()
    for y in range(h):
        for x in range(w):
            r, g, b, a = img.getpixel((x0 + x, y0 + y))
            if a >= 128 and (not dark_only or r + g + b < 300):
                out.add((x, y))
    return out


def _bundle_entries(bundle: Path | None) -> dict[str, dict[str, dict]]:
    """Font Smasher asset -> char -> entry, from the glyph bundle's glyphs.json."""
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    if bundle is None or not (bundle / "glyphs.json").exists():
        return out
    for p in json.loads((bundle / "glyphs.json").read_text(encoding="utf-8")):
        if p.get("Action") == "EditData" and p.get("Target", "").startswith("ichortower.FontSmasher/"):
            out[p["Target"].rsplit("/", 1)[1]].update(p.get("Entries") or {})
    return out


def load_spritefont(content: Path, name: str, bundle: Path | None = None) -> dict[str, Bitmap]:
    from PIL import Image

    data = json.loads((content / "Fonts" / f"{name}.json").read_text(encoding="utf-8-sig"))
    img = Image.open(content / "Fonts" / f"{name}.png").convert("RGBA")
    out = {}
    for c in LOWER + UPPER:
        g = data["Glyphs"].get(c)
        if g is None:
            continue
        b, crop = g["BoundsInTexture"], g["Cropping"]
        ink = _alpha_ink(img, (b["X"], b["Y"], b["Width"], b["Height"]), False)
        out[c] = frozenset((crop["X"] + x, crop["Y"] + y) for x, y in ink)
    entries = _bundle_entries(bundle).get(BUNDLE_TARGET[name], {})
    for c in BUNDLE_CHARS:
        e = entries.get(c)
        base = data["Glyphs"].get({"š": "s", "ž": "z", "Š": "S", "Ž": "Z"}[c])
        if not e or not base:
            continue
        r = e["SourceRect"]
        ink = _alpha_ink(_bundle_png(bundle, e["Texture"]), (r["X"], r["Y"], r["Width"], r["Height"]), False)
        # Font Smasher sets the glyph on the base letter's baseline: align the bottoms
        bottom = base["Cropping"]["Y"] + base["BoundsInTexture"]["Height"]
        x0 = base["Cropping"]["X"]
        out[c] = frozenset((x0 + x, bottom - r["Height"] + y) for x, y in ink)
    return out


def _bundle_png(bundle: Path, texture: str):
    from PIL import Image

    name = texture.rsplit("/", 1)[1]  # {{ModId}}/Glyphs/<name>
    file = {"BoldFont": "font_bold.png", "ColoredFont": "font_colored.png", "TinyFont": "TinyFont.png"}.get(
        name, f"{name}.png")
    return Image.open(bundle / file).convert("RGBA")


def load_spritetext(content: Path, name: str, bundle: Path | None = None) -> dict[str, Bitmap]:
    """SpriteText: 8x16 cells, cell ``ord(c) - 32`` for these letters (``tools/font_audit.py``)."""
    from PIL import Image

    img = Image.open(content / "LooseSprites" / f"{name}.png").convert("RGBA")
    dark = name == "font_bold"  # brown letters with a light drop shadow; font_colored is white, tinted when drawn
    w, h = img.size
    out = {}
    for c in LOWER + UPPER:
        if c in BUNDLE_CHARS:
            continue
        n = ord(c) - 32
        x, y = n * 8 % w, n * 8 // w * 16
        if y + 16 <= h:
            out[c] = frozenset(_alpha_ink(img, (x, y, 8, 16), dark))
    entries = _bundle_entries(bundle).get(BUNDLE_TARGET[name], {})
    kind = "Dialogue" if name == "font_bold" else "Colored"
    for c in BUNDLE_CHARS:
        e = (entries.get(c) or {}).get(kind)
        if not e:
            continue
        png = _bundle_png(bundle, e["Texture"])
        i = e["SpriteIndex"]
        out[c] = frozenset(_alpha_ink(png, (i * 8 % png.size[0], i * 8 // png.size[0] * 16, 8, 16), dark))
    return {c: bm for c, bm in out.items() if bm}


def load_fonts(content: Path = CONTENT, bundle: Path | None = GLYPH_BUNDLE) -> dict[str, dict[str, Bitmap]]:
    """Font name -> letter -> bitmap, normalised to one pixel per art pixel."""
    fonts = {n: load_spritetext(content, n, bundle) for n in SPRITETEXT}
    fonts |= {n: load_spritefont(content, n, bundle) for n in SPRITEFONTS}
    return {n: normalise(g) for n, g in fonts.items()}


def render(glyphs: dict[str, Bitmap], pairs: list[Pair], path: Path, zoom: int = 8, cols: int = 6) -> None:
    """A sheet of `pairs` side by side at ×`zoom` (derived game art: write it outside the repo)."""
    from PIL import Image, ImageDraw

    xs = [x for bm in glyphs.values() for x, _ in bm]
    ys = [y for bm in glyphs.values() for _, y in bm]
    x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs) + 2, max(ys) - min(ys) + 2
    cw, ch = (2 * w + 4) * zoom + 40, h * zoom + 24
    rows = max(1, -(-len(pairs) // cols))
    im = Image.new("RGB", (cols * cw, rows * ch), "white")
    d = ImageDraw.Draw(im)
    for k, p in enumerate(pairs):
        cx, cy = k % cols * cw, k // cols * ch
        d.text((cx + 4, cy + 2), f"{p.a} / {p.b}  {p.score:.2f}", fill="red")
        for j, c in enumerate((p.a, p.b)):
            ox = cx + j * (w + 2) * zoom
            d.rectangle([ox, cy + 16, ox + w * zoom - 1, cy + 16 + h * zoom - 1], fill=(235, 225, 200))
            for x, y in glyphs[c]:
                px, py = ox + (x - x0) * zoom, cy + 16 + (y - y0) * zoom
                d.rectangle([px, py, px + zoom - 1, py + zoom - 1], fill="black")
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)


# --- the pairs file ------------------------------------------------------------------------------------------


def pairs_data(fonts: dict[str, dict[str, Bitmap]], threshold: float = THRESHOLD) -> dict:
    return {"threshold": threshold,
            "fonts": {n: [[p.a, p.b, p.score] for p in confusable(g, threshold)] for n, g in fonts.items()}}


def dump_pairs(data: dict) -> str:
    """``pairs_data`` as JSON with one font per line."""
    fonts = ",\n".join(f"  {json.dumps(n)}: {json.dumps(ps, ensure_ascii=False)}" for n, ps in data["fonts"].items())
    return f'{{"threshold": {data["threshold"]},\n "fonts": {{\n{fonts}\n }}\n}}\n'


def load_pairs(path: Path = PAIRS_FILE) -> dict[str, list[Pair]]:
    """Font -> confusable pairs from ``data/confusable_pairs.json``; empty when the file is missing."""
    if not Path(path).exists():
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {n: [Pair(a, b, s) for a, b, s in ps] for n, ps in data["fonts"].items()}


# --- where a line is drawn ---------------------------------------------------------------------------------------

SPRITE_TEXT = "SpriteText"
DIALOGUE = "dialogue box"
TOOLTIP = "item tooltip"
UNKNOWN = "unknown"
LOCATIONS = (SPRITE_TEXT, DIALOGUE, TOOLTIP, UNKNOWN)
LOCATION_FONTS = {SPRITE_TEXT: SPRITETEXT, DIALOGUE: ("SpriteFont1",), TOOLTIP: ("SpriteFont1", "SmallFont"),
                  UNKNOWN: FONTS}

_SPRITE_TEXT_ASSETS = ("Strings/BundleNames", "Data/mail", "Data/SecretNotes", "Strings/Notes", "Strings/NPCNames",
                       "Strings/SpeechBubbles", "Strings/credits")
_DIALOGUE_ASSETS = ("Characters/Dialogue/", "Data/Events/", "Data/Festivals/", "Data/EngagementDialogue",
                    "Data/ExtraDialogue", "Strings/Characters", "Strings/schedules/", "Strings/MovieReactions",
                    "Strings/SimpleNonVillagerDialogues", "Data/TV/", "Strings/StringsFromMaps", "Strings/Locations")
_TOOLTIP_ASSETS = ("Strings/Objects", "Strings/BigCraftables", "Strings/Furniture", "Strings/Shirts",
                   "Strings/Pants", "Strings/Tools", "Strings/Weapons", "Data/hats", "Data/Boots",
                   "Strings/MovieConcessions")


def location(asset: str, key: str) -> str:
    """Where a row is most likely drawn, from its asset and key:

    - SpriteText: bundle names (``Strings/BundleNames``, the ``Data/Bundles`` display-name field), letters and notes
      (the letter viewer), NPC names (the speaker box), speech bubbles above heads, credits, quest and special order
      titles;
    - the dialogue box (SpriteFont1): dialogue, events, festivals, TV, map and location messages;
    - item tooltips (name in SpriteFont1, description in SmallFont): items, clothes, tools, weapons, hats, boots;
    - unknown otherwise (menus and other UI strings mix fonts)."""
    if asset.startswith(_SPRITE_TEXT_ASSETS) or (asset == "Data/Bundles" and key.endswith("#f6")):
        return SPRITE_TEXT
    if (asset == "Data/Quests" and key.endswith("#f1")) or (
            asset == "Strings/SpecialOrderStrings" and key.endswith("_Name")):
        return SPRITE_TEXT
    if asset.startswith(_DIALOGUE_ASSETS) and asset != "Data/Festivals/FestivalDates":
        return DIALOGUE
    if asset.startswith(_TOOLTIP_ASSETS):
        return TOOLTIP
    return UNKNOWN


# --- the word check --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class WordList:
    words: frozenset[str]  # lower case
    heads: frozenset[str] = frozenset()  # words that also count as the first part of a compound
    accepted: frozenset[str] = frozenset()  # shipped words the owner has looked at and kept

    def __bool__(self) -> bool:
        return bool(self.words)

    def of_length(self, n: int) -> tuple[str, ...]:
        if "_by_len" not in self.__dict__:
            by_len: dict[int, list[str]] = defaultdict(list)
            for w in sorted(self.words):
                by_len[len(w)].append(w)
            object.__setattr__(self, "_by_len", {k: tuple(v) for k, v in by_len.items()})
        return self.__dict__["_by_len"].get(n, ())


def parse_words(text: str) -> WordList:
    """Words of the list file: lower case, several per line, ``#`` starts a comment. A word written with a trailing
    hyphen (``kaka-``) also matches the start of a compound ("kakahunnik"). ``!word`` accepts a shipped word: the
    owner has seen how it can be misread and keeps it (its findings count as explained)."""
    words, heads, accepted = set(), set(), set()
    for line in text.splitlines():
        for w in line.split("#", 1)[0].replace(",", " ").split():
            w = w.lower()
            if w.startswith("!"):
                accepted.add(w[1:])
                continue
            if w.endswith("-"):
                w = w.rstrip("-")
                heads.add(w)
            words.add(w)
    return WordList(frozenset(words), frozenset(heads), frozenset(accepted))


def load_words(path: Path = WORDS_FILE) -> WordList:
    return parse_words(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else WordList(frozenset())


def lookalikes(pairs) -> dict[str, set[str]]:
    """Letter -> the letters it can be misread as (symmetric)."""
    out: dict[str, set[str]] = defaultdict(set)
    for p in pairs:
        out[p.a].add(p.b)
        out[p.b].add(p.a)
    return out


def _swaps(part: str, word: str, alike: dict[str, set[str]], max_swaps: int) -> tuple[tuple[str, str], ...] | None:
    """The letter swaps (at least one) that turn `part` (as written) into the listed `word` (lower case), or None."""
    out = []
    for c, w in zip(part, word):
        if c.lower() == w:
            continue
        target = w.upper() if c.isupper() else w
        if target not in alike.get(c, ()) or len(out) == max_swaps:
            return None
        out.append((c, target))
    return tuple(out) or None


@dataclass(frozen=True)
class Misreading:
    word: str  # as written in the line
    reads_as: str  # the listed word, with "…" when it is the start of a compound
    swaps: tuple[tuple[str, str], ...]


def misreadings(word: str, words: WordList, alike: dict[str, set[str]],
                max_swaps: int = MAX_SWAPS) -> list[Misreading]:
    """Every way `word` can be misread as a listed word, swapping up to `max_swaps` letters for their look-alikes
    (`alike`). A word that is on the list itself has none."""
    if word.lower() in words.words:
        return []
    out = [Misreading(word, w, s) for w in words.of_length(len(word)) if (s := _swaps(word, w, alike, max_swaps))]
    for w in words.heads:
        head = word[:len(w)]
        if len(word) - len(w) >= COMPOUND_REST and head.lower() not in words.words and (
                s := _swaps(head, w, alike, max_swaps)):
            out.append(Misreading(word, w + "…", s))
    return out


def best(found: list[Misreading]) -> Misreading | None:
    """The misreading to report: a whole word before a compound start, then the longest listed word, then the
    fewest swaps."""
    return min(found, key=lambda m: (m.reads_as.endswith("…"), -len(m.reads_as), len(m.swaps), m.reads_as),
               default=None)


@dataclass(frozen=True)
class Hit:
    id: int
    location: str
    misreading: Misreading
    fonts: tuple[str, ...]  # the fonts (of those the location uses) in which every swap is a look-alike pair


class Checker:
    """The word check over shipped lines: ``Checker.load()`` (None without the list or pairs file), then
    ``line(id, asset, key, text)``."""

    def __init__(self, words: WordList, pairs: dict[str, list[Pair]], max_swaps: int = MAX_SWAPS):
        self.words, self.pairs, self.max_swaps = words, pairs, max_swaps
        self._alike = {f: lookalikes(ps) for f, ps in pairs.items()}
        self._cache: dict[tuple[str, str], tuple[Misreading, tuple[str, ...]] | None] = {}

    @classmethod
    def load(cls, words: Path = WORDS_FILE, pairs: Path = PAIRS_FILE) -> Checker | None:
        w, p = load_words(words), load_pairs(pairs)
        return cls(w, p) if w and p else None

    def fonts(self, loc: str) -> tuple[str, ...]:
        return tuple(f for f in LOCATION_FONTS[loc] if f in self.pairs) or tuple(self.pairs)

    def word(self, word: str, loc: str) -> tuple[Misreading, tuple[str, ...]] | None:
        """The best misreading of `word` in the fonts of `loc`, with the fonts it happens in. All swaps of a
        misreading come from one font's pairs."""
        k = (word, loc)
        if k not in self._cache:
            by_font = {f: misreadings(word, self.words, self._alike[f], self.max_swaps) for f in self.fonts(loc)}
            m = best([m for ms in by_font.values() for m in ms])
            self._cache[k] = None if m is None else (m, tuple(f for f, ms in by_font.items() if m in ms))
        return self._cache[k]

    def line(self, rid: int, asset: str, key: str, text: str) -> list[Hit]:
        from sdvet.consistency import PH, WORD  # the same word splitting as the other checks
        from sdvet.mask import mask

        loc = location(asset, key)
        out = []
        for w in dict.fromkeys(WORD.findall(PH.sub(" ", mask(text)[0]))):
            if found := self.word(w, loc):
                out.append(Hit(rid, loc, *found))
        return out


# --- CLI -------------------------------------------------------------------------------------------------------------


def _fonts_cmd(a) -> None:
    fonts = load_fonts(a.content, a.glyphs if a.glyphs.exists() else None)
    for name, g in fonts.items():
        ranked = score_pairs(g)
        print(f"{name} ({len(g)} letters): " + ", ".join(map(str, ranked[:a.top])))
        print(f"  confusable (>= {a.threshold}): " + (", ".join(map(str, confusable(g, a.threshold))) or "none"))
        if a.render:
            render(g, ranked[:a.top], a.render / f"{name}.png")
    if a.write:
        PAIRS_FILE.write_text(dump_pairs(pairs_data(fonts, a.threshold)), encoding="utf-8")
        print(f"wrote {PAIRS_FILE}")


def _check_cmd(a) -> None:
    from sdvet.build import shipped_rows
    from sdvet.consistency import ALL_GROUPS
    from sdvet.db import Store

    checker = Checker.load()
    if checker is None:
        raise SystemExit(f"need {WORDS_FILE} and {PAIRS_FILE} (python -m sdvet.confusables fonts --write)")
    groups = {g.strip() for g in (a.groups or ",".join(ALL_GROUPS)).split(",") if g.strip()}
    hits: dict[str, list[Hit]] = defaultdict(list)
    for r, text in shipped_rows(Store(a.db.expanduser()), groups):
        for h in checker.line(r["id"], r["asset"], r["key"], text):
            hits[h.location].append(h)
    print(f"{sum(map(len, hits.values()))} hits")
    for loc in LOCATIONS:
        if hits.get(loc):
            print(f"\n{loc} ({', '.join(LOCATION_FONTS[loc])}):")
            for h in sorted(hits[loc], key=lambda h: (h.misreading.reads_as, h.id)):
                m = h.misreading
                print(f"  #{h.id} {m.word} -> {m.reads_as}  ({', '.join(f'{x}→{y}' for x, y in m.swaps)}; "
                      f"{', '.join(h.fonts) or '-'})")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.confusables")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fonts", help="score the look-alike letters of the game fonts")
    f.add_argument("--content", type=Path, default=CONTENT, help="unpacked game content")
    f.add_argument("--glyphs", type=Path, default=GLYPH_BUNDLE, help="the pack's glyph bundle (š ž)")
    f.add_argument("--top", type=int, default=25)
    f.add_argument("--threshold", type=float, default=THRESHOLD)
    f.add_argument("--write", action="store_true", help=f"store the pairs in {PAIRS_FILE.relative_to(ROOT)}")
    f.add_argument("--render", type=Path, help="write ×8 sheets of the top pairs here (outside the repo)")
    c = sub.add_parser("check", help="list shipped words that can be misread as listed words")
    c.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db"))
    c.add_argument("--groups")
    a = ap.parse_args(argv)
    if a.cmd == "fonts":
        if a.render and (ROOT in a.render.resolve().parents or a.render.resolve() == ROOT):
            raise SystemExit("--render writes game art: choose a directory outside the repo")
        _fonts_cmd(a)
    else:
        _check_cmd(a)


if __name__ == "__main__":
    main()
