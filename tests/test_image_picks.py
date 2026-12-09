"""tools/image_picks.py: the E2 renders the owner picked in the Images tab, shipped by tools/make_textures.py. The
render test needs the unpacked game content and skips itself without it."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import image_e2  # noqa: E402
import image_picks as ip  # noqa: E402
from make_textures import TextureError  # noqa: E402

from sdvet import image_fingerprints as fp  # noqa: E402
from sdvet.paths import find_content, has_images  # noqa: E402
from sdvet.review import images as im  # noqa: E402

CONTENT = find_content()
needs_content = pytest.mark.skipif(not has_images(CONTENT), reason="unpacked game content not available")


def _rect(p):
    x, y, w, h = p["area"]
    return (x, y, x + w, y + h)


def _overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def test_every_pick_names_an_option_of_a_clean_e2_recipe():
    for card, picks in ip.PICKS.items():
        assert picks, card
        for p in picks:
            r = ip.recipe_of(p)
            if isinstance(r, image_e2.Auto):
                assert p.text in r.texts, (card, p)
                continue
            assert r.clean, f"{p.region}: packed areas draw on a clean base"
            opt = r.options[p.option]
            assert opt.text == p.text and not opt.superseded and not image_e2.kept(opt.text), (card, p)


def test_pick_pieces_are_their_own_patches():
    """Every pick box is its own EditImage patch: no two share a piece key or a file, none overlaps another pick or a
    text area of tools/image_areas*.py (the order of overlapping patches would decide what shows)."""
    pieces = ip.pieces()
    keys = [fp.piece_key(p["target"], p["area"]) for p in pieces]
    assert len(set(keys)) == len(keys)
    assert len({p["file"] for p in pieces}) == len(pieces)
    assert all(p["file"].startswith("Pick_") and p["action"] == "EditImage" for p in pieces)
    patches, _ = im.recipe_patches()
    others = [q for q in patches if q.get("area") and not q["file"].startswith("Pick_")]
    for i, a in enumerate(pieces):
        for b in pieces[i + 1:] + others:
            assert not (a["target"] == b["target"] and _overlap(_rect(a), _rect(b))), (a["file"], b["file"])


def test_the_review_tool_and_the_fingerprints_know_the_picks():
    patches, _ = im.recipe_patches()
    files = {p["file"] for p in patches if p["file"].startswith("Pick_")}
    assert files == {p["file"] for p in ip.pieces()}
    f = ip.pieces()[0]["file"]
    assert fp.recipe_module(f) == "image_picks"
    assert fp.recipe_version(f) == fp.recipe_version(f)


@needs_content
def test_a_pick_whose_option_changed_stops_the_build():
    p = next(p for picks in ip.PICKS.values() for p in picks if not isinstance(ip.recipe_of(p), image_e2.Auto))
    with pytest.raises(TextureError, match="now reads"):
        ip.render(image_e2.it.Content(CONTENT), ip.Pick(p.region, p.option, p.text + " (edited)", p.recipe))
    with pytest.raises(TextureError, match="no option"):
        ip.render(image_e2.it.Content(CONTENT), ip.Pick(p.region, 999, p.text, p.recipe))


@needs_content
def test_picks_render_their_e2_option(tmp_path):
    """write_picks crops exactly what the E2 page fingerprints for the option (image_e2.fingerprints)."""
    entries = ip.write_picks(CONTENT, tmp_path)
    assert len(entries) == len(ip.pieces())
    built = fp.pieces(entries, tmp_path, cards={})
    content = image_e2.it.Content(CONTENT)
    want = {}
    for picks in ip.PICKS.values():
        for p in picks:
            r = ip.recipe_of(p)
            if isinstance(r, image_e2.Auto):
                res = image_e2.render_auto(content, r, {"en": ip.english(r.region)})[p.option]
            else:
                first = next((o.text for o in r.options if not o.superseded), r.options[0].text)
                res = image_e2.render_option(image_e2.it.Cutter(content), r, r.options[p.option], first)
            want.update(image_e2.fingerprints(r, res))
    assert {k: v["fingerprint"] for k, v in built.items()} == want
