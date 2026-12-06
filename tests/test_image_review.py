"""tools/image_review.py: finding the earlier render of each area for the before/after review sheet."""

import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import image_review as ir


def test_earlier_renders_use_the_area_render_or_the_preview_of_the_chosen_alternative(tmp_path):
    before = tmp_path / "phase-a"
    before.mkdir()
    for name in ("weekday.et.png", "done.alt0.png", "done.alt1.png", "set.alt0.png"):
        Image.new("RGBA", (2, 2)).save(before / name)
    (tmp_path / "phase-a.html").write_text(
        '<figure><img src="phase-a/done.alt0.png" alt="x"><figcaption>1. OK (fits)</figcaption></figure>'
        '<figure><img src="phase-a/done.alt1.png" alt="x"><figcaption>2. VALMIS (does not fit)</figcaption></figure>'
        '<figure><img src="phase-a/set.alt0.png" alt="x"><figcaption>1. SEA (fits)</figcaption></figure>',
        encoding="utf-8")
    found = ir.earlier_renders(before, {"weekday": "K", "done": "VALMIS", "set": "MUUDA"})
    assert found == {"weekday": before / "weekday.et.png", "done": before / "done.alt1.png"}
    assert ir.earlier_renders(None, {}) == {} and ir.earlier_renders(tmp_path / "missing", {}) == {}


def test_same_pixels_compares_size_and_content():
    a = Image.new("RGBA", (2, 2), (1, 2, 3, 255))
    assert ir.same_pixels(a, a.copy())
    assert not ir.same_pixels(a, Image.new("RGBA", (2, 2), (1, 2, 4, 255)))
    assert not ir.same_pixels(a, Image.new("RGBA", (3, 2), (1, 2, 3, 255)))
