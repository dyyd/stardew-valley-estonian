"""The shipped textures (src/sdvet/pack_assets, made by tools/make_textures.py) against the vanilla game images.
Skipped when the unpacked game content or the generated textures (not committed) are not on this machine."""

import json
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

from sdvet.build import PACK_ASSETS  # noqa: E402
from sdvet.paths import find_content, has_images  # noqa: E402

DEFAULT_IMAGES = find_content()  # unpacked game content with PNGs

pytestmark = [
    pytest.mark.skipif(not has_images(DEFAULT_IMAGES), reason="unpacked game content not available"),
    pytest.mark.skipif(not (PACK_ASSETS / "textures.json").exists(), reason="run tools/make_textures.py first"),
]

ROOT = Path(__file__).resolve().parents[1]


def entries():
    return json.loads((PACK_ASSETS / "textures.json").read_text(encoding="utf-8"))


def test_texture_files_match_manifest_and_vanilla_sizes():
    for t in entries():
        img = Image.open(PACK_ASSETS / t["file"])
        assert list(img.size) == t["size"], t["file"]
        if t["target"] is None:
            assert img.size == (174, 78)
            continue
        vanilla = Image.open(DEFAULT_IMAGES / f"{t['target']}.png")
        if t["action"] == "Load":
            assert img.size == vanilla.size, t["file"]
        else:
            x, y, w, h = t["area"]
            assert (w, h) == img.size and x + w <= vanilla.width and y + h <= vanilla.height


def test_title_buttons_change_only_the_button_texts():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import make_textures as mt

    ours = Image.open(PACK_ASSETS / "TitleButtons.png").convert("RGBA")
    vanilla = Image.open(DEFAULT_IMAGES / "Minigames" / "TitleButtons.png").convert("RGBA")
    rects = [*mt.TITLE_TEXT.values(), mt.BACK_TEXT, mt.DEV_TEXT]
    rects += [mt.shift(r, mt.TITLE_HOVER_DY) for r in mt.TITLE_TEXT.values()]
    rects += [mt.shift(mt.BACK_TEXT, mt.BACK_HOVER_DY)]
    rects += [(mt.DEV_TEXT[0] + mt.DEV_BOLD_DX, mt.DEV_TEXT[1], mt.DEV_TEXT[2] + mt.DEV_BOLD_DX, mt.DEV_TEXT[3])]
    a, b = ours.load(), vanilla.load()
    changed_outside = [(x, y) for y in range(ours.height) for x in range(ours.width)
                       if a[x, y] != b[x, y] and not any(r[0] <= x < r[2] and r[1] <= y < r[3] for r in rects)]
    assert changed_outside == []
    # and every text area did change
    for r in rects:
        assert any(a[x, y] != b[x, y] for y in range(r[1], r[3]) for x in range(r[0], r[2])), r
