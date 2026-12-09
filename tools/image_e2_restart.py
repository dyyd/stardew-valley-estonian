"""Phase E step 2 text recipes (tools/image_e2.py) for the cards the owner asked to restart (2026-12-08): their earlier
renders are superseded (tools/image_superseded.py), the clean bases are new (image_clean_cursors.RESTART_RECIPES,
image_clean_movies, image_clean_inpack), and these are the new alternatives, set by the same fit and size rules as
every E2 recipe: letters at the art's true size, cut from the area's own lettering and its official variants, the
missing ones drawn in the same strokes; an option fits when no letter pixel leaves the room.

Also the intro road sign (Minigames/Intro), whose clean base is new: the shipped image stays the es-ES art copied
whole until the owner picks one of these.
"""

from __future__ import annotations

from dataclasses import dataclass

import image_areas_e
import image_text as it
from image_clean_cursors import CRANE_INK
from image_clean_movies import SHLORP_INK
from image_e2 import Alphabet, Cols, Option, Recipe, Review
from image_text import Letter, Src, TextArea, part, union
from make_textures import Glyph, TextureError

DECIDED = "owner, 2026-12-08"


def pattern(rows: list[str], colours: dict[str, tuple], cell: int = 1) -> Letter:
    """A letter drawn as a pixel pattern (top row first, the last row on the baseline); ``cell``: the art's pixel
    size (2 for art drawn at 2x)."""
    h = len(rows) * cell
    px = {}
    for r, row in enumerate(rows):
        for cx, ch in enumerate(row):
            if ch == ".":
                continue
            for dy in range(cell):
                for dx in range(cell):
                    px[(cx * cell + dx, r * cell + dy - h + 1)] = colours[ch]
    return Letter(Glyph(px), None)


class Drawn:
    """Letters from patterns (``pattern``) and, for the rest, from ``fallback`` (an Alphabet)."""

    def __init__(self, patterns: dict[str, list[str]], colours: dict, cell: int = 1, fallback=None):
        self.patterns, self.colours, self.cell, self.fallback = patterns, colours, cell, fallback

    def __call__(self, cut: it.Cutter, ch: str) -> Letter:
        if ch in self.patterns:
            return pattern(self.patterns[ch], self.colours, self.cell)
        if self.fallback is not None:
            return self.fallback(cut, ch)
        raise TextureError(f"no letter {ch!r}")


# --- Prairie King gamepad card (ControllerMaps, 4 copies 288 px apart): L / R -> V / P ---------------------------
# The stick letters are 2x pixel art: 3x5 cells of 2x2 px in dark grey, the corners of R's bowl in tan. P is en's R
# without its leg; V is the same stems meeting in one cell at the foot. Each letter sits where the English one does.
PK = "LooseSprites/ControllerMaps"
PK_GREY, PK_TAN = (68, 68, 68, 255), (183, 152, 95, 255)
PK_LETTERS = Drawn({
    "P": ["GGT", "G.G", "GGT", "G..", "G.."],
    "V": ["G.G", "G.G", "G.G", "G.G", ".G."],
    "L": ["G..", "G..", "G..", "G..", "GGG"],
    "R": ["GGT", "G.G", "GGT", "G.G", "G.G"],
}, {"G": PK_GREY, "T": PK_TAN}, cell=2)
PK_V2 = Drawn({"V": ["G.G", "G.G", "G.G", "T.T", ".G."], "P": ["GGT", "G.G", "GGT", "G..", "G.."]},
              {"G": PK_GREY, "T": PK_TAN}, cell=2)
PK_ROOM = ((692, 182, 712, 194), (774, 182, 792, 194))
PK_AREA = TextArea("e2-pk-sticks", PK, (692, 182, 792, 194), 192, "V / P", PK_LETTERS, lines=((192, 704), (192, 784)),
                   copies=((0, 288), (0, 576), (0, 864)), context=(676, 152, 845, 257))

# --- Crane game: CREDITS -> KREDIIT / MÜNDID / the coin icon, TIME -> AEG / the clock icon -----------------------------
# A condensed one-colour face, 11 rows, letters 5 columns (E 4, I 3) 1 apart. C R E D I T S M come from en; K, N, A,
# G and Ü are drawn in its strokes (Ü's dots two rows above the letter, on the panel). The wordless option is
# CraneGame_international's art (a coin stack, a clock) put on the panel as that file draws it.
CRANE = "LooseSprites/CraneGame"


def _crane(word, box) -> Src:
    return Src(CRANE, "en", box, word, 137, plain=True, inks=(CRANE_INK,))


CRANE_CUT = Alphabet([_crane("CREDITS", (195, 127, 234, 138)), _crane("TIME", (253, 127, 273, 138))], derive=False)
CRANE_LETTERS = Drawn({
    "K": ["c...c", "c...c", "c..c.", "c..c.", "c.c..", "cc...", "c.c..", "c..c.", "c..c.", "c...c", "c...c"],
    "N": ["c...c", "cc..c", "cc..c", "c.c.c", "c.c.c", "c.c.c", "c.c.c", "c..cc", "c..cc", "c...c", "c...c"],
    "A": [".ccc.", "c...c", "c...c", "c...c", "c...c", "ccccc", "c...c", "c...c", "c...c", "c...c", "c...c"],
    "G": [".ccc.", "c...c", "c...c", "c....", "c....", "c..cc", "c...c", "c...c", "c...c", "c...c", ".ccc."],
    "Ü": [".c.c.", ".....", "c...c", "c...c", "c...c", "c...c", "c...c", "c...c", "c...c", "c...c", "c...c",
          "c...c", ".ccc."],
}, {"c": CRANE_INK}, fallback=CRANE_CUT)


@dataclass
class CraneLabel(TextArea):
    """A crane label; the text "(icon)" puts CraneGame_international's wordless art there instead of letters."""
    icon_box: tuple = ()

    def draw(self, cut, word=None, img=None, strict=True):
        word = self.word if word is None else word
        if word != "(icon)":
            return it.render(cut, self, word, img, strict)
        from PIL import Image
        intl = Image.open(cut.content.root / f"{self.asset}_international.png").convert("RGBA").load()
        en = cut.content.image(self.asset, "en").load()
        out = img.copy()
        px = out.load()
        x0, y0, x1, y1 = self.icon_box
        for y in range(y0, y1):
            for x in range(x0, x1):
                if intl[x, y] != en[x, y]:
                    px[x, y] = intl[x, y]
        return out


CREDITS_AREA = CraneLabel("e2-crane-credits", CRANE, (195, 125, 234, 138), 137, "KREDIIT", CRANE_LETTERS,
                          centre=214.5, context=(190, 120, 250, 146), icon_box=(188, 120, 250, 146))
TIME_AREA = CraneLabel("e2-crane-time", CRANE, (253, 125, 273, 138), 137, "AEG", CRANE_LETTERS, centre=262.5,
                       context=(246, 120, 284, 146), icon_box=(246, 120, 274, 146))

# --- Level-up banner: Level Up -> Uus tase ------------------------------------------------------------------------------
# Tall thin letters on the transparent sheet over the two bars: U and e from en (Up, Level), u, s, a from fr-FR
# (Niveau sup), t from hu-HU (Szintlépés); all on the bottom row 103, letters 2 columns apart as en sets them.
CURSORS = "LooseSprites/Cursors"


def _lvl(lang, box, word) -> Src:
    return Src(CURSORS, lang, (box[0], 87, box[1], 104), word, 103, plain=True)


LEVEL = Alphabet([_lvl("en", (402, 412), "U"), _lvl("fr-FR", (382, 397), "eau"), _lvl("fr-FR", (403, 413), "su"),
                  _lvl("hu-HU", (389, 393), "t")], derive=False)
LEVEL_EN_E = Alphabet([_lvl("en", (402, 412), "U"), _lvl("en", (373, 377), "e"), _lvl("fr-FR", (382, 397), "eau"),
                       _lvl("fr-FR", (403, 413), "su"), _lvl("hu-HU", (389, 393), "t")], derive=False)
LEVEL_AREA = TextArea("e2-level-up", CURSORS, (363, 87, 421, 104), 103, "Uus tase", LEVEL, spacing=2, space=5,
                      centre=391.5, context=(358, 80, 426, 112))

# --- Joja form header: tagline, title, town -------------------------------------------------------------------------------
# Three lines in three inks and three faces, each set in its own face at English's place: the tagline (thin pale
# letters, left at x 7) from en's "us." and "Thrive.", with L, t and Õ drawn in its 1 px strokes (Õ's O a row
# shorter than the capitals so its tilde stays clear of the wordmark's j); the title (SmallFont, the form's blue, centred where English is) from en's title, the letters
# it lacks (K, g, a, k, d) from SmallFont itself; the town (grey with a paler edge) all from de-DE's
# "Die Stadt Pelikan" (en's town face has no k). The agreed tagline is "Liitu. Õitse." (as on the Joja signs).
JOJA = "LooseSprites/JojaCDForm"
JOJA_SLOGAN_INK, JOJA_TITLE_INK = (201, 221, 255, 255), (137, 182, 255, 255)
JOJA_TOWN_INKS = ((176, 184, 196, 255), (222, 232, 247, 255))


def _joja(lang, box, word, base, inks, **kw) -> Src:
    return Src(JOJA, lang, box, word, base, plain=True, inks=inks, **kw)


SLOGAN = Drawn({
    "L": ["c...", "c...", "c...", "c...", "c...", "c...", "c...", "c...", "cccc"],
    "t": [".c..", ".c..", "ccc.", ".c..", ".c..", ".c..", "..cc"],
    # an 8-row O (one row under the capitals) and its tilde over a free row, left of the wordmark's j
    "Õ": [".cc.c", "c..c.", ".....", ".ccc.", "c...c", "c...c", "c...c", "c...c", "c...c", "c...c", ".ccc."],
}, {"c": JOJA_SLOGAN_INK}, fallback=Alphabet([_joja("en", (28, 37, 44, 45), "us.", 44, (JOJA_SLOGAN_INK,)),
                                              _joja("en", (45, 36, 85, 45), "Thrive.", 44, (JOJA_SLOGAN_INK,))],
                                             derive=False))
TITLE = Alphabet([_joja("en", (93, 11, 308, 26), "Community Development Projects", 21, (JOJA_TITLE_INK,))],
                 derive=False, font="SmallFont")
_DE_TOWN = _joja("de-DE", (158, 33, 241, 42), "Pelikan", 41, JOJA_TOWN_INKS)
TOWN = Alphabet([Cols(ch, _DE_TOWN, x0, x1) for ch, x0, x1 in
                 (("P", 207, 211), ("e", 211, 216), ("l", 218, 219), ("i", 222, 223), ("k", 225, 229),
                  ("a", 229, 233), ("n", 235, 239))], derive=False)


@dataclass
class JojaHeader(TextArea):
    """The header's three lines (text "tagline / title / town"), each in its own face: ``parts`` gives per line
    (letters, baseline, centre or None, left or None, spacing, space)."""
    parts: tuple = ()

    def draw(self, cut, word=None, img=None, strict=True):
        word = self.word if word is None else word
        out = img
        for line, (letters, base, centre, left, spacing, space) in zip(word.split(" / "), self.parts):
            sub = TextArea(self.id, self.asset, self.box, base, line, letters, spacing=spacing, space=space,
                           centre=centre, left=left, on_clean=True)
            out = it.render(cut, sub, line, out, strict)
        return out


JOJA_HEADER = JojaHeader("e2-joja-header", JOJA, (5, 8, 309, 46), 44, "Liitu. Õitse. / Kogukonna arendusprojektid / "
                         "Pelikanilinn", SLOGAN, context=(0, 0, 316, 52),
                         parts=((SLOGAN, 44, None, 7, 1, 2), (TITLE, 21, 200.5, None, 1, 5), (TOWN, 41, 196, None, 1, 4)))
JOJA_HEADER_ROOM = ((5, 37, 92, 46), (5, 30, 36, 37), (43, 30, 92, 37), (90, 8, 309, 29), (120, 30, 285, 43))

# Signature line: "Prepared by:" -> "Koostanud:" in the line's tall narrow face (capitals 12 rows, x-height 5),
# left-aligned where English starts, before the x and Morris's signature (they stay). K from hu-HU (Kiállította),
# o from it-IT (Scritto), s from tr-TR's ş without its cedilla, t from tr-TR, n from tr-TR (Tarafından), a, d and
# the colon from en; u is tr's n turned half round.


def _turn(letter: Letter) -> Letter:
    """The letter turned half round (n -> u), on the same rows."""
    g = letter.glyph
    top, right = min(y for _, y in g.px), max(x for x, _ in g.px)
    return Letter(Glyph({(right - x, top - y): c for (x, y), c in g.px.items()}), letter.src)


SIGNATURE = Alphabet([
    *[Cols(ch, _joja("en", (156, 126, 214, 142), "Prepared by:", 138, (JOJA_TITLE_INK,)), x0, x1)
      for ch, x0, x1 in (("a", 177, 182), ("d", 191, 196), (":", 212, 213))],
    _joja("hu-HU", (159, 126, 166, 139), "K", 138, (JOJA_TITLE_INK,)),
    _joja("it-IT", (191, 133, 197, 139), "o", 138, (JOJA_TITLE_INK,)),
    _joja("tr-TR", (187, 133, 192, 139), "s", 138, (JOJA_TITLE_INK,)),
    _joja("tr-TR", (192, 130, 197, 139), "t", 138, (JOJA_TITLE_INK,)),
    _joja("tr-TR", (198, 122, 204, 128), "n", 127, (JOJA_TITLE_INK,)),
], build={"u": ("tr-TR's n turned half round", lambda g: _turn(g("n")))}, derive=False)
SIGNATURE_AREA = TextArea("e2-joja-signature", JOJA, (156, 126, 215, 142), 138, "Koostanud:", SIGNATURE, spacing=1,
                          left=158, context=(150, 118, 312, 143))


# --- Vault bundle PURCHASE -> OSTA (JunimoNote) -----------------------------------------------------------------------------
# The owner's tip as before (O it-IT, S and A en, T tr-TR), now on the new clean base (the plain button face), and
# the same word in tr-TR's letters (SATIN AL: S, A, T; O still it-IT's, tr has none).
JUNIMO = "LooseSprites/JunimoNote"


def _tr(word: str) -> Src:
    return Src(JUNIMO, "tr-TR", image_areas_e.PURCHASE_BOX, word, image_areas_e.PURCHASE_BASE, by_ink=True)


def osta_tr(cut: it.Cutter, ch: str) -> Letter:
    if ch in "STA":
        return cut.letter(_tr("SATIN AL"), ch)
    return image_areas_e.purchase_letter(cut, ch)


OSTA_AREA = TextArea("e2-purchase", JUNIMO, image_areas_e.PURCHASE_BOX, image_areas_e.PURCHASE_BASE, "OSTA",
                     image_areas_e.purchase_letter, spacing=0, centre=549.5, context=(513, 283, 585, 308))

# --- Movie sound effect SHLORP -> LIRTS (Movies, twice) -----------------------------------------------------------------
# Pale 7-row capitals on the rust ground; the drips the owner keeps hang under them where English has them. L, R
# and S are cut from en's SHLORP (its letter rows only), I is L's stem, T is L's foot as a bar over that stem.
MOVIES = "LooseSprites/Movies"
SHLORP = Src(MOVIES, "en", (331, 322, 359, 329), "SHLORP", 328, plain=True, inks=(SHLORP_INK,))
LIRTS = Alphabet([SHLORP], build={
    "I": ("the stem of en's L", lambda g: part(g("L"), cols=(0, 1))),
    "T": ("en L's foot as the bar, its stem in the middle",
          lambda g: union((part(g("L"), rows=(0, 1)), 0, -6), (part(g("L"), cols=(0, 1), rows=(-6, 1)), 1, 0))),
}, derive=False)
LIRTS_AREA = TextArea("e2-shlorp", MOVIES, (331, 322, 359, 329), 328, "LIRTS", LIRTS, spacing=1, centre=344.5,
                      copies=((9, 44),), context=(326, 316, 372, 382))

# The drips (owner, 2026-12-09: en's letters drip, and the Estonian needs the same drips under its own letters).
# en hangs 1-4 pale pixels under each letter's bottom (rows 329-332, y 1-4 from the baseline): S two wide and four
# deep, H one, L two with a gap, O four, R a loose one, P one. Each Estonian letter takes the drip of the English
# letter it is cut from (S, L, R); I and T have no English twin and take O's and S's long drips.
DRIPS = {
    "S": {(1, 1), (2, 1), (2, 2), (2, 4)},   # en S's drip (S is 4 wide)
    "L": {(1, 1), (1, 3)},                   # en L's: under the foot's middle
    "R": {(1, 2)},                           # en R's: a loose drop under its leg
    "I": {(0, 1), (0, 2), (0, 4)},           # en O's long drip, hung from the stem
    "T": {(1, 1), (1, 2), (1, 4)},           # a long drip from the stem (en S's)
}


def lirts_dripping(cut: it.Cutter, ch: str) -> Letter:
    """The letter of LIRTS with its drip hanging under it (y 1-4 below the baseline)."""
    lt = LIRTS(cut, ch)
    ink = next(iter(lt.glyph.px.values()))
    px = dict(lt.glyph.px)
    px.update({p: ink for p in DRIPS[ch]})
    return Letter(Glyph(px), lt.src)


LIRTS_ROOM = ((331, 322, 359, 334), (340, 366, 368, 378))
LIRTS_DRIPS = "owner (2026-12-09): the drips under the letters of the English word move to the letters of LIRTS (options after these)"

# --- Intro road sign: STARDEW VALLEY / 0,8 km ---------------------------------------------------------------------------
# The shipped sign is es-ES's art copied whole (STARDEW VALLEY, 0,8km). Here the same words are set on the new
# clean base with es-ES's letters, so later texts can change: as es-ES sets them, and with a space before km.
INTRO = "Minigames/Intro"
INTRO_ES = Alphabet([Src(INTRO, "es-ES", (51, 183, 93, 191), "STARDEW", 190, plain=True, inks=((234, 255, 224, 255),),
                         splits=(65,)),
                     Src(INTRO, "es-ES", (51, 191, 93, 200), "VALLEY", 199, plain=True, inks=((234, 255, 224, 255),)),
                     Src(INTRO, "es-ES", (51, 204, 109, 214), "0,8km", 213, plain=True,
                         inks=((234, 255, 224, 255),))], derive=False)


RECIPES = [
    Recipe("LooseSprites/ControllerMaps@680,156,161,97", PK_AREA,
           [Option("V / P", note="V and P drawn in the 2x cells of en's L and R (P: R without its leg)"),
            Option("V / P", {"letters": PK_V2}, note="V with tan shading on its narrowing row"),
            Option("keep L / R")],
           room=PK_ROOM, note="Stick letters vasak / parem. The four controller copies get the same patch.",
           review=Review(revised="restarted (owner, 2026-12-08): new clean base, new alternatives")),
    Recipe("LooseSprites/CraneGame@195,127,37,15", CREDITS_AREA,
           [Option("KREDIIT"), Option("MÜNDID"), Option("(icon)", note="CraneGame_international's coin stack", room=(CREDITS_AREA.icon_box,))],
           room=((195, 125, 234, 138),), note="C R E D I T S M cut from en; K, N, Ü drawn in their strokes.",
           review=Review(revised="restarted (owner, 2026-12-08): new clean base, new alternatives")),
    Recipe("LooseSprites/CraneGame@253,127,20,12", TIME_AREA,
           [Option("AEG"), Option("(icon)", note="CraneGame_international's clock", room=(TIME_AREA.icon_box,))],
           room=((253, 125, 273, 138),), note="E cut from en; A and G drawn in its strokes.",
           review=Review(revised="restarted (owner, 2026-12-08): new clean base, new alternatives")),
    Recipe("LooseSprites/Cursors@363,87,58,23", LEVEL_AREA,
           [Option("Uus tase"), Option("Uus tase", {"spacing": 1}),
            Option("Uus tase", {"letters": LEVEL_EN_E}, note="en's e (plainer shading) instead of fr's")],
           room=((363, 80, 421, 104),), decided="Uus tase",
           note="U and e en, u s a fr-FR, t hu-HU; the bars under the word are the clean base's.",
           review=Review(revised="restarted (owner, 2026-12-08): new clean base, new alternatives")),
    Recipe("LooseSprites/JunimoNote@519,288,60,15", OSTA_AREA,
           [Option("OSTA"), Option("OSTA", {"spacing": 1}),
            Option("OSTA", {"letters": osta_tr}, note="S, T, A from tr-TR SATIN AL, O from it-IT")],
           room=((519, 289, 581, 302),), decided="OSTA",
           note="O it-IT, S and A en, T tr-TR (owner tip), on the plain button face.",
           review=Review(revised="restarted (owner, 2026-12-08): new clean base, new alternatives")),
    Recipe("LooseSprites/Movies@331,322,28,12", LIRTS_AREA,
           [Option("LIRTS", superseded=LIRTS_DRIPS), Option("LIRTS", {"spacing": 2}, superseded=LIRTS_DRIPS),
            Option("LIRTS", {"letters": lirts_dripping},
                   note="with drips: each letter hangs the drip of the English letter it is cut from"),
            Option("LIRTS", {"letters": lirts_dripping, "spacing": 2}, note="with drips, letters 2 px apart")],
           room=LIRTS_ROOM, decided="LIRTS",
           note="L R S cut from en; I and T from L. The English drips are gone from the clean base; the new word "
                "draws a drip under each letter.",
           review=Review(revised="owner (2026-12-09): clean base without the drips, and LIRTS with its own drips "
                                 "(the last two options)")),
    Recipe("Minigames/Intro@53,181,54,35",
           TextArea("e2-intro", INTRO, (51, 183, 109, 214), 213, "STARDEW / VALLEY / 0,8km", INTRO_ES, spacing=1,
                    space=3, kern={("8", "k"): 1}, lines=((190, 73), (199, 73), (213, 80)),
                    context=(46, 176, 114, 222)),
           [Option("STARDEW / VALLEY / 0,8km", note="as es-ES sets it (the shipped image)"),
            Option("STARDEW / VALLEY / 0,8 km", note="with a space before km")],
           room=((51, 183, 93, 200), (51, 204, 109, 214)), decided="STARDEW VALLEY 0,8 km",
           review=Review(revised="new clean base (owner review 2026-12-08): the earlier one kept letters")),
]

RECIPES += [
    Recipe("LooseSprites/JojaCDForm@5,6,302,44", JOJA_HEADER,
           [Option(JOJA_HEADER.word),
            Option(JOJA_HEADER.word, {"parts": ((SLOGAN, 44, None, 7, 1, 16),) + JOJA_HEADER.parts[1:]},
                   note="Õitse. set after the wordmark's j (a wider gap between the two words)"),
            Option("Liitu. Õitse. / Kogukonna arendusprojektid / Pelikani linn", note="the town in two words")],
           room=JOJA_HEADER_ROOM, decided="Liitu. Õitse. / Kogukonna arendusprojektid / Pelikanilinn",
           note="Tagline: en's letters, L t Õ drawn in its strokes; title: en's SmallFont letters, the missing ones "
                "from SmallFont; town: de-DE's letters. The wordmark, sparkle, underline and wrench stay.",
           review=Review(revised="restarted (owner, 2026-12-08): new clean base, new alternatives")),
    Recipe("LooseSprites/JojaCDForm@152,117,159,25", SIGNATURE_AREA,
           [Option("Koostanud:"), Option("Koostas:", note="shorter")],
           room=((150, 120, 215, 142),), decided="Koostanud: x Morris",
           note="Only the label changes: the x and Morris's signature stay as drawn.",
           review=Review(revised="restarted (owner, 2026-12-08): new clean base, new alternatives")),
]
