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
    c = ic.render_text(content, "S/Sign", BOX, lines, "A«A")
    assert c.missing == "«"
    assert any(px == ic.MISSING for px in c.image.getdata())


def test_letters_no_variant_has_are_built_in_the_line_style(content):
    lines = ic.harvest(content, "S/Sign", BOX, ENTRY)
    c = ic.render_text(content, "S/Sign", BOX, lines, "KÕKA")
    assert not c.failed and c.missing == ""
    assert "K drawn" in c.made and any("Õ" in m for m in c.made)
    px = c.image.load()
    drawn = {(x, y) for x in range(SIZE[0]) for y in range(SIZE[1]) if px[x, y] == INK}
    assert drawn and max(y for _, y in drawn) == BASE  # on the line's baseline
    assert min(y for _, y in drawn if y >= BASE - 4) == BASE - 4  # K as tall as the capitals
    assert not any(px[x, y] == ic.MISSING for x in range(SIZE[0]) for y in range(SIZE[1]))


def test_unpaired_english_lines_still_render(tmp_path):
    d = tmp_path / "S"
    d.mkdir()
    draw("CAB").save(d / "Sign.png")
    draw("BUS", 30).save(d / "Sign.de-DE.png")
    content = it.Content(tmp_path)
    # the wording has two lines but the art one: lines are not paired, letters are drawn in the art's style
    lines = ic.harvest(content, "S/Sign", BOX, {"en": "CA / XB", "de": "BUS"})
    assert len(lines) == 1 and lines[0].raw
    c = ic.render_text(content, "S/Sign", BOX, lines, "OK")
    assert not c.failed and c.made


def test_font_labels_find_the_english_and_reset_it(tmp_path, monkeypatch):
    import game_fonts as gf
    font = gf.GameFont("Test", {ch: {(x, y - 4): INK for y, row in enumerate(rows) for x, v in enumerate(row)
                                     if v == "#"} for ch, rows in FONT.items() if len(rows) == 5}, space=3)
    monkeypatch.setattr(gf, "load_cached", lambda root: [font])
    d = tmp_path / "S"
    d.mkdir()
    draw("CAB SAC").save(d / "Sign.png")
    content = it.Content(tmp_path)
    labels = ic.font_labels(content, "S/Sign", BOX, {"en": "CAB SAC"})
    assert [lb.text for lb in labels] == ["CAB SAC"]
    c = ic.font_render(content, "S/Sign", BOX, labels, {"en": "CAB SAC"}, "BUS")
    assert c.fonts == ["Test"] and c.fits
    assert c.image.tobytes() == draw("BUS", 18).tobytes()  # CAB SAC spans 10..35, BUS (11 px) centred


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
    assert ic.candidate_texts(e) == ["PILETID", "PILETIKASSA", "keep TICKETS", "KASSA"]
    assert ic.candidate_texts({"et": "(use the wordless international art)", "alternatives": None}) == [
        "use the wordless international art"]


def test_phase_e_rows_are_undecided_rows_and_decided_ones_that_do_not_fit():
    def row(rid, phase, en, kind="text"):
        return {"entry": {"kind": kind, "en": en, "what": en, "alternatives": ["X"]}, "phase": phase,
                "regions": [{"id": rid, "asset": rid.split("@")[0], "rect": [0, 0, 1, 1]}]}
    rows = [row("A@1", "A", "weekday"), row("B@1", "B", "Bus"), row("C@1", "C", "SHOP", kind="brand"),
            row("Maps/townInterior@145,434,12,6", "C", "FLU"), row("D@9", "D", "TUBLI")]
    decisions = {"Maps/townInterior@145,434,12,6": {"text": "KÖHA"}, "D@9": {"text": "TUBLI!"}}
    got = ic.e_rows(rows, decisions)
    assert [r["entry"]["en"] for r in got] == ["Bus", "FLU"]
    flu = got[1]
    assert flu["old_phase"] == "C" and flu["decided"] == "KÖHA" and flu["entry"]["et"] == "KÖHA"
    assert flu["entry"]["alternatives"][-1] == "X" and "GRIPP" in flu["entry"]["alternatives"]



def test_phase_e_leaves_out_the_cards_the_owner_restarted():
    rid = "LooseSprites/JunimoNote@519,288,60,15"  # tools/image_superseded.py
    row = {"entry": {"kind": "text", "en": "PURCHASE", "what": "button"}, "phase": "B",
           "regions": [{"id": rid, "asset": rid.split("@")[0], "rect": [0, 0, 1, 1]}]}
    assert ic.e_rows([row], {}) == []


def test_wrap_balances_rows_by_width():
    assert ic._wrap("Liiguta kursorit menüüs", 3) == ["Liiguta", "kursorit", "menüüs"]
    assert ic._wrap("Kasuta tööriista", 2) == ["Kasuta", "tööriista"]
    assert ic._wrap("Liiguta kursorit menüüs", 2) == ["Liiguta", "kursorit menüüs"]  # 15 < 16 letters
    assert ic._wrap("Päevik", 3) == ["Päevik"]
