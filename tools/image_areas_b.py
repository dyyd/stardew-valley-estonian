"""Phase B image text areas (notes/images.json): bundle notes and the Joja Community Development form.

Only areas with an owner decision (``~/sdvet/images/decisions.json``, action "translate") are recipes here;
undecided ones are rendered as candidates by ``tools/image_candidates.py`` and never shipped.
Coordinates are absolute pixels of the vanilla asset; boxes are (x0, y0, x1, y1) with exclusive ends.
"""

from __future__ import annotations

from image_text import Cutter, Letter, Src, TextArea, part, union

JOJA_FORM = "LooseSprites/JojaCDForm"


def need(table: dict, ch: str):
    if ch not in table:
        from make_textures import TextureError
        raise TextureError(f"no recipe for {ch!r}")
    return table[ch]


# --- Joja form lines (JojaCDForm) -----------------------------------------------------------------------------
# One-colour pixel font, no anti-aliasing: capitals and ascenders 10 rows, x-height 6, letters 2 empty columns
# apart, a dotted leader (every 3rd column) up to the price. en and tr-TR draw the same lowercase (tr: Köprü
# gives ö and p); hu-HU's k is the same hand with a 2-row shorter stem.

def _form(lang: str, x0: int, y0: int, x1: int, y1: int, base: int) -> Src:
    return Src(JOJA_FORM, lang, (x0, y0, x1, y1), "?", base)


def form_letter(cut: Cutter, ch: str) -> Letter:
    en_mine = _form("en", 172, 57, 240, 72, 68)       # Minecarts
    en_bus = _form("en", 23, 57, 80, 72, 68)          # Bus
    en_bridge = _form("en", 23, 87, 80, 102, 98)      # Bridge
    en_panning = _form("en", 23, 117, 80, 132, 128)   # Panning
    tr_bridge = _form("tr-TR", 23, 87, 80, 102, 98)   # Köprü
    hu_mine = _form("hu-HU", 172, 57, 240, 72, 68)    # Csillék
    P = cut.columns(en_panning, 24, 31)
    k = cut.columns(hu_mine, 204, 208)
    o_dots = part(cut.columns(tr_bridge, 32, 37), rows=(-7, -6))   # tr ö's dots, columns 1 and 3
    a = cut.columns(en_mine, 208, 214)
    table = {
        # R: en's P with the lower leg of hu's k (the diagonal out to the baseline) under its bowl
        "R": lambda: union((P, 0, 0), (part(k, cols=(1, 4), rows=(-3, 1)), 2, 0)),
        "ö": lambda: cut.columns(tr_bridge, 32, 37),
        "p": lambda: cut.columns(tr_bridge, 39, 44),
        "a": lambda: a,
        # k: hu's k with its stem 2 rows taller, as high as en's d
        "k": lambda: union((k, 0, 0), (part(k, cols=(0, 1), rows=(-7, -5)), 0, -2)),
        # ä: en's a with tr ö's dots over its bowl
        "ä": lambda: union((a, 0, 0), (o_dots, 0, 0)),
        "r": lambda: cut.columns(en_mine, 216, 221),
        "u": lambda: cut.columns(en_bus, 33, 39),
        "d": lambda: cut.columns(en_bridge, 43, 49),
    }
    return need(table, ch)()


AREAS: list[TextArea] = [
    # Minecarts -> Rööpakärud (owner decided RÖÖPAKÄRUD; sentence case like the other form lines, owner's casing
    # rule). Longer than Minecarts, so the leader starts later; it still ends at the price.
    TextArea("joja-form-minecarts", JOJA_FORM, (172, 57, 272, 72), 68, "Rööpakärud", form_letter, spacing=2,
             left=173, leader=(68, 3, 270), context=(168, 50, 316, 80),
             note="Rööpakärud (owner: RÖÖPAKÄRUD; sentence case as the form's other lines)"),
]
