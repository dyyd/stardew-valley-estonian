"""tools/image_inventory.py on tiny synthetic PNGs (no game files needed)."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


inv = _load("image_inventory")

BG = (200, 160, 100, 255)
INK = (40, 20, 10, 255)


def sheet(size=(40, 20), dots=(), color=INK, bg=BG):
    img = Image.new("RGBA", size, bg)
    for x, y in dots:
        img.putpixel((x, y), color)
    return img


def block(x0, y0, x1, y1):
    return [(x, y) for x in range(x0, x1) for y in range(y0, y1)]


def write(root: Path, rel: str, img):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    img.save(p)
    return p


def test_find_variants_pairs_locales_and_international(tmp_path):
    write(tmp_path, "LooseSprites/Cursors.png", sheet())
    write(tmp_path, "LooseSprites/Cursors.de-DE.png", sheet())
    write(tmp_path, "LooseSprites/Cursors.pt-BR.png", sheet())
    write(tmp_path, "Maps/Movie_TileSheet.png", sheet())
    write(tmp_path, "Maps/Movie_TileSheet_international.png", sheet())
    write(tmp_path, "Maps/Lonely.png", sheet())  # no variants
    write(tmp_path, "Fonts/SmallFont.png", sheet())
    write(tmp_path, "Fonts/SmallFont.de-DE.png", sheet())  # fonts are excluded by default
    write(tmp_path, "LooseSprites/Orphan.fr-FR.png", sheet())  # variant without an English image

    found = inv.find_variants(tmp_path)
    assert sorted(found) == ["LooseSprites/Cursors", "Maps/Movie_TileSheet"]
    assert sorted(found["LooseSprites/Cursors"]) == ["de-DE", "pt-BR"]
    assert list(found["Maps/Movie_TileSheet"]) == ["international"]
    assert "Fonts/SmallFont" in inv.find_variants(tmp_path, exclude=())


def test_diff_mask_ignores_small_colour_noise_and_invisible_pixels():
    en = sheet(dots=[(1, 1)], color=(0, 0, 0, 0))
    va = sheet(dots=[(1, 1), (5, 5), (9, 9)])
    va.putpixel((1, 1), (9, 9, 9, 0))   # both transparent: no difference even though RGB differs
    va.putpixel((5, 5), (202, 161, 99, 255))  # within tolerance of BG
    va.putpixel((9, 9), INK)            # a real change
    mask = inv.diff_mask(en, va, tolerance=8)
    assert mask.size == en.size
    assert inv.mask_pixels(mask) == [(9, 9)]


def test_diff_mask_compares_the_overlap_of_differently_sized_images():
    en = sheet((20, 10))
    va = sheet((30, 12), dots=[(2, 2), (25, 11)])
    mask = inv.diff_mask(en, va)
    assert mask.size == (20, 10)
    assert inv.mask_pixels(mask) == [(2, 2)]


def test_cluster_merges_nearby_pixels_and_drops_noise():
    dots = block(2, 2, 5, 6) + block(7, 2, 10, 6)  # two letters 2 px apart -> one word
    dots += block(30, 10, 34, 14)                   # far away -> its own region
    dots += [(20, 18)]                               # single stray pixel -> noise
    mask = inv.diff_mask(sheet(), sheet(dots=dots))
    rects = inv.cluster(mask, gap=3, min_pixels=3)
    assert rects == [(2, 2, 8, 4), (30, 10, 4, 4)]  # x, y, w, h sorted top-to-bottom, left-to-right


def test_cluster_merges_overlapping_boxes_of_diagonal_strokes():
    # an L shape and a dot inside its bounding box but farther than ``gap`` from its pixels
    dots = block(0, 0, 2, 20) + block(0, 18, 20, 20) + block(15, 2, 18, 5)
    mask = inv.diff_mask(sheet((30, 30)), sheet((30, 30), dots=dots))
    assert inv.cluster(mask, gap=2, min_pixels=3) == [(0, 0, 20, 20)]


def test_inventory_unions_languages_writes_crops_and_reports_size_mismatch(tmp_path):
    content = tmp_path / "content"
    out = tmp_path / "images"
    write(content, "LooseSprites/Board.png", sheet(dots=block(2, 2, 10, 6)))
    write(content, "LooseSprites/Board.de-DE.png", sheet(dots=block(2, 2, 14, 6)))   # longer word
    write(content, "LooseSprites/Board.pt-BR.png", sheet(dots=block(2, 2, 10, 6) + block(30, 12, 36, 16)))
    write(content, "LooseSprites/Board.fr-FR.png", sheet((40, 24), dots=block(2, 2, 10, 6)))  # only taller
    write(content, "LooseSprites/Same.png", sheet())
    write(content, "LooseSprites/Same.de-DE.png", sheet())

    data = inv.build_inventory(content, out, gap=3, min_pixels=3, scale=4, pad=1)

    assert data["assets_with_variants"] == 2
    assert data["size_mismatches"] == [
        {"asset": "LooseSprites/Board", "lang": "fr-FR", "en_size": [40, 20], "size": [40, 24]}]
    regions = data["regions"]
    assert [(r["asset"], r["rect"], r["languages"]) for r in regions] == [
        ("LooseSprites/Board", [10, 2, 4, 4], ["de-DE"]),
        ("LooseSprites/Board", [30, 12, 6, 4], ["pt-BR"]),
    ]
    first = regions[0]
    assert first["id"] == "LooseSprites/Board@10,2,4,4"
    assert set(first["crops"]) == {"en", "de-DE"}
    crop = Image.open(out / "crops" / first["crops"]["de-DE"])
    assert crop.size == ((4 + 2) * 4, (4 + 2) * 4)  # rect + 1 px padding on each side, x4
    assert crop.getpixel((4, 4)) == INK  # (10, 2) in the sheet, magnified
    saved = json.loads((out / "inventory.json").read_text(encoding="utf-8"))
    assert saved["regions"] == regions


def test_main_runs_end_to_end(tmp_path, capsys):
    content = tmp_path / "content"
    write(content, "Minigames/Intro.png", sheet())
    write(content, "Minigames/Intro.es-ES.png", sheet(dots=block(5, 5, 9, 9)))
    inv.main(["--content", str(content), "--out", str(tmp_path / "o")])
    assert "1 regions" in capsys.readouterr().out
    assert (tmp_path / "o" / "inventory.json").exists()
