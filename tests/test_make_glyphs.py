"""tools/make_glyphs.py and tools/preview_glyphs.py on tiny invented fonts (no game files needed)."""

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


mg = _load("make_glyphs")
pg = _load("preview_glyphs")

INK = (86, 22, 12, 255)
SHADOW = (224, 150, 80, 255)
WHITE = (255, 255, 255, 255)

# 8x16 SpriteText cells: '#' ink, '+' shadow. Rows not given are empty.
BOLD = {
    "s": {6: "..+####.", 7: ".+##....", 8: ".+####..", 9: "....+##.", 10: ".+####..", 11: ".++++..."},
    "S": {4: "..+####.", 5: ".+#.....", 6: ".+####..", 7: "....+##.", 8: "....+##.", 9: ".+####..", 10: ".++++..."},
    "z": {6: ".+#####.", 7: "....+#..", 8: "...+#...", 9: "..+#....", 10: ".+#####.", 11: ".++++++."},
    "Z": {4: ".+#####.", 5: "....+#..", 6: "...+#...", 7: "..+#....", 8: ".+#.....", 9: ".+#####.", 10: ".++++++."},
    "ğ": {3: ".+#.+#..", 4: "..+##...", 6: ".+####..", 7: "+#..+#..", 8: ".+####..", 9: "....+#..", 10: ".+###..."},
    "Ğ": {1: "..+#.+#.", 2: "...+##..", 4: "..+####.", 5: ".+#.....", 6: ".+#.+##.", 7: ".+####.."},
    ",": {10: "...+##..", 11: "...+##..", 12: "...++#..", 13: "....#..."},
    ".": {10: "..+##...", 11: "..+##...", 12: "..++...."},
    "’": {2: "...+##..", 3: "...+##..", 4: "...+##..", 5: "..+##...", 6: "..++...."},
    '"': {2: "+##.+##.", 3: "+##.+##.", 4: "++#.++#."},
    "–": {8: ".+#####.", 9: ".++++++."},
    "-": {7: ".+####..", 8: ".++++..."},
    "*": {6: ".+####..", 7: ".+#..#..", 8: ".+####.."},
    "A": {4: "...+#...", 5: "..+#.#..", 6: ".+#####.", 7: ".+#...#."},
}

# SpriteFont glyphs at 1x: (rows, Cropping.Y). Baseline = bottom of 'A' = 2 + 6 = 8.
SPRITE = {
    "A": ([".#.", "#.#", "###", "#.#", "#.#", "#.#"], 2),
    "s": ([".##", "#..", ".#.", "..#", "##."], 3),
    "S": ([".##", "#..", ".#.", "..#", "..#", "##."], 2),
    "z": (["###", "..#", ".#.", "#..", "###"], 3),
    "Z": (["###", "..#", ".#.", "#..", "#..", "###"], 2),
    "â": ([".#.", "#.#", "...", ".##", "#.#", ".##"], 2),
    "Â": ([".#.", "#.#", "...", ".#.", "#.#", "###", "#.#"], 1),
    ",": ([".#", ".#", "#."], 7),
    ".": (["#"], 7),
    '"': (["#.#", "#.#"], 2),
    "-": (["###"], 5),
    "*": (["###", "###"], 4),
    " ": (["."], 7),
}


def bold_sheet(colour_ink):
    img = Image.new("RGBA", (128, 592), (0, 0, 0, 0))
    for c, rows in BOLD.items():
        x0, y0, _, _ = mg.cell_rect(mg.spritetext_cell(c), img.width)
        for y, row in rows.items():
            for x, ch in enumerate(row):
                if ch != ".":
                    img.putpixel((x0 + x, y0 + y), colour_ink if ch == "#" else SHADOW)
    return img


def sprite_font(path: Path, name: str, scale: int):
    glyphs, x = {}, 1
    atlas = Image.new("RGBA", (128, 32), (0, 0, 0, 0))
    for c, (rows, top) in SPRITE.items():
        w, h = len(rows[0]) * scale, len(rows) * scale
        for y, row in enumerate(rows):
            for cx, ch in enumerate(row):
                if ch == "#":
                    for dy in range(scale):
                        for dx in range(scale):
                            atlas.putpixel((x + cx * scale + dx, 1 + y * scale + dy), WHITE)
        glyphs[c] = {"Character": c, "BoundsInTexture": {"X": x, "Y": 1, "Width": w, "Height": h},
                     "Cropping": {"X": 0, "Y": top * scale, "Width": w, "Height": 12 * scale},
                     "LeftSideBearing": 1.0 * scale, "RightSideBearing": 1.0 * scale, "Width": float(w),
                     "WidthIncludingBearings": float(w + 2 * scale)}
        x += w + 1
    atlas.save(path / f"{name}.png")
    data = {"LineSpacing": 11 * scale, "Spacing": 0.0, "DefaultCharacter": "*", "Characters": list(glyphs),
            "Glyphs": glyphs}
    (path / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def content(tmp_path):
    root = tmp_path / "content"
    (root / "Fonts").mkdir(parents=True)
    (root / "LooseSprites").mkdir()
    bold_sheet(INK).save(root / "LooseSprites" / "font_bold.png")
    bold_sheet(WHITE).save(root / "LooseSprites" / "font_colored.png")
    for name, scale in (("SpriteFont1", 3), ("SmallFont", 2), ("tinyFont", 1)):
        sprite_font(root / "Fonts", name, scale)
    return root


@pytest.fixture
def bundle(content, tmp_path):
    out = tmp_path / "bundle"
    patches = mg.build(content, out, log=lambda *_: None)
    return out, patches


def edits(patches, asset):
    return [p for p in patches if p["Action"] == "EditData" and p["Target"] == f"ichortower.FontSmasher/{asset}"]


def keys(patches, asset):
    return [k for p in edits(patches, asset) for k in p["Entries"]]


def test_patch_schema_and_paths(bundle):
    out, patches = bundle
    assert json.loads((out / "glyphs.json").read_text(encoding="utf-8")) == patches
    loads = [p for p in patches if p["Action"] == "Load"]
    assert {p["Target"] for p in loads} == {f"{{{{ModId}}}}/Glyphs/{n}" for n in
                                           ("BoldFont", "ColoredFont", "SpriteFont1", "SmallFont", "TinyFont")}
    for p in patches:
        assert "When" not in p
        assert set(p) <= {"LogName", "Action", "Target", "FromFile", "TargetField", "Entries"}
    for p in loads:
        assert not Path(p["FromFile"]).is_absolute() and "/" not in p["FromFile"]
        assert (out / p["FromFile"]).is_file()
    loaded = {p["Target"] for p in loads}
    for p in patches:
        if p["Action"] != "EditData":
            continue
        assert p["TargetField"] == ["Glyphs"]
        for e in p["Entries"].values():
            textures = [e["Texture"]] if "Texture" in e else [e[k]["Texture"] for k in ("Dialogue", "Colored")]
            assert set(textures) <= loaded


def test_case_separate_patches(bundle):
    _, patches = bundle
    for asset in ("BoldFont", "SpriteFont1", "SmallFont", "TinyFont"):
        for p in edits(patches, asset):
            ks = list(p["Entries"])
            assert len({k.casefold() for k in ks}) == len(ks)
            assert all(len(k) == 1 for k in ks)
            assert all(k.isupper() for k in ks) or not any(k.isupper() for k in ks)
        all_keys = keys(patches, asset)
        assert len(all_keys) == len(set(all_keys))
        assert {"Š", "Ž"} <= set(all_keys) and {"š", "ž"} <= set(all_keys)


def test_glyph_sets(bundle):
    _, patches = bundle
    # SpriteText already has – in vanilla (cell 464), so it is not added
    assert set(keys(patches, "BoldFont")) == set("šžŠŽ„“”…")
    for asset in ("SpriteFont1", "SmallFont", "TinyFont"):
        assert set(keys(patches, asset)) == set("šžŠŽ„“”…–")


def test_existing_spritefont_glyphs_are_left_alone(content, tmp_path):
    for name in ("SpriteFont1", "SmallFont", "tinyFont"):
        path = content / "Fonts" / f"{name}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for c in "„“”…":
            data["Glyphs"][c] = dict(data["Glyphs"]["."], Character=c)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    patches = mg.build(content, tmp_path / "b2", log=lambda *_: None)
    assert set(keys(patches, "SpriteFont1")) == set("šžŠŽ–")


def test_bold_entries_point_into_the_textures(bundle):
    out, patches = bundle
    sheet = Image.open(out / "font_bold.png")
    colored = Image.open(out / "font_colored.png")
    assert sheet.size == colored.size and sheet.height == 16 and sheet.width % 8 == 0
    entries = {k: v for p in edits(patches, "BoldFont") for k, v in p["Entries"].items()}
    for c, e in entries.items():
        idx = e["Dialogue"]["SpriteIndex"]
        assert e["Colored"]["SpriteIndex"] == idx
        x0, y0, x1, y1 = mg.cell_rect(idx, sheet.width)
        assert y1 <= sheet.height
        assert sheet.crop((x0, y0, x1, y1)).getbbox() is not None, c
        assert "LeftRightPadding" not in e
    # junimo text uses the base letter's junimo glyph: s (83) + 224
    assert entries["š"]["Junimo"]["SpriteIndex"] == 83 + 224
    assert entries["Š"]["Junimo"]["SpriteIndex"] == 51 + 224


def test_bold_caron_is_the_breve_mark_over_the_letter(content):
    sheet = Image.open(content / "LooseSprites" / "font_bold.png").convert("RGBA")
    glyphs, have = mg.bold_glyphs(sheet)
    assert have == ["–"]
    g = {x.char: x.image for x in glyphs}
    s = mg.bold_cell(sheet, "s")
    # the letter is untouched; the two mark rows sit one empty row above it, as on ğ
    assert g["š"].crop((0, 6, 8, 16)).tobytes() == s.crop((0, 6, 8, 16)).tobytes()
    assert not mg.row_empty(g["š"], 3) and not mg.row_empty(g["š"], 4) and mg.row_empty(g["š"], 5)
    assert not mg.row_empty(g["Š"], 1) and mg.row_empty(g["Š"], 3)
    # colours come only from the vanilla palette
    assert set(mg.pixels(g["“"])) <= {INK, SHADOW, (0, 0, 0, 0)}


def test_spritefont_glyph_metrics(bundle, content):
    out, patches = bundle
    tex = Image.open(out / "SpriteFont1.png")
    entries = {k: v for p in edits(patches, "SpriteFont1") for k, v in p["Entries"].items()}
    font = mg.load_spritefont(content, "SpriteFont1")
    for c, e in entries.items():
        r = e["SourceRect"]
        assert r["X"] + r["Width"] <= tex.width and r["Y"] + r["Height"] <= tex.height
        assert tex.crop((r["X"], r["Y"], r["X"] + r["Width"], r["Y"] + r["Height"])).getbbox() == (
            0, 0, r["Width"], r["Height"]), c  # tight box
        assert e["ScaleMetrics"] == 100
    s, sc = font.glyphs["s"], entries["š"]
    assert sc["LeftSideBearing"] == s["LeftSideBearing"] and sc["RightSideBearing"] == s["RightSideBearing"]
    assert "AboveBaseline" not in sc and "BelowBaseline" not in sc  # sits on the baseline like s
    assert sc["SourceRect"]["Height"] > s["BoundsInTexture"]["Height"]
    # – is the hyphen, wider, at the hyphen's height
    hy = font.glyphs["-"]
    assert entries["–"]["SourceRect"]["Width"] > hy["BoundsInTexture"]["Width"]
    assert entries["–"]["AboveBaseline"] == font.bottom("-")
    assert entries["„"].get("BelowBaseline") == -font.bottom(",")
    # Font Smasher puts the glyph's bottom on the baseline and keeps the line height
    g = pg.fs_glyph(sc, font.baseline, font.json["LineSpacing"])
    assert g["Cropping"]["Y"] + g["BoundsInTexture"]["Height"] == font.baseline
    assert g["Cropping"]["Height"] == font.json["LineSpacing"] + 1


def test_split_case_rejects_collisions():
    with pytest.raises(mg.GlyphError):
        mg.split_case({"ß": {}, "SS": {}, "ss": {}})
    assert mg.split_case({"Š": {}, "š": {}, "„": {}}) == [{"Š": {}}, {"š": {}, "„": {}}]


def test_preview_renders(bundle, content, tmp_path):
    out, _ = bundle
    written = pg.render(content, out, tmp_path / "preview", log=lambda *_: None)
    assert sorted(p.name for p in written) == sorted(
        f"glyph-preview-{n}.png" for n in ("BoldFont", "SpriteFont1", "SmallFont", "TinyFont"))
    assert pg.fallback("Šokolaad „Tere“ – ootan…") == 'Shokolaad "Tere" - ootan...'


def test_main_without_content(tmp_path, capsys):
    assert mg.main(["--content", str(tmp_path), "--out", str(tmp_path / "o")]) == 2
