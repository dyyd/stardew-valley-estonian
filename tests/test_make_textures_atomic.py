"""tools/make_textures.py is atomic: a rebuild that differs from an approved fingerprint leaves the pack as it was
and stays in the staging folder; one that matches (or --allow-changed) replaces the pack. The master DB's approvals
count with --db. Invented images and keys only (no game content)."""

import json
import sys
from pathlib import Path

import pytest

from sdvet import image_fingerprints as fp
from sdvet.db import Store

Image = pytest.importorskip("PIL.Image")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import make_textures as mt  # noqa: E402

KEY = "Sheets/Invented@0,0,4,2"


@pytest.fixture
def fake(monkeypatch):
    """make_textures with one invented patch whose colour the test sets."""
    colour = {"c": (1, 2, 3, 255)}
    monkeypatch.setattr(mt, "make_language_button", lambda content: Image.new("RGBA", (2, 2), (9, 9, 9, 255)))
    monkeypatch.setattr(mt, "make_title_buttons", lambda content: Image.new("RGBA", (2, 2), (8, 8, 8, 255)))
    monkeypatch.setattr(mt, "VARIANT_PATCHES", [])

    def text_areas(content, out):
        Image.new("RGBA", (4, 2), colour["c"]).save(out / "Text_invented.png")
        return [{"file": "Text_invented.png", "target": "Sheets/Invented", "action": "EditImage",
                 "area": [0, 0, 4, 2], "size": [4, 2]}]
    monkeypatch.setattr(mt, "write_text_areas", text_areas)
    monkeypatch.setattr(mt, "write_picks", lambda content, out, picks=None: [])

    def records(entries, out, content, cards=None):
        if all(t["file"] != "Text_invented.png" for t in entries):
            return {}
        return {KEY: {"card": KEY, "file": "Text_invented.png", "fingerprint": fp.pixel_hash(
            Image.open(out / "Text_invented.png"))}}
    monkeypatch.setattr(fp, "built_records", records)
    return colour


def fingerprint(c):
    return fp.pixel_hash(Image.new("RGBA", (4, 2), c))


def test_a_differing_rebuild_leaves_the_pack_and_stays_staged(fake, tmp_path):
    out = tmp_path / "pack_assets"
    old = {KEY: {"card": KEY, "fingerprint": fingerprint((1, 2, 3, 255))}}
    mt.write_all(tmp_path / "content", out, approved=old)
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    assert set(before) == {"LanguageButton.png", "TitleButtons.png", "Text_invented.png", "textures.json",
                           "fingerprints.json"}
    assert not mt.staging_dir(out).exists()  # installed and cleaned up

    fake["c"] = (200, 0, 0, 255)  # a recipe change
    with pytest.raises(mt.TextureError, match="is unchanged; the rebuild is kept in"):
        mt.write_all(tmp_path / "content", out, approved=old)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before  # not a byte written
    staged = fp.load(mt.staging_dir(out) / fp.BUILT)
    assert staged[KEY]["status"] == "changed" and staged[KEY]["fingerprint"] == fingerprint((200, 0, 0, 255))

    # the owner approves the rebuild in the Images tab (the DB); the next run with --db passes and installs it
    db = tmp_path / "s.db"
    fp.db_store(Store(db).db, {KEY: {"card": KEY, "fingerprint": fingerprint((200, 0, 0, 255)),
                                     "approved": "2999-01-01", "by": "owner-review"}})
    mt.write_all(tmp_path / "content", out, approved=mt.approved_fingerprints(db))
    assert fp.load(out / fp.BUILT)[KEY]["status"] == "approved" and not mt.staging_dir(out).exists()
    assert json.loads((out / "textures.json").read_text())[-1]["file"] == "Text_invented.png"


def test_allow_changed_installs_anyway(fake, tmp_path):
    out = tmp_path / "pack_assets"
    mt.write_all(tmp_path / "content", out, allow_changed=True, approved={})
    assert fp.load(out / fp.BUILT)[KEY]["status"] == "changed" and (out / "Text_invented.png").exists()


def test_keep_approved_ships_the_approved_pixels_and_leaves_the_rebuild_staged(fake, tmp_path):
    out = tmp_path / "pack_assets"
    old = {KEY: {"card": KEY, "fingerprint": fingerprint((1, 2, 3, 255))}}
    mt.write_all(tmp_path / "content", out, approved=old)
    approved_png = (out / "Text_invented.png").read_bytes()

    fake["c"] = (200, 0, 0, 255)  # a rebuild waiting for review
    mt.write_all(tmp_path / "content", out, approved=old, keep_approved=True)
    assert (out / "Text_invented.png").read_bytes() == approved_png  # the approved pixels ship
    assert fp.load(out / fp.BUILT)[KEY]["status"] == "approved"
    staged = fp.load(mt.staging_dir(out) / fp.BUILT)  # the rebuild still waits in the Images tab
    assert staged[KEY]["status"] == "changed" and staged[KEY]["fingerprint"] == fingerprint((200, 0, 0, 255))
    assert not (out.parent / f".{out.name}.keep").exists()


def test_keep_approved_leaves_out_a_piece_with_no_approved_version(fake, tmp_path):
    out = tmp_path / "pack_assets"
    mt.write_all(tmp_path / "content", out, approved={}, keep_approved=True)
    assert not (out / "Text_invented.png").exists()
    assert all(t["file"] != "Text_invented.png" for t in json.loads((out / "textures.json").read_text()))
    assert (out / "TitleButtons.png").exists()
