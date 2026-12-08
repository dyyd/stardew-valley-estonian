"""sdvet.image_fingerprints and sdvet.image_release (issue #81): fingerprints of the packaged images, the check at
packaging time, the release manifests and their comparison. The rebuild tests need the unpacked game content and
skip themselves without it."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

from sdvet import image_fingerprints as fp  # noqa: E402
from sdvet import image_release as ir  # noqa: E402
from sdvet import translations  # noqa: E402
from sdvet.paths import find_content, has_images  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTENT = find_content()
needs_content = pytest.mark.skipif(not has_images(CONTENT), reason="unpacked game content not available")

CARDS = {"Minigames/Intro@70,200,30,20": ["Minigames/Intro@70,200,30,20"],
         "Minigames/TitleButtons@0,0,4,4": ["Minigames/TitleButtons@0,0,4,4", "Minigames/TitleButtons@4,4,4,4"]}


def assets(tmp_path, colour=(200, 10, 10, 255)):
    a = tmp_path / "pack_assets"
    a.mkdir(exist_ok=True)
    Image.new("RGBA", (174, 78), (1, 2, 3, 255)).save(a / "LanguageButton.png")
    sheet = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    sheet.putpixel((5, 5), colour)
    sheet.save(a / "TitleButtons.png")
    Image.new("RGBA", (22, 11), colour).save(a / "Sign.png")
    textures = [
        {"file": "LanguageButton.png", "target": None, "action": "Load", "area": None},
        {"file": "TitleButtons.png", "target": "Minigames/TitleButtons", "action": "Load", "area": None},
        {"file": "Sign.png", "target": "Minigames/Intro", "action": "EditImage", "area": [72, 205, 22, 11]},
    ]
    (a / "textures.json").write_text(json.dumps(textures), encoding="utf-8")
    return a, textures


def test_pixel_hash_ignores_png_encoding(tmp_path):
    img = Image.new("RGBA", (3, 2), (9, 8, 7, 255))
    img.save(tmp_path / "a.png", compress_level=0)
    img.save(tmp_path / "b.png", compress_level=9, optimize=True)
    assert (tmp_path / "a.png").read_bytes() != (tmp_path / "b.png").read_bytes()
    assert fp.pixel_hash(Image.open(tmp_path / "a.png")) == fp.pixel_hash(Image.open(tmp_path / "b.png"))
    assert fp.pixel_hash(Image.new("RGBA", (2, 3), (9, 8, 7, 255))) != fp.pixel_hash(img)  # the size counts


def test_pieces_patches_sheet_regions_and_cards(tmp_path):
    a, textures = assets(tmp_path)
    ps = fp.pieces(textures, a, CARDS)
    assert sorted(ps) == ["LanguageButton", "Minigames/Intro@72,205,22,11", "Minigames/TitleButtons@0,0,4,4",
                          "Minigames/TitleButtons@4,4,4,4"]
    assert ps["Minigames/Intro@72,205,22,11"]["card"] == "Minigames/Intro@70,200,30,20"
    assert ps["Minigames/TitleButtons@4,4,4,4"]["card"] == "Minigames/TitleButtons@0,0,4,4"
    assert ps["LanguageButton"]["card"] is None
    sheet = Image.open(a / "TitleButtons.png")
    assert ps["Minigames/TitleButtons@4,4,4,4"]["fingerprint"] == fp.pixel_hash(sheet.crop((4, 4, 8, 8)))


def test_compare_lists_new_and_changed_with_causes():
    built = {"A@0,0,1,1": {"fingerprint": "1" * 16, "recipe": "r2", "engine": "e", "fonts": "f", "source": "s",
                           "file": "Sign.png"},
             "B@0,0,1,1": {"fingerprint": "2" * 16, "recipe": "r", "engine": "e", "fonts": "f", "source": "s"},
             "C@0,0,1,1": {"fingerprint": "3" * 16, "recipe": "r", "engine": "e", "fonts": "f2", "source": "s2"}}
    approved = {"A@0,0,1,1": {"fingerprint": "0" * 16, "recipe": "r", "engine": "e", "fonts": "f", "source": "s"},
                "C@0,0,1,1": {"fingerprint": "0" * 16, "recipe": "r", "engine": "e", "fonts": "f", "source": "s"},
                "B@0,0,1,1": {"fingerprint": "2" * 16}}
    mm = {m.key: m for m in fp.compare(built, approved)}
    assert set(mm) == {"A@0,0,1,1", "C@0,0,1,1"}
    assert mm["A@0,0,1,1"].causes[0].startswith("recipe change")
    assert [c.split(" ")[0] for c in mm["C@0,0,1,1"].causes] == ["font", "new"]
    assert fp.compare({"N@0,0,1,1": {"fingerprint": "4" * 16}}, {})[0].causes == ["not approved yet: a new image area"]
    same = {"X@0,0,1,1": {"fingerprint": "5" * 16, "recipe": "r", "engine": "e", "fonts": "f", "source": "s"}}
    assert fp.compare(same, {"X@0,0,1,1": {"fingerprint": "6" * 16, **{k: same["X@0,0,1,1"][k] for k in
                                                                      ("recipe", "engine", "fonts", "source")}}}
                      )[0].causes[0].startswith("unknown")


def test_verify_assets_catches_a_hand_copied_png(tmp_path):
    a, textures = assets(tmp_path)
    approved = {k: {"fingerprint": p["fingerprint"]} for k, p in fp.pieces(textures, a).items()}
    assert fp.verify_assets(a, approved) == []
    Image.new("RGBA", (22, 11), (0, 0, 255, 255)).save(a / "Sign.png")  # an old render dropped in by hand
    assert [m.key for m in fp.verify_assets(a, approved)] == ["Minigames/Intro@72,205,22,11"]


def test_approve_and_save_round_trip(tmp_path):
    built = {"B@0,0,1,1": {"card": "B@0,0,1,1", "file": "x.png", "fingerprint": "a" * 16, "recipe": "r",
                           "engine": "e", "fonts": "f", "source": "s", "status": "changed"}}
    approved = {}
    assert fp.approve(approved, built, ["B@0,0,1,1"], "owner", "2026-12-08") == ["B@0,0,1,1"]
    assert fp.approve(approved, built, ["B@0,0,1,1"], "owner") == []
    path = tmp_path / fp.FILE
    fp.save(approved, path)
    assert fp.validate(path) == []
    assert fp.load(path)["B@0,0,1,1"] == {"card": "B@0,0,1,1", "file": "x.png", "fingerprint": "a" * 16,
                                          "recipe": "r", "engine": "e", "fonts": "f", "source": "s",
                                          "approved": "2026-12-08", "by": "owner"}
    assert not fp.save(approved, path)


def test_committed_fingerprints_are_well_formed():
    path = translations.EXPORT_DIR / fp.FILE
    assert fp.validate(path) == []
    areas = fp.load(path)
    assert "LanguageButton" in areas and len(areas) >= 76


# --- release manifests -------------------------------------------------------------------------------------------


def test_version_order():
    vs = ["1.0.0", "0.1.0-alpha.2", "0.1.0-alpha.10", "0.1.0", "0.1.0-beta", "0.1.0-alpha"]
    assert sorted(vs, key=ir.version_key) == ["0.1.0-alpha", "0.1.0-alpha.2", "0.1.0-alpha.10", "0.1.0-beta",
                                              "0.1.0", "1.0.0"]


def test_compare_manifests_sorts_every_category(tmp_path):
    prev = {"same": {"fingerprint": "1", "source": "s"}, "redrawn": {"fingerprint": "1", "source": "s"},
            "art": {"fingerprint": "1", "source": "s"}, "gone": {"fingerprint": "1", "source": "s"}}
    cur = {"same": {"fingerprint": "1", "source": "s"}, "redrawn": {"fingerprint": "2", "source": "s"},
           "art": {"fingerprint": "1", "source": "s2"}, "fresh": {"fingerprint": "3", "source": "s"}}
    c = ir.compare_manifests(prev, cur)
    assert c == {"new": ["fresh"], "changed": ["redrawn"], "upstream": ["art"], "removed": ["gone"],
                 "unchanged": ["same"]}
    approved = {"redrawn": {"fingerprint": "2"}, "fresh": {"fingerprint": "9"}, "art": {"fingerprint": "1"}}
    assert ir.unapproved(c, cur, approved) == ["fresh"]
    text = ir.report(c, "0.1.0", cur, prev)
    assert "1 new" in text and "1 game art changed upstream" in text and "gone" in text
    assert ir.compare_manifests(None, cur)["new"] == sorted(cur, key=translations.natural_key)


def test_previous_release_and_since_last_release(tmp_path):
    ir.write_manifest("0.1.0-alpha.1", {"A": {"fingerprint": "1", "source": "s", "card": "c"}}, tmp_path)
    ir.write_manifest("0.1.0-alpha.2", {"A": {"fingerprint": "2", "source": "s", "card": "c"}}, tmp_path)
    assert ir.previous("0.1.0-alpha.2", tmp_path)[0] == "0.1.0-alpha.1"
    assert ir.previous("0.1.0", tmp_path)[0] == "0.1.0-alpha.2"
    assert ir.previous("0.1.0-alpha.1", tmp_path) is None
    s = ir.since_last_release({"A": {"fingerprint": "3", "source": "s", "card": "c"}}, tmp_path)
    assert s["previous"] == "0.1.0-alpha.2"
    assert s["areas"]["A"] == {"category": "changed", "card": "c", "file": None, "before": "2", "after": "3"}


def test_pack_textures_reads_the_image_patches(tmp_path):
    from sdvet import build
    a, textures = assets(tmp_path)
    out = tmp_path / "pack"
    build.write_pack(out, {}, a)
    got = ir.pack_textures(out)
    assert [(t["file"], t["target"], t["action"], t["area"]) for t in got] == [
        (t["file"], t["target"], t["action"], t["area"]) for t in textures]


# --- rebuilds from the game content -----------------------------------------------------------------------------


def _render(out: Path, seed: str) -> dict:
    env = dict(os.environ, PYTHONHASHSEED=seed)
    code = ("import sys; sys.path.insert(0, 'tools'); import make_textures; from sdvet import paths; "
            f"make_textures.write_all(paths.game_content(None), __import__('pathlib').Path({str(out)!r}), True)")
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, check=True, capture_output=True)
    return {k: r["fingerprint"] for k, r in fp.load(out / fp.BUILT).items()}


@needs_content
def test_rendering_is_deterministic(tmp_path):
    """Two renders in separate processes with different hash seeds give byte-identical pixels."""
    a = _render(tmp_path / "a", "1")
    b = _render(tmp_path / "b", "2")
    assert a and a == b
    for f in (tmp_path / "a").glob("*.png"):
        x, y = Image.open(f).convert("RGBA"), Image.open(tmp_path / "b" / f.name).convert("RGBA")
        assert x.size == y.size and x.tobytes() == y.tobytes(), f.name


@needs_content
def test_rebuild_matches_the_approved_fingerprints(tmp_path):
    """Every packaged area rebuilt from clean base plus recipe gives the approved (seeded: the shipped) pixels."""
    sys.path.insert(0, str(ROOT / "tools"))
    import make_textures

    make_textures.write_all(CONTENT, tmp_path)  # raises on any difference
    built = fp.load(tmp_path / fp.BUILT)
    assert built and all(r["status"] == "approved" for r in built.values())
