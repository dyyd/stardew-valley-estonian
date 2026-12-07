"""tools/image_candidates.py (automatic candidate renders for undecided image areas) on tiny synthetic PNGs."""

import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import image_candidates as ic
import image_text as it

BG = (250, 230, 190, 255)
INK = (20, 20, 20, 255)
OUT = (120, 0, 0, 255)

# 3x5 capitals, 1 px apart; "Ü" carries two dots one empty row above
FONT = {
    "A": [".#.", "#.#", "###", "#.#", "#.#"],
    "B": ["##.", "#.#", "##.", "#.#", "##."],
    "C": [".##", "#..", "#..", "#..", ".##"],
    "U": ["#.#", "#.#", "#.#", "#.#", "###"],
    "S": [".##", "#..", ".#.", "..#", "##."],
    "Ê": [".#.", "#.#", "...", "###", "#..", "##.", "#..", "###"],
}
SIZE = (60, 20)
BASE = 12


def draw(word, x0=10, colour=INK, outline=False, leader=None):
    img = Image.new("RGBA", SIZE, BG)
    px = img.load()
    for x in range(SIZE[0]):  # frame
        px[x, 1] = (0, 0, 0, 255)
    x = x0
    for ch in word:
        if ch == " ":
            x += 3
            continue
        rows = FONT.get(ch) or FONT["A"]
        top = BASE - len(rows) + 1
        for dy, row in enumerate(rows):
            for dx, c in enumerate(row):
                if c == "#":
                    px[x + dx, top + dy] = colour
        x += len(rows[0]) + 1
    if outline:
        ink = {(a, b) for a in range(SIZE[0]) for b in range(SIZE[1]) if px[a, b] == colour}
        for a, b in ink:
            for d, e in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (a + d, b + e) not in ink and px[a + d, b + e] == BG:
                    px[a + d, b + e] = OUT
    if leader:
        for lx in range(leader[0], leader[1], 3):
            px[lx, BASE] = INK
    return img


@pytest.fixture
def content(tmp_path):
    d = tmp_path / "S"
    d.mkdir()
    draw("CAB").save(d / "Sign.png")
    draw("BUS SAC", 6).save(d / "Sign.de-DE.png")
    draw("ÊB", 30).save(d / "Sign.fr-FR.png")
    return it.Content(tmp_path)


BOX = (2, 3, 58, 18)
ENTRY = {"en": "CAB", "de": "BUS SAC", "fr": "ÊB", "es": None, "pt": None, "et": "SUBA", "alternatives": None}


def test_harvest_takes_letters_from_every_variant_of_the_line(content):
    lines = ic.harvest(content, "S/Sign", BOX, ENTRY)
    assert len(lines) == 1
    ln = lines[0]
    assert set(ln.glyphs) >= {"C", "A", "B", "U", "S", "Ê"}
    assert ln.base == BASE and ln.spacing == 1 and ln.space == 3
    assert ln.glyphs["A"][0].top == -4  # rows relative to the baseline


def test_render_draws_the_estonian_centred_on_the_english_line(content):
    lines = ic.harvest(content, "S/Sign", BOX, ENTRY)
    c = ic.render_text(content, "S/Sign", BOX, lines, "SUBA")
    assert c.fits and c.missing == ""
    assert c.image.tobytes() == draw("SUBA", 8).tobytes()  # CAB spans 10..20, SUBA (15 px) starts at 8


def test_missing_letters_are_red_boxes_and_accents_are_borrowed(content):
    lines = ic.harvest(content, "S/Sign", BOX, ENTRY)
    c = ic.render_text(content, "S/Sign", BOX, lines, "ŠA")
    assert c.missing == ""
    px = c.image.load()
    # the caron is the circumflex of Ê turned upside down: "#.#" above ".#."
    xs = [x for x in range(SIZE[0]) if px[x, 5] == INK]
    assert xs and all(px[x, 6] != INK for x in xs)
    c = ic.render_text(content, "S/Sign", BOX, lines, "AKA")
    assert c.missing == "K"
    assert any(px == ic.MISSING for px in c.image.getdata())


def test_too_many_missing_letters_give_no_render(content):
    lines = ic.harvest(content, "S/Sign", BOX, ENTRY)
    c = ic.render_text(content, "S/Sign", BOX, lines, "KKKA")
    assert c.failed and c.image is content.image("S/Sign")


def test_outlined_letters_are_cut_by_their_ink(tmp_path):
    d = tmp_path / "S"
    d.mkdir()
    draw("CAB", outline=True).save(d / "Sign.png")
    draw("BUS", 30, outline=True).save(d / "Sign.de-DE.png")
    lines = ic.harvest(it.Content(tmp_path), "S/Sign", BOX, {"en": "CAB", "de": "BUS"})
    assert set(lines[0].glyphs) == {"C", "A", "B", "U", "S"}
    assert OUT in lines[0].glyphs["A"][0].px.values()


def test_form_leader_is_kept_and_follows_the_word(tmp_path):
    d = tmp_path / "S"
    d.mkdir()
    draw("AB", 4, leader=(13, 50)).save(d / "Sign.png")
    draw("CAB", 20, leader=(34, 50)).save(d / "Sign.de-DE.png")
    content = it.Content(tmp_path)
    lines = ic.harvest(content, "S/Sign", BOX, {"en": "AB", "de": "CAB"})
    assert ic.leader_dots(lines[0])[:3] == (BASE, 3, 13)
    c = ic.render_text(content, "S/Sign", BOX, lines, "CABA")  # columns 4..18
    px = c.image.load()
    dots = [x for x in range(19, 52) if px[x, BASE] == INK]
    assert dots and dots[0] >= 18 + 3 and dots[-1] == 49


def test_candidate_texts_drop_notes_and_keep_options():
    e = {"et": "PILETID", "alternatives": ["PILETID", "PILETIKASSA (smaller letters)", "keep TICKETS", "KASSA"]}
    assert ic.candidate_texts(e) == ["PILETID", "PILETIKASSA", "keep TICKETS"]
    assert ic.candidate_texts({"et": "(use the wordless international art)", "alternatives": None}) == [
        "use the wordless international art"]
