"""Phase A image text areas (notes/images.json): the recipes for tools/image_text.py.

Every letter is cut from an official variant of the same asset (``Src``: asset, language, box, the word drawn
there, baseline row). Letters no variant has are assembled from cut pieces; each such letter says how.
Coordinates are absolute pixels of the vanilla asset; boxes are (x0, y0, x1, y1) with exclusive ends.
"""

from __future__ import annotations

from image_text import LATIN, Cutter, DrawnArea, Letter, Src, TextArea, mirror, part, union
from make_textures import Glyph

BILLBOARD = "LooseSprites/Billboard"
CURSORS = "LooseSprites/Cursors"
CONTROLLER = "LooseSprites/ControllerMaps"


def need(table: dict, ch: str):
    if ch not in table:
        from make_textures import TextureError
        raise TextureError(f"no recipe for {ch!r}")
    return table[ch]


# --- calendar weekday headings (Billboard) ----------------------------------------------------------------------
# One capital per day: E T K N R L P. The en/it font (1 px, light anti-aliasing) and the hu font (1 px, none) have
# the same height and baseline.

WD_BASE = 243
WD_CELLS = [(45, 62), (77, 94), (107, 127), (141, 156), (173, 189), (203, 224), (233, 257)]  # x0, x1 per day


def _wd(lang: str, day: int, word: str) -> Src:
    x0, x1 = WD_CELLS[day]
    return Src(BILLBOARD, lang, (x0, 232, x1, 247), word, WD_BASE)


def weekday_letter(cut: Cutter, ch: str) -> Letter:
    F = cut.letter(_wd("en", 4, "F"), "F")
    M = cut.letter(_wd("en", 0, "M"), "M")
    L = cut.letter(_wd("it-IT", 0, "L"), "L")
    P = cut.letter(_wd("hu-HU", 4, "P"), "P")
    K = cut.letter(_wd("hu-HU", 1, "K"), "K")
    leg = part(K, cols=(3, 5), rows=(-3, 1))  # the lower leg: two 2-row steps out to the baseline
    table = {
        "T": lambda: cut.letter(_wd("en", 1, "T"), "T"),
        # K: hu's K reaches only the second row with its arm, so it reads as a lowercase k next to the other
        # capitals; its stem and middle with the lower leg mirrored upwards as the arm (up to the cap line)
        "K": lambda: union((part(K, cols=(0, 1)), 0, 0), (part(K, cols=(0, 3), rows=(-4, -3)), 0, 0), (leg, 0, 0),
                           *[(part(leg, rows=(y, y + 1)), 0, -8 - 2 * y) for y in (-3, -2, -1, 0)]),
        "L": lambda: L,
        "P": lambda: P,
        # E: the F with the L's bottom bar cut to the F's width
        "E": lambda: union((F, 0, 0), (part(L, rows=(0, 1), cols=(0, F.glyph.w)), 0, 0)),
        # N: the M's left stem and diagonal, closed with a copy of its stem
        "N": lambda: union((part(M, cols=(0, 4)), 0, 0), (part(M, cols=(0, 1)), 4, 0)),
        # R: the P with the lower leg of the K
        "R": lambda: union((P, 0, 0), (part(K, cols=(3, 5), rows=(-3, 1)), 0, 0)),
    }
    return need(table, ch)()


WEEKDAYS = [
    TextArea(f"calendar-weekdays-{i}", BILLBOARD, (x0, 232, x1, 247), WD_BASE, et, weekday_letter,
             context=(40, 226, 262, 252))
    for i, ((x0, x1), et) in enumerate(zip(WD_CELLS, "ETKNRLP"))
]


# --- "Help Wanted" board heading (Billboard) -> "Abi vajatakse" ----------------------------------------------
# The thin, anti-aliased handwriting font of en/hu/it/tr (de/es/pt use another one). Baseline row 51 (tr: 52).

HW_BOX = (93, 31, 247, 58)  # between the shadows of the two tacks


def d_stem(d: Letter) -> Letter:
    """The ascender stem of a d: its second column from the right (the last one is the tail)."""
    stem = part(d, cols=(d.glyph.w - 2, d.glyph.w - 1), rows=(-99, 0))  # its bottom pixel is the tail's shade
    return union((stem, 0, 0), (part(stem, rows=(-1, 0)), 0, 1))  # union() also moves it to column 0


def help_letter(cut: Cutter, ch: str) -> Letter:
    en = Src(BILLBOARD, "en", HW_BOX, "Help Wanted", 51)
    hu = Src(BILLBOARD, "hu-HU", HW_BOX, "Felhívás", 51)
    it = Src(BILLBOARD, "it-IT", HW_BOX, "Cercasi Ai?o", 51)  # ? = "ut", drawn touching
    tr_y = Src(BILLBOARD, "tr-TR", (208, 40, 215, 59), "y", 52)  # the y of "Aranıyor", clear of the underline
    v = cut.letter(hu, "v")
    table = {
        "A": lambda: cut.letter(it, "A"),
        "i": lambda: cut.letter(it, "i"),
        "v": lambda: v,
        "s": lambda: cut.letter(hu, "s"),
        "a": lambda: cut.letter(en, "a"),
        "t": lambda: cut.letter(en, "t"),
        "e": lambda: cut.letter(en, "e"),
        "l": lambda: cut.letter(en, "l"),
        # O: no variant has one; the left half of the it C with its mirror image as the right half
        "O": lambda: union((part(cut.letter(it, "C"), cols=(0, 8)), 0, 0),
                           (mirror(part(cut.letter(it, "C"), cols=(0, 8))), 7, 0)),
        # b: the d mirrored
        "b": lambda: mirror(cut.letter(en, "d")),
        # j: the i with the descender of the tr y
        "j": lambda: union((cut.letter(it, "i"), 0, 0), (part(cut.letter(tr_y, "y"), rows=(1, 6)), -4, 0)),
        # k: the d's stem (as in the b) with the two lower halves of the v as arms: "/" moved up to the middle,
        # "\" below it
        "k": lambda: union((d_stem(cut.letter(en, "d")), 0, 0), (part(v, cols=(3, 7), rows=(-4, 1)), -2, -4),
                           (part(v, cols=(0, 4), rows=(-4, 1)), 1, 0)),
    }
    return need(table, ch)()


HELP_WANTED = TextArea("help-wanted", BILLBOARD, HW_BOX, 51, "Otsitakse abilist", help_letter, spacing=3, space=9,
                       context=(70, 20, 270, 66))


# --- day-1 tutorial hint panels (Cursors) ---------------------------------------------------------------------
# Caps labels in the narrow font of fr/es (en's CHECK uses it too), each label in its own colour (pink, green,
# blue): letters from another label are recoloured by rank (body colour to body colour, shade to shade).

def hint_srcs(asset: str = CURSORS, dy: int = 0) -> dict[str, Src]:
    def s(lang, box, word, base):
        return Src(asset, lang, (box[0], box[1] + dy, box[2], box[3] + dy), word, base + dy)
    a, b = (276, 313), (318, 355)
    return {
        "fr_move": s("fr-FR", (a[0], 4, a[1], 13), "BOUGER:", 11),
        "fr_run": s("fr-FR", (a[0], 37, a[1], 46), "COURIR:", 44),
        "fr_check": s("fr-FR", (a[0], 70, a[1], 79), "INSPECT:", 77),
        "fr_tool": s("fr-FR", (b[0], 4, b[1], 13), "OUTIL:", 11),
        "fr_menu": s("fr-FR", (b[0], 37, b[1], 46), "MENU:", 44),
        "es_move": s("es-ES", (a[0], 4, a[1], 13), "MOVERSE", 11),
        "es_run": s("es-ES", (a[0], 37, a[1], 46), "CORRER", 44),
        "es_check": s("es-ES", (a[0], 70, a[1], 79), "MIRAR", 77),
        "es_tool": s("es-ES", (b[0], 4, b[1], 13), "HERRAM.", 11),
        "en_check": s("en", (a[0], 70, a[1], 79), "CHECK:", 77),
        "tr_run": s("tr-TR", (a[0], 37, a[1], 46), "YÜRÜME:", 44),
    }


def accent(letter: Letter, mark: Letter) -> Letter:
    """``mark`` (keeping its rows) centred over ``letter``."""
    dx = (letter.glyph.w - mark.glyph.w) // 2
    return union((letter, 0, 0), (union((mark, 0, 0)), dx, 0))


def hint_letter(cut: Cutter, ch: str, src: dict[str, Src] | None = None) -> Letter:
    src = src or hint_srcs()

    def c(key, letter, nth=0):
        return cut.letter(src[key], letter, nth)
    U = c("fr_move", "U")
    table = {
        "L": lambda: c("fr_tool", "L"),
        "I": lambda: c("fr_tool", "I"),
        "G": lambda: c("fr_move", "G"),
        "U": lambda: U,
        ":": lambda: c("fr_move", ":"),
        "O": lambda: c("fr_run", "O"),
        "K": lambda: c("en_check", "K"),
        "S": lambda: c("es_move", "S"),
        "E": lambda: c("es_run", "E"),
        "V": lambda: c("es_move", "V"),
        "A": lambda: c("es_check", "A"),
        "T": lambda: c("fr_tool", "T"),
        "M": lambda: c("fr_menu", "M"),
        "N": lambda: c("fr_menu", "N"),
        # J: the U's right stem and its two bottom rows
        "J": lambda: union((part(U, cols=(U.glyph.w - 1, U.glyph.w)), 0, 0), (part(U, rows=(-1, 1)), 0, 0)),
        # Ü: as tr draws it (YÜRÜME): the U one row shorter than the capitals, an empty row, then tr's two dots
        # (owner, 2026-12-08: a full-height U ran its left side up into the dots)
        "Ü": lambda: union((part(U, rows=(-4, 1)), 0, 0), (part(c("tr_run", "Ü"), rows=(-6, -5)), 0, 0)),
    }
    return need(table, ch)()


HINT_A, HINT_B = 294.5, 336
DAY1_HINTS = [
    TextArea("day1-hint-a-move", CURSORS, (276, 4, 313, 13), 11, "LIIGU:", hint_letter, recolour="rank",
             centre=HINT_A, context=(270, 0, 362, 110)),
    # every Latin variant (and ru-RU) happens to draw a letter pixel at (294, 41) (centre of the label; ja-JP too): zh-CN shows it is text
    TextArea("day1-hint-a-run", CURSORS, (276, 37, 313, 46), 44, "JOOKSE:", hint_letter, recolour="rank",
             centre=HINT_A, langs=LATIN + ("zh-CN",), context=(270, 0, 362, 110)),
    TextArea("day1-hint-a-check", CURSORS, (276, 70, 313, 79), 77, "VAATA:", hint_letter, recolour="rank",
             centre=HINT_A, context=(270, 0, 362, 110)),
    TextArea("day1-hint-b-tool", CURSORS, (318, 4, 355, 13), 11, "KASUTA:", hint_letter, recolour="rank",
             centre=HINT_B, context=(270, 0, 362, 110)),
    TextArea("day1-hint-b-menu", CURSORS, (318, 37, 355, 46), 44, "MENÜÜ:", hint_letter, recolour="rank",
             centre=HINT_B, context=(270, 0, 362, 110)),
]


# --- gamepad day-1 hint panels (ControllerMaps) ------------------------------------------------------------------
# The same panels drawn at 2x for gamepads: MOVE/CHECK and USE TOOL/MENU, four identical copies (one per
# controller, 288 px apart). The wide 6-row font of en/it/hu (fr uses a smaller one); tr redraws the frames, so it
# is left out.

CM_LANGS = ("en", "de-DE", "fr-FR", "es-ES", "pt-BR", "it-IT", "hu-HU")
CM_SRC_LANGS = CM_LANGS + ("ru-RU", "zh-CN")
CM_COPIES = ((0, 288), (0, 576), (0, 864))


def _cm(lang: str, box, word: str, base: int) -> Src:
    return Src(CONTROLLER, lang, box, word, base, langs=CM_SRC_LANGS)


def gamepad_letter(cut: Cutter, ch: str) -> Letter:
    en_move = _cm("en", (513, 10, 587, 25), "MOVE:", 23)
    en_tool = _cm("en", (598, 10, 672, 25), "USE TOOL:", 23)
    en_check = _cm("en", (513, 76, 587, 91), "CHECK:", 89)
    it_move = _cm("it-IT", (513, 10, 587, 25), "VAI:", 23)
    it_check = _cm("it-IT", (513, 76, 587, 91), "?NTROLLA", 89)  # ? = "CO", drawn touching
    hu_move = _cm("hu-HU", (513, 10, 587, 25), "MOZGÁS", 23)
    hu_menu = _cm("hu-HU", (598, 76, 672, 91), "MENÜ", 89)
    table = {
        "L": lambda: cut.letter(it_check, "L"),
        "I": lambda: cut.letter(it_move, "I"),
        "G": lambda: cut.letter(hu_move, "G"),
        "U": lambda: cut.letter(en_tool, "U"),
        ":": lambda: cut.letter(en_move, ":"),
        "V": lambda: cut.letter(en_move, "V"),
        "A": lambda: cut.letter(it_move, "A"),
        "T": lambda: cut.letter(en_tool, "T"),
        "K": lambda: cut.letter(en_check, "K"),
        "S": lambda: cut.letter(en_tool, "S"),
        "M": lambda: cut.letter(hu_menu, "M"),
        "E": lambda: cut.letter(hu_menu, "E"),
        "N": lambda: cut.letter(hu_menu, "N"),
        "Ü": lambda: cut.letter(hu_menu, "Ü"),
    }
    return need(table, ch)()


def _gp(id_, box, base, word, centre, langs=CM_LANGS, letters=gamepad_letter):
    return TextArea(id_, CONTROLLER, box, base, word, letters, spacing=2, recolour="rank", langs=langs,
                    copies=CM_COPIES, centre=centre, context=(505, 0, 725, 150))


def shortened(letter: Letter, rows: tuple[int, int]) -> Letter:
    """The letter without baseline rows rows[0]..rows[1]-1, the rows above them moved down to close the gap."""
    n = rows[1] - rows[0]
    return Letter(Glyph({(x, y + n if y < rows[0] else y): c for (x, y), c in letter.glyph.px.items()
                         if not rows[0] <= y < rows[1]}), letter.src)


def gamepad_menu_letter(cut: Cutter, ch: str) -> Letter:
    """MENÜÜ (owner, Images tab 2026-12-08: the Ü looked shorter than the rest): hu's Ü draws its U a unit (2 rows)
    shorter than the capitals to make room for the dots. Here every letter is 5 units: M, E and N lose one plain
    unit (M and E a stem unit low down, N the unit where its diagonal repeats a column), the U part of Ü gains one
    (its sides carried up), and the dots go one unit above the letters, with one empty unit between."""
    g = gamepad_letter(cut, ch)
    if ch in "ME":
        return shortened(g, (-3, -1))
    if ch == "N":
        n = dict(g.glyph.px)
        n.setdefault((7, -3), n.get((7, -2)))  # the diagonal pixel every variant shares (it counts as frame)
        return shortened(Letter(Glyph({p: c for p, c in n.items() if c is not None}), g.src), (-5, -3))
    if ch == "Ü":
        acc, body, _gap = g.glyph.split_accent()
        u = Letter(Glyph(dict(body.px)), g.src)
        taller = union((u, 0, 0), (part(u, rows=(body.top, body.top + 2)), 0, -2))
        return Letter(taller.glyph.with_accent(acc, 2), g.src)
    return g


GAMEPAD_HINTS = [
    _gp("gamepad-hint-a-move", (513, 10, 587, 25), 23, "LIIGU:", 550),
    _gp("gamepad-hint-a-check", (513, 76, 587, 91), 89, "VAATA:", 550),
    _gp("gamepad-hint-b-tool", (598, 10, 672, 25), 23, "KASUTA:", 635),
    # every Latin variant (and ru-RU) draws a letter pixel at (642, 86): ja-JP shows it is text
    _gp("gamepad-hint-b-menu", (598, 76, 672, 91), 89, "MENÜÜ:", 635, CM_LANGS + ("ja-JP",), gamepad_menu_letter),
]


# --- quest log NEW! / DONE labels (Cursors) -------------------------------------------------------------------
# Dark 5-row letters on two gradient buttons (orange NEW!, green DONE). Letters from the other button are
# re-mixed from its row backgrounds and ink to this one's ("blend"). fr redraws the bottom row, so it is not
# used as a source.

JN_LANGS = LATIN + ("zh-CN",)  # zh-CN: a few letter pixels are shared by every Latin variant
NEW_BOX, DONE_BOX, JN_BASE = (319, 412, 338, 417), (343, 412, 362, 417), 416
DONE_WIDE = (342, 412, 363, 417)  # the whole inside of the DONE button


def _jn(lang: str, box, word: str) -> Src:
    return Src(CURSORS, lang, box, word, JN_BASE, langs=JN_LANGS, banded=True)


def journal_letter(cut: Cutter, ch: str) -> Letter:
    de_new = _jn("de-DE", NEW_BOX, "NEU!")
    de_done = _jn("de-DE", DONE_BOX, "FERTIG")
    hu_done = _jn("hu-HU", DONE_BOX, "KéSZ")
    pt_new = _jn("pt-BR", NEW_BOX, "NOVO")
    pt_done = _jn("pt-BR", DONE_BOX, "OK")
    it_done = _jn("it-IT", DONE_BOX, "FATTO")
    tr_done = _jn("tr-TR", DONE_BOX, "?MAM")  # ? = "TA", drawn touching
    E = cut.letter(de_done, "E")
    table = {
        "U": lambda: cut.letter(de_new, "U"),
        "!": lambda: cut.letter(de_new, "!"),
        "S": lambda: cut.letter(hu_done, "S"),
        "O": lambda: cut.letter(pt_done, "O"),
        "K": lambda: cut.letter(pt_done, "K"),
        "V": lambda: cut.letter(pt_new, "V"),
        "A": lambda: cut.letter(it_done, "A"),
        "I": lambda: cut.letter(de_done, "I"),
        "M": lambda: cut.letter(tr_done, "M"),
        # L: the E's stem and bottom bar
        "L": lambda: union((part(E, cols=(0, 1)), 0, 0), (part(E, rows=(0, 1)), 0, 0)),
    }
    return need(table, ch)()


def done_letter(cut: Cutter, ch: str) -> Letter:
    """The journal letters with a cleaner M for VALMIS."""
    if ch != "M":
        return journal_letter(cut, ch)
    M = journal_letter(cut, "M")
    stem = part(M, cols=(3, 4))  # tr's right stem, solid ink
    # M: tr's 4 px M (a shaded pixel breaks its left stem) redrawn from its own ink pixels: two solid stems and
    # a V of two diagonals, one pixel each, from the tops of the stems down to the second row, where they meet
    # (owner, 2026-12-08: the old V went back up beside the right stem, so the M had only a left diagonal)
    v = part(M, cols=(1, 2), rows=(-3, -2))
    return union((stem, -3, 0), (stem, 0, 0), (v, 0, 0), (v, 1, 0))


JOURNAL = [
    TextArea("journal-new", CURSORS, NEW_BOX, JN_BASE, "UUS!", journal_letter, banded=True, recolour="blend",
             langs=JN_LANGS, centre=328.5, context=(312, 405, 370, 424)),
    # VALMIS with every gap needs 21 px: the whole inside of the button, V and S against its frame (owner's choice
    # over a tighter 19 px layout); clear="text" keeps the frame's corner highlights the letters don't cover, and
    # the row colours come from the 19 px letter area (the highlights would win the vote in row 412).
    TextArea("journal-done", CURSORS, DONE_WIDE, JN_BASE, "VALMIS", done_letter, banded=True, clear="text", bg_box=DONE_BOX,
             recolour="blend", langs=JN_LANGS, centre=352.5, context=(312, 405, 370, 424),
             note="VALMIS (owner, 2026-12-06): 1 px gaps, V and S against the frame; M redrawn from tr's"),
]


# --- options key rebind SET button (Cursors) ---------------------------------------------------------------------

SET_BOX, SET_BASE = (296, 431, 313, 437), 436


def set_letter(cut: Cutter, ch: str) -> Letter:
    en = Src(CURSORS, "en", SET_BOX, "SET", SET_BASE)
    pt = Src(CURSORS, "pt-BR", SET_BOX, "AJUST", SET_BASE - 1)   # pt letters are a row shorter; base on top
    hu = Src(CURSORS, "hu-HU", SET_BOX, "MÓD", SET_BASE)
    S, E = cut.letter(en, "S"), cut.letter(en, "E")
    stem = part(E, cols=(0, 1))
    corner = part(S, cols=(0, 1), rows=(-5, -4))  # the S's shaded top-left corner
    table = {
        "S": lambda: S,
        "E": lambda: E,
        "T": lambda: cut.letter(en, "T"),
        # A: pt's A is a row shorter than en's S and E, so it is built from en's E: two stems, the top bar
        # between them with the S's shaded corners, and the middle bar one row lower as the crossbar
        "A": lambda: union((stem, 0, 0), (stem, 3, 0), (part(E, cols=(1, 3), rows=(-5, -4)), 0, 0),
                           (part(E, cols=(1, 3), rows=(-3, -2)), 0, 1), (corner, 0, 0), (corner, 3, 0)),
        "U": lambda: cut.letter(pt, "U"),
        "M": lambda: cut.letter(hu, "M"),
        "D": lambda: cut.letter(hu, "D"),
    }
    return need(table, ch)()


OPTIONS_SET = TextArea("options-set", CURSORS, SET_BOX, SET_BASE, "SEA", set_letter, centre=304.5,
                       langs=LATIN[:-2] + ("hu-HU",), context=(290, 425, 320, 443),
                       note="SEA (owner, 2026-12-06): S and E from en, A built from en's E and S strokes")


AREAS: list[TextArea] = [*WEEKDAYS, HELP_WANTED, *DAY1_HINTS, *GAMEPAD_HINTS, *JOURNAL, OPTIONS_SET]

# --- season names (Cursors) -------------------------------------------------------------------------------------
# A joined script with a translucent drop shadow, one colour per season; the letters touch, so they are cut by
# column ranges. The 5-row hand of en/de/es (fr's Hiver has the same size); T and l from hu's Tél (same capital
# height). v and i come from es's Invierno (a pointed v, an i with its dot), a from es's Primav.

SEASON_BOXES = {"spring": (188, 438, 220, 447), "summer": (220, 437, 254, 447),
                "fall": (188, 447, 220, 458), "winter": (220, 447, 254, 458)}
SEASON_BASE = {"spring": 445, "summer": 445, "fall": 454, "winter": 455}


def season_letter(cut: Cutter, ch: str) -> Letter:
    def s(lang, word, season):
        return Src(CURSORS, lang, SEASON_BOXES[season], word, SEASON_BASE[season], ink_only=True)
    summer = s("en", "Summer", "summer")
    spring = s("en", "Spring", "spring")
    herbst = Src(CURSORS, "de-DE", SEASON_BOXES["fall"], "Herbst", 453, ink_only=True)
    fruehling = Src(CURSORS, "de-DE", SEASON_BOXES["spring"], "Frühling", 444, ink_only=True)
    sommer = s("de-DE", "Sommer", "summer")
    invierno = Src(CURSORS, "es-ES", SEASON_BOXES["winter"], "Invierno", 454, ink_only=True)
    primav = Src(CURSORS, "es-ES", SEASON_BOXES["spring"], "Primav.", 445, ink_only=True)
    tel = s("hu-HU", "Tél", "winter")
    u = cut.columns(summer, 225, 229)
    o = cut.columns(sommer, 225, 229)
    m_stem = part(cut.columns(sommer, 229, 235), cols=(0, 2), rows=(-3, 1))  # 4 rows of the m's left stem
    a = union((o, 0, 0), (m_stem, 2, 0))
    b = cut.columns(herbst, 202, 207)
    b_stem = part(b, cols=(0, 2))                          # 6 rows
    s_diag = part(cut.columns(herbst, 207, 211), rows=(-3, 0))  # the s's middle: a 3-row "\\"
    s_up = union(*[(part(s_diag, rows=(y, y + 1)), 0, -2 * y - 4) for y in (-3, -2, -1)])  # flipped: "/"
    table = {
        "S": lambda: cut.columns(summer, 221, 225),
        "u": lambda: u,
        "e": lambda: cut.columns(summer, 241, 246),
        "i": lambda: cut.columns(invierno, 232, 234),
        # g: Spring's, without its faint shadow pixels (alpha under 50): ranked onto the autumn colours they came
        # out as leaf orange under the g
        "g": lambda: Letter(Glyph({p: c for p, c in cut.columns(spring, 213, 218).glyph.px.items() if c[3] >= 50}),
                            cut.columns(spring, 213, 218).src),
        "s": lambda: cut.columns(herbst, 207, 211),
        "v": lambda: cut.columns(invierno, 228, 232),
        # T: hu's Tél; the end of its bar shares columns with the é
        "T": lambda: union((cut.columns(tel, 229, 233), 0, 0), (cut.columns(tel, 233, 235, 449, 451), 4, 0)),
        "l": lambda: cut.columns(tel, 238, 242),  # Talv's l: hu's (Tél), with its foot curling right
        "a": lambda: cut.columns(primav, 208, 212),
        # ü: the u with the dots of de's Frühling, one empty row above it as there
        "ü": lambda: accent(u, union((cut.columns(fruehling, 198, 202, 439, 440), 0, -1))),
        # d: de's o (Sommer) closed with the m's stem on the right, the stem up to the capitals
        "d": lambda: union((a, 0, 0), (m_stem, 2, -3)),
        # K: de's b stem (one row taller) with the middle of the s as the lower leg and, flipped, the upper arm
        "K": lambda: union((b_stem, 0, 0), (part(b_stem, rows=(-5, -4)), 0, -1), (s_up, 2, -3), (s_diag, 2, 1)),
    }
    return need(table, ch)()


# Suvi is short: set with en's one empty column between letters (Summer's u, m, m have it) and centred in its
# box; the white birds above it move to the sides, as fr (Été), pt and hu move them for their words: the single
# bird to the left end, the pair to the right end, clear of the S and the i's dot (owner approved).
# zh-CN: every Latin variant happens to draw a few letter pixels at the same place (e.g. (227, 442) in summer,
# (210, 442) in spring); without it they count as frame and an English pixel stays next to the Estonian word.
SEASON_LANGS = LATIN + ("zh-CN",)
SUMMER_PAIR, SUMMER_SINGLE = (233, 438, 240, 440), (243, 438, 246, 440)
# Fall's two big leaves (2x2, a dark and a light orange) lose their dark pixels to the ink clear (the dark orange
# counts as ink); Sügis paints them back from the English art where they are (owner, 2026-12-08: the leaves
# around Sügis should look like the original's). Its small one-pixel leaves stay on the clean base.
FALL_LEAVES = (((189, 447, 191, 449), 0, 0), ((214, 450, 216, 452), 0, 0))
SEASONS = [
    TextArea(f"season-names-{season}", CURSORS, SEASON_BOXES[season], SEASON_BASE[season], et, season_letter,
             clear="ink", recolour="rank", spacing=0, langs=SEASON_LANGS, context=(184, 434, 256, 460),
             moves=FALL_LEAVES if season == "fall" else ())
    for season, et in (("spring", "Kevad"), ("fall", "Sügis"), ("winter", "Talv"))
]
SEASONS.insert(1, TextArea(
    "season-names-summer", CURSORS, SEASON_BOXES["summer"], SEASON_BASE["summer"], "Suvi", season_letter,
    clear="box", recolour="rank", spacing=1, centre=237, langs=SEASON_LANGS, context=(184, 434, 256, 460),
    moves=((SUMMER_PAIR, 14, 0), (SUMMER_SINGLE, -22, 0)),
    note="Centred, birds moved to the ends (as fr/pt/hu move them); owner approved, 2026-12-06."))
AREAS += SEASONS


# Phase A areas shipped as a copy of an official variant (make_textures.VARIANT_PATCHES): file -> (id, note)
VARIANT_COPIES = {
    "CursorsMailNew.png": ("mail-new", ("fr-FR and it-IT replace the word with a wordless '!'; copied like the "
                                        "skip button")),
}

# --- health letter (Cursors): T for tervis (owner, 2026-12-06) -------------------------------------------------
# No variant draws a T, so it is drawn: each pattern uses only colours picked from the English H next to it
# (outline, shadow, shading, highlight), the stem shaded like the H's stems and the bar like its crossbar.
# The gold coin keeps its G by owner decision (the texts write gold as "g"), so it has no patch.
HEALTH_T = [
    DrawnArea("health-letter-small", CURSORS, (271, 410, 277, 417), (271, 410), (
        "adaada",
        "dffffd",
        "ddffdd",
        "ddffdd",
        "ddffdd",
        "ddffdd",
        "adaada",
    ), {"a": (271, 410), "d": (268, 410), "f": (272, 411)}, word="T", context=(250, 404, 286, 423),
        note="Health bar (small): T drawn in the H's colours."),
    DrawnArea("health-letter-large", CURSORS, (17, 412, 31, 426), (17, 412), (
        ".aaaaaaaaaaaaa",
        "bcgdddddddddfa",
        "bcghhhhhhhhdea",
        "bcgggggggghhda",
        "bcccacghdaaaaa",
        "bbbbbcghdabbb.",
        "....bcghda....",
        "....bcghda....",
        "....bcghda....",
        "....bcghda....",
        "....bcgdea....",
        "....bcgefa....",
        "....bcccaa....",
        "....bbbbb.....",
    ), {"a": (18, 412), "b": (17, 413), "c": (18, 413), "d": (19, 413), "e": (20, 413), "f": (21, 413),
        "g": (19, 414), "h": (20, 415)}, word="T", context=(0, 404, 40, 432),
        note="Health letter (large): T drawn in the H's colours; stem shaded like the H's stems."),
    DrawnArea("health-letter-icon", CURSORS, (0, 438, 10, 448), (0, 438), (
        "dddddddddd",
        "deeeeeeeed",
        "deefgfeeed",
        "ddddefdddd",
        "...defd...",
        "...defd...",
        "...degd...",
        "...defd...",
        "...defd...",
        "...dddd...",
    ), {"d": (0, 438), "e": (1, 439), "f": (2, 439), "g": (2, 440)}, word="T", context=(0, 432, 24, 452),
        note="Health letter (10x10): T drawn in the H's colours."),
]
AREAS += HEALTH_T

# Phase A areas left for the owner: none at the moment (journal DONE and options SET are TextAreas with
# ``owner`` alternatives). id -> (asset, box, reason, alternatives as (label, source, preview box or None)):
# source is a variant whose pixels show it ("en" = keep the English letter), a function returning the whole
# sheet with the option drawn, or None when the letter would have to be drawn by hand (no preview).
PENDING: dict[str, tuple] = {}

# --- later phases (one module each; only owner-decided areas) ------------------------------------------------
import image_areas_b  # noqa: E402
import image_areas_c  # noqa: E402
import image_areas_d  # noqa: E402
import image_areas_e  # noqa: E402

AREAS += image_areas_b.AREAS + image_areas_c.AREAS + image_areas_d.AREAS + image_areas_e.AREAS

# Issue #81: every shipped area is drawn on its clean base (tools/image_clean_inpack.py removes the English letters,
# keeping the decorations) instead of clearing the English itself, so the pack is rebuilt from clean base + recipe.
for _area in AREAS:
    if not _area.owner:
        _area.on_clean = True
