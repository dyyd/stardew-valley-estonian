"""tools/image_clean.py (clean bases of the phase E image areas): recipe structure, and the operations on tiny
synthetic sheets."""

import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import image_areas_e as ae
import image_clean as ic
import image_text as it

BG = (200, 180, 120, 255)
ART = (90, 60, 30, 255)
INK = (10, 10, 10, 255)
INK2 = (240, 240, 240, 255)


# --- recipe structure -----------------------------------------------------------------------------------------


def test_every_problem_area_has_a_recipe():
    regions = ic.by_region()
    problems = set(ae.UNUSABLE) | set(ae.NOTHING_FITS)
    assert len(problems) == 71
    assert not set(ae.UNUSABLE) & set(ae.NOTHING_FITS)
    assert problems <= set(regions), sorted(problems - set(regions))


def test_recipes_are_unique_and_well_formed():
    rs = ic.recipes()
    assert len({(r.region, r.variant) for r in rs}) == len(rs)
    assert len({r.name for r in rs}) == len(rs)
    for r in rs:
        x0, y0, x1, y1 = r.rect
        assert x0 < x1 and y0 < y1, r.region
        assert r.ops, r.region
        assert all(callable(getattr(op, "apply", None)) for op in r.ops), r.region
        assert isinstance(r.uncertain, str) and isinstance(r.impossible, str)
        assert "/" not in r.name
        for op in r.ops:
            box = getattr(op, "box", None)
            if isinstance(box, tuple) and len(box) == 4:
                assert box[0] < box[2] and box[1] < box[3], (r.region, op)


def test_every_area_in_the_pack_has_a_clean_base():
    """Issue #81: every region of every in-pack card (data/translations/images.json) has a clean base, and every
    shipped text area draws on it. The 32 cards of the text-area recipes have theirs in image_clean_inpack; the
    owner's picks (tools/image_picks.py) draw on the clean bases of the E2 pages (image_clean.recipes())."""
    import json

    import image_areas
    import image_clean_inpack as ip
    import image_picks

    images = json.loads((ROOT / "data" / "translations" / "images.json").read_text(encoding="utf-8"))["areas"]
    in_pack = {cid for cid, e in images.items() if e["status"] == "in_pack"}
    regions = {g for cid in in_pack for g in [cid, *(images[cid].get("regions") or [])]}
    assert len(in_pack) == 32 + len(image_picks.PICKS)
    assert set(image_picks.PICKS) <= in_pack
    have = {r.region for r in ip.RECIPES} | {r.region for r in ic.recipes() if not r.variant}
    assert sorted(regions - have) == []
    assert all(a.on_clean for a in image_areas.AREAS if not a.owner)
    assert all(r.uncertain for r in ip.RECIPES if r.asset == "LooseSprites/Movies")


def test_groups_cover_their_sheets():
    for r in ic.recipes():
        assert r.asset.startswith(("LooseSprites/", "Maps/", "Minigames/")), r.region


# --- operations on synthetic sheets ----------------------------------------------------------------------------


def sheet(path: Path, word_at: list[tuple[int, int]], ink=INK):
    """A 12x6 sheet: background, an art pixel row at y=4, ink pixels at ``word_at``."""
    img = Image.new("RGBA", (12, 6), BG)
    px = img.load()
    for x in range(12):
        px[x, 4] = ART
    for p in word_at:
        px[p] = ink
    img.save(path)


@pytest.fixture
def content(tmp_path):
    d = tmp_path / "Maps"
    d.mkdir()
    sheet(d / "t.png", [(2, 2), (3, 2), (4, 4)])           # en: a letter over the art row too
    sheet(d / "t.de-DE.png", [(6, 2), (3, 2)])
    sheet(d / "t.fr-FR.png", [(8, 2), (4, 4), (3, 2)], INK2)  # another letter colour
    return it.Content(tmp_path)


def run(content, ops):
    return ic.clean(content, ic.Clean("Maps/t@0,0,12,6", ops))


def test_vote_takes_the_art_from_variants_without_a_letter_there(content):
    w = run(content, [ic.Vote((0, 0, 12, 6), inks=(INK, INK2))])
    assert w.img.getpixel((2, 2)) == BG          # de and fr have background there
    assert w.img.getpixel((4, 4)) == ART         # de shows the art row under en's and fr's letter
    assert w.img.getpixel((6, 2)) == BG          # de's own letter is outvoted
    assert w.img.getpixel((3, 2)) == BG          # every variant has a letter: a hole, inpainted from neighbours
    assert (3, 2) in w.guessed and (2, 2) not in w.guessed


def test_vote_auto_inks_skip_the_plate(content):
    inks = ic.auto_inks(ic.Work(content, "Maps/t"), (0, 0, 12, 6), min_count=1)
    assert BG not in inks and INK in inks


def test_hole_keep_fill(content):
    w = run(content, [ic.Hole((0, 0, 12, 6), (INK,)), ic.Keep((4, 4, 5, 5)), ic.Fill((0, 0, 12, 4), BG, True)])
    assert w.img.getpixel((2, 2)) == BG and w.img.getpixel((4, 4)) == INK
    assert not w.guessed


def test_fill_takes_a_colour_from_a_pixel(content):
    w = run(content, [ic.Fill((0, 0, 2, 2), (5, 4))])
    assert w.img.getpixel((1, 1)) == ART


def test_rows_and_tile(content):
    w = run(content, [ic.Hole((4, 4, 5, 5)), ic.Rows((0, 4, 12, 5))])
    assert w.img.getpixel((4, 4)) == ART
    w = run(content, [ic.Hole((4, 0, 5, 6)), ic.Tile((4, 0, 5, 6), 1, 0)])
    assert w.img.getpixel((4, 4)) == ART and w.img.getpixel((4, 2)) == BG


def test_copy_line_pixels(content):
    w = run(content, [ic.Copy((0, 4, 3, 5), (0, 0)), ic.Line((0, 5), (3, 5), ART), ic.Pixels({(9, 0): ART})])
    assert [w.img.getpixel((x, 0)) for x in range(4)] == [ART, ART, ART, BG]
    assert w.img.getpixel((3, 5)) == ART and w.img.getpixel((9, 0)) == ART
    with pytest.raises(ic.CleanError):
        run(content, [ic.Line((0, 0), (2, 2), ART)])


def test_out_box_grows_to_changed_pixels(content):
    r = ic.Clean("Maps/t@2,2,2,2", [ic.Fill((0, 0, 1, 1), ART)])
    w = ic.clean(content, r)
    assert ic.out_box(r, w) == (0, 0, 4, 4)


def test_on_clean_area_skips_clearing(monkeypatch, content):
    base = Image.new("RGBA", (12, 6), BG)
    monkeypatch.setattr(ic, "clean_sheet", lambda c, asset: base.copy())
    area = it.TextArea("x", "Maps/t", (0, 0, 12, 4), 3, "", lambda cut, ch: None, on_clean=True)
    out = it.render(it.Cutter(content), area)
    assert out.getpixel((2, 2)) == BG and out.getpixel((4, 4)) == BG  # the base as it is, nothing cleared


def test_alternative_bases_have_a_main_base():
    main = ic.by_region()
    alts = [r for r in ic.recipes() if r.variant]
    assert alts
    for r in alts:
        assert r.region in main and main[r.region] is not r
        assert "~" in r.name


def test_rect_fixes_grow_the_region():
    r = ic.by_region()["LooseSprites/Movies@428,393,14,6"]
    assert r.rect == (428, 393, 454, 400)
    assert ae.rect_of("Maps/x@1,2,3,4", (1, 2, 3, 4)) == (1, 2, 3, 4)


def test_clean_sheet_uses_only_main_bases(monkeypatch, content):
    seen = []
    main = ic.Clean("Maps/t@0,0,2,2", [ic.Fill((0, 0, 1, 1), ART)])
    alt = ic.Clean("Maps/t@0,0,2,2", [ic.Fill((1, 1, 2, 2), ART)], variant="wide")
    monkeypatch.setattr(ic, "recipes", lambda: [main, alt])
    monkeypatch.setattr(ic, "_SHEETS", {})
    img = ic.clean_sheet(content, "Maps/t")
    seen.append(img.getpixel((0, 0)))
    assert img.getpixel((0, 0)) == ART and img.getpixel((1, 1)) == BG
    assert ic.by_region() == {"Maps/t@0,0,2,2": main}
