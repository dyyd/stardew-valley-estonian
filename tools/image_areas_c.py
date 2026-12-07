"""Phase C image text areas (notes/images.json): signs on map tilesheets (#27).

Only owner-decided areas (``~/sdvet/images/decisions.json``, action "translate") are recipes here; the rest are
candidates on the review page (tools/image_candidates.py). Seasonal tilesheets get one area per season, each
cutting its letters from that season's own variants (the colours differ per season).
Coordinates are absolute pixels of the vanilla asset; boxes are (x0, y0, x1, y1) with exclusive ends.
"""

from __future__ import annotations

from image_text import Cutter, DrawnArea, Letter, Src, TextArea, part, union

SEASONS = ("spring", "summer", "fall", "winter")


def need(table: dict, ch: str):
    if ch not in table:
        from make_textures import TextureError
        raise TextureError(f"no recipe for {ch!r}")
    return table[ch]


# --- cinema ticket booth sign TICKETS -> PILETID (Maps/<season>_town) -------------------------------------------
# Bold capitals with a dark outline, 10 rows, 1 px apart. en draws the I with serifs (8 px), fr the L, es the
# R. No variant has a P or D: P is fr's B top half (bowl) on its own stem, D is fr's B with the waist rows
# replaced by the straight rows above and below it.

TIX_BOX, TIX_BASE = (194, 998, 254, 1008), 1007
TIX_BG = (202, 1003)  # the sign's purple between T and I


def tix_letter(asset: str):
    def f(cut: Cutter, ch: str) -> Letter:
        en = Src(asset, "en", TIX_BOX, "TICKETS", TIX_BASE, bg_at=TIX_BG)
        fr = Src(asset, "fr-FR", TIX_BOX, "BILLETS", TIX_BASE, bg_at=TIX_BG)
        B = cut.letter(fr, "B")
        stem = part(B, cols=(0, 4), rows=(-3, -2))           # "1221": the stem and its outline
        table = {
            "T": lambda: cut.letter(en, "T"),
            "I": lambda: cut.letter(en, "I"),
            "E": lambda: cut.letter(en, "E"),
            "L": lambda: cut.letter(fr, "L"),
            # P: B's rows down to the bowl's bottom, then the bare stem (outline under the bowl from B's top
            # outline) and B's bottom outline cut to the stem
            "P": lambda: union((part(B, rows=(-9, -3)), 0, 0), (stem, 0, 0), (stem, 0, 1), (stem, 0, 2),
                               (part(B, cols=(1, 4), rows=(-9, -8)), 3, 6), (part(B, cols=(0, 4), rows=(0, 1)), 0, 0)),
            # D: B's top and bottom, the straight rows (-7, -6) repeated over its waist (-5, -4)
            "D": lambda: union((part(B, rows=(-9, -5)), 0, 0), (part(B, rows=(-7, -5)), 0, 2),
                               (part(B, rows=(-3, 1)), 0, 0)),
        }
        return need(table, ch)()
    return f


# --- cinema marquee MOVIES -> KINO (Maps/<season>_town) -----------------------------------------------------------
# Serif capitals, 16 rows with a pink shade. K is ru's К (the same serif hand, its baseline a row higher), I and O
# hu's (MOZI), N it's (CINEMA). Centred as ru centres КИНО.

KINO_BOX, KINO_BASE = (94, 1055, 179, 1072), 1071


def kino_letter(asset: str):
    def f(cut: Cutter, ch: str) -> Letter:
        hu = Src(asset, "hu-HU", KINO_BOX, "<MOZI>", KINO_BASE)     # < > the wavy lines either side
        it = Src(asset, "it-IT", KINO_BOX, "CINEMA", KINO_BASE)
        ru = Src(asset, "ru-RU", KINO_BOX, "КИНО", KINO_BASE - 1)
        table = {
            "K": lambda: cut.letter(ru, "К"),
            "I": lambda: cut.letter(hu, "I"),
            "N": lambda: cut.letter(it, "N"),
            "O": lambda: cut.letter(hu, "O"),
        }
        return need(table, ch)()
    return f


# --- sewer plate SEWER -> RENTSEL (Maps/<season>_town; no text in winter) --------------------------------------
# Engraved plate: dark strokes with a light bevel left of the stems and under the letters; the letters touch
# through the bevel, so they are cut at the ink's empty columns (Src.by_ink) and read straight off the plate
# (Src.plain). R, E, S from en, N from it (FOGNE; given the bevel column left of its stem that en's W has),
# T from pt (ESGOTO); L is en's E without its top and middle bars. 29 px: the whole inside of the plate.

SEWER_BOX, SEWER_BASE = (258, 10, 287, 20), 18


def sewer_letter(asset: str):
    def f(cut: Cutter, ch: str) -> Letter:
        def s(lang, word, top=10):
            return Src(asset, lang, (258, top, 287, 20), word, SEWER_BASE, by_ink=True, plain=True)
        en = s("en", "SEWER")
        W = cut.letter(en, "W")
        E = cut.letter(en, "E", 1)
        bevel = part(W, cols=(0, 1), rows=(-6, 0))            # W's bevel column left of its stem
        table = {
            "R": lambda: cut.letter(en, "R"),
            "E": lambda: cut.letter(en, "E", 1),
            "S": lambda: cut.letter(en, "S"),
            "N": lambda: union((bevel, 0, 0), (cut.letter(s("it-IT", "FOGNE"), "N"), 1, 0)),
            "T": lambda: cut.letter(s("pt-BR", "ESGOTO"), "T"),
            # L: en E's stem (with its bevel) and bottom bar, so it is as tall as the other letters (tr's L from
            # LAĞIM is a row shorter: owner, 2026-12-07)
            "L": lambda: union((part(E, cols=(0, 2)), 0, 0), (part(E, rows=(0, 2)), 0, 0)),
        }
        return need(table, ch)()
    return f


# --- railroad crossing RR -> RT (Maps/<season>_outdoorsTileSheet) ------------------------------------------------
# 3x4 letters either side of the crossbuck. Only the right R changes: a T in the R's own colours (stem and bar
# one pixel wide like the R's strokes, the sign's yellow around it). No variant draws a T here.

def rt_area(season: str) -> DrawnArea:
    asset = f"Maps/{season}_outdoorsTileSheet"
    return DrawnArea(f"sign-railroad-{season}", asset, (187, 294, 190, 298), (187, 294),
                     ("iii", "yiy", "yiy", "yiy"), {"i": (187, 294), "y": (188, 295)}, word="RT", opaque=True,
                     context=(172, 285, 196, 320), note="RT = raudtee (owner, 2026-12-07)")


# --- Desert Festival CHALLENGE -> VÄLJAKUTSE (Maps/desert_festival_tilesheet_text) -------------------------------
# A 3 px wide, 9-row hand on a transparent sheet: one ink colour, rounded corners in a darker shade (C, A).
# en has only C H A L E N G, so every other letter is drawn in its strokes and colours: V, J, K, U, T, S as
# 3 px letters; A, L and E exactly as en draws them; Ä is en's A with two dots one empty row above. 10 letters
# 1 px apart = 39 px, one more than CHALLENGE on each side (the tiles have the room).

CHALLENGE_GLYPHS = {
    "V": ("b.b", "b.b", "b.b", "b.b", "b.b", "b.b", "b.b", "aba", ".b."),
    "Ä": ("aba", "b.b", "b.b", "bbb", "b.b", "b.b", "b.b", "b.b", "b.b"),
    "L": ("b..", "b..", "b..", "b..", "b..", "b..", "b..", "b..", "bbb"),
    "J": ("..b", "..b", "..b", "..b", "..b", "..b", "b.b", "b.b", "abb"),
    "A": ("aba", "b.b", "b.b", "bbb", "b.b", "b.b", "b.b", "b.b", "b.b"),
    "K": ("b.b", "b.b", "b.b", "bb.", "b..", "bb.", "b.b", "b.b", "b.b"),
    "U": ("b.b", "b.b", "b.b", "b.b", "b.b", "b.b", "b.b", "b.b", "aba"),
    "T": ("bbb", ".b.", ".b.", ".b.", ".b.", ".b.", ".b.", ".b.", ".b."),
    "S": ("abb", "b..", "b..", "ba.", ".b.", ".ab", "..b", "..b", "bba"),
    "E": ("bbb", "b..", "b..", "b..", "bb.", "b..", "b..", "b..", "bbb"),
}


def challenge_rows(word: str = "VÄLJAKUTSE") -> tuple[str, ...]:
    """Rows 1..11 of the sign: the dots row, an empty row, then the 9 letter rows."""
    letters = [CHALLENGE_GLYPHS[ch] for ch in word]
    body = tuple(".".join(g[r] for g in letters) for r in range(9))
    width = len(body[0])
    dots = "".join("b.b" if ch == "Ä" else "..." for ch in word)
    dots = ".".join(dots[i * 3:i * 3 + 3] for i in range(len(word)))
    return (dots, "." * width, *body)


CHALLENGE = DrawnArea("sign-desert-festival-challenge", "Maps/desert_festival_tilesheet_text", (4, 1, 43, 12),
                      (4, 1), challenge_rows(), {"a": (5, 3), "b": (6, 3)}, word="VÄLJAKUTSE",
                      context=(0, 0, 48, 16), note="VÄLJAKUTSE (owner, 2026-12-06): drawn in en's strokes")


def _tix(season):
    asset = f"Maps/{season}_town"
    # winter draws the outline of en's letters darker than fr's
    remap = (((49, 10, 17, 255), (37, 16, 23, 255)),) if season == "winter" else ()
    return TextArea(f"sign-cinema-tickets-{season}", asset, TIX_BOX, TIX_BASE, "PILETID", tix_letter(asset),
                    spacing=1, clear="text", remap=remap, bg_at=TIX_BG, context=(190, 990, 258, 1015),
                    note="PILETID (owner, 2026-12-06); P and D built from fr's B")


def _kino(season):
    asset = f"Maps/{season}_town"
    return TextArea(f"sign-cinema-movies-{season}", asset, KINO_BOX, KINO_BASE, "KINO", kino_letter(asset),
                    spacing=3, clear="plate", context=(90, 1050, 183, 1076),
                    note="KINO (owner, 2026-12-06): K from ru, I and O from hu, N from it")


def _sewer(season):
    asset = f"Maps/{season}_town"
    return TextArea(f"sign-sewer-{season}", asset, SEWER_BOX, SEWER_BASE, "RENTSEL", sewer_letter(asset),
                    spacing=0, centre=272.5, kern={("T", "S"): -1}, clear="plate", context=(254, 4, 291, 24),
                    note="RENTSEL (owner, 2026-12-06)")


AREAS = [
    *[_tix(s) for s in SEASONS],
    *[_kino(s) for s in SEASONS],
    *[_sewer(s) for s in ("spring", "summer", "fall")],
    *[rt_area(s) for s in SEASONS],
    CHALLENGE,
]

# Owner-decided texts that do not fit: left for the owner with rendered samples on the review page
# (tools/image_candidates.py), not shipped. region id -> why.
NOT_FITTING = {
    "Maps/FishingDerbyTiles@69,134,54,33": (
        "FORELLI- / VÕISTLUS: 8 bold letters per line need about 58 and 61 px (letters 6-7 px, 2 px apart as "
        "in TROUT / DERBY); the board has 45 px between its side stripes (54 without them). No variant has F, L, "
        "V, S, Õ or a hyphen in this font."),
    "Maps/townInterior@145,434,12,6": (
        "KÖHA: four 3 px letters with 1 px gaps are 15 px; the poster has 12 (FLU and fr MAL use 11), and no "
        "variant draws a K or Ö in this font."),
}
