"""tools/font_audit.py: which characters each game font can draw, and which shipped texts break that."""

import importlib.util
import json
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("font_audit", ROOT / "tools" / "font_audit.py")
fa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fa)


def sheet(chars, width=128, rows=40):
    """A SpriteText-like sheet with a visible pixel in the cell of each char in `chars`."""
    img = Image.new("RGBA", (width, rows * 16), (0, 0, 0, 0))
    for c in chars:
        n = fa.spritetext_cell(c)
        img.putpixel((n * 8 % width + 3, n * 8 // width * 16 + 8), (255, 255, 255, 255))
    return img


def test_spritetext_cell_mapping_follows_the_game():
    assert fa.spritetext_cell("A") == ord("A") - 32
    assert fa.spritetext_cell("õ") == 0xF5 - 32
    assert fa.spritetext_cell("–") == 464 and fa.spritetext_cell("’") == 104
    assert fa.spritetext_cell("А") == 0x410 - 32 - 528  # Cyrillic block is shifted down the sheet


def test_spritetext_chars_needs_a_visible_cell_inside_the_texture():
    img = sheet("Aõ–")  # 128 px wide: 16 cells per row, 40 rows = cells 0..639
    got = fa.spritetext_chars(img, "Aõ–šB „…")
    assert got == {"A", "õ", "–", " "}  # š: empty cell; B: empty; „ and …: far outside the texture


def test_spritefont_chars_reads_the_character_list(tmp_path):
    (tmp_path / "Fonts").mkdir()
    (tmp_path / "Fonts" / "SmallFont.json").write_text(
        json.dumps({"DefaultCharacter": "*", "Characters": ["a", "õ", "—"]}), encoding="utf-8")
    assert fa.spritefont_chars(tmp_path, "SmallFont") == {"a", "õ", "—"}


def fonts(spritefont, spritetext):
    return {**{f: set(spritefont) for f in fa.SPRITEFONTS}, **{f: set(spritetext) for f in fa.SPRITETEXT}}


def test_audit_errors_for_spritefonts_and_warns_for_spritetext_only():
    latin = "Marnietlu o"
    f = fonts(latin + '"', latin)
    rows = [
        ("A", "1", "Marnie's Ranch", "Marnie rantšo"),   # š missing everywhere -> error
        ("A", "2", "Marnie's Ranch", "Marnie talu"),     # fine
        ("A", "3", "x", '"Marnie"'),                     # " missing in SpriteText only -> warning
        ("A", "4", "Gőz", "Gőz talu"),                   # G, ő, z are in the English line too -> not ours
        ("A", "5", "a\nb", "Marnie\ntalu"),              # line breaks are layout
    ]
    errors, warnings = fa.audit(rows, f)
    assert [e[1] for e in errors] == ["1"]
    assert errors[0][3] == {font: ["š"] for font in fa.SPRITEFONTS}
    assert [w[1] for w in warnings] == ["3"]
    assert warnings[0][3] == {font: ['"'] for font in fa.SPRITETEXT}


def test_glyph_table_marks_missing_characters():
    table = fa.glyph_table(fonts("õ", "õš"), "õš")
    lines = table.splitlines()
    assert lines[1].startswith("SpriteFont1") and "yes" in lines[1] and "NO" in lines[1]
    assert lines[-1].startswith("font_colored") and "NO" not in lines[-1]
