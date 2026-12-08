"""A pick stores a fingerprint for every packaged region its card covers (VM run of #83): an older page's option
(no fingerprints in a report) is worked out from the render, and a card on four seasonal sheets gets all four copies
(the report's counterparts, else their renders). The backfill does the same for picks already in the DB. Invented
sheets, pixels, areas and texts only (never game art)."""

import json
import random

import pytest

from sdvet import image_fingerprints as fp
from sdvet.db import Store
from sdvet.review import images as im

Image = pytest.importorskip("PIL.Image")

SEASONS = ("spring", "summer", "fall", "winter")
FORM = "Sheets/Form@10,5,12,6"
SEASON_REGION = "Maps/{}_x@5,5,10,4"
SEASON_PIECE = "Maps/{}_x@4,4,12,6"  # the E2 patch's box (bigger than the inventory region)
SCALE = 3


def sheet(seed, size):
    rnd = random.Random(seed)
    img = Image.new("RGBA", size)
    img.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256), 255) for _ in range(size[0] * size[1])])
    return img


def magnify(img, box, scale):  # as tools/image_clean.magnify
    crop = img.crop(box)
    bg = Image.new("RGBA", crop.size, (255, 0, 255, 255))
    bg.alpha_composite(crop)
    return bg.resize((crop.width * scale, crop.height * scale), Image.NEAREST)


def lettered(img, box, seed):
    """The sheet with invented "letters" drawn in ``box`` (opaque pixels)."""
    out, rnd = img.copy(), random.Random(seed)
    for _ in range(12):
        out.putpixel((rnd.randrange(box[0], box[2]), rnd.randrange(box[1], box[3])), (250, 250, 240, 255))
    return out


def area_html(anchor, region, files):
    figs = "".join(f'<figure><img src="{f}" alt=""><figcaption>{cap}</figcaption></figure>' for f, cap in files)
    return f"<div class=area id='{anchor}'><b>X</b> <span class=muted>{region}</span><div class=row>{figs}</div></div>"


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(im, "recipe_patches", lambda: ([], "from the recipes"))
    monkeypatch.delenv(im.PAGES_ENV, raising=False)
    monkeypatch.setattr(im, "DEFAULT_PAGES", ())
    content, d = tmp_path / "content", tmp_path / "images"
    (content / "Sheets").mkdir(parents=True)
    (content / "Maps").mkdir()
    (d / "crops").mkdir(parents=True)
    expected = {}

    # the form: one region, picked on page B (no report.json, no fingerprints)
    form = sheet(1, (40, 20))
    form.putpixel((11, 6), (10, 20, 30, 0))  # a transparent pixel the render keeps: its exact RGBA is kept
    form.save(content / "Sheets" / "Form.png")
    done = lettered(form, (12, 6, 21, 10), 2)
    vb = (6, 2, 26, 14)
    (d / "previews" / "B").mkdir(parents=True)
    magnify(form, vb, SCALE).save(d / "previews" / "B" / "cand04.en.png")
    magnify(done, vb, SCALE).save(d / "previews" / "B" / "cand04.c0.png")
    (d / "previews" / "B" / "index.html").write_text(area_html("", FORM, [("cand04.en.png", "English"),
                                                                           ("cand04.c0.png", "<b>VORM</b>")]))
    expected[FORM] = fp.pixel_hash(done.crop((10, 5, 22, 11)))

    # the sign on four seasonal sheets: E2 renders each; the report has fingerprints for spring, summer and fall only
    (d / "previews" / "E2").mkdir(parents=True)
    html, report = [], []
    for k, s in enumerate(SEASONS):
        sh = sheet(10 + k, (30, 16))
        sh.save(content / "Maps" / f"{s}_x.png")
        out = lettered(sh, (5, 5, 15, 9), 20 + k)
        stem = f"g00a{k:02d}"
        magnify(sh, (0, 0, 24, 14), 4).save(d / "previews" / "E2" / f"{stem}.en.png")
        magnify(out, (0, 0, 24, 14), 4).save(d / "previews" / "E2" / f"{stem}.c0.png")
        region = SEASON_REGION.format(s)
        html.append(area_html(f"r-{region}", region, [(f"{stem}.en.png", "English"),
                                                      (f"{stem}.c0.png", "<b>SILT</b> — fits")]))
        piece = SEASON_PIECE.format(s)
        expected[piece] = fp.pixel_hash(out.crop((4, 4, 16, 10)))
        opt = {"text": "SILT", "fits": True, "file": f"{stem}.c0.png"}
        if s != "winter":
            opt["fingerprints"] = {piece: expected[piece]}
        else:  # no report fingerprint: the region itself, worked out from the winter render
            expected[region] = fp.pixel_hash(out.crop((5, 5, 15, 9)))
            del expected[piece]
        report.append({"region": region, "status": "fits", "options": [opt]})
    (d / "previews" / "E2" / "index.html").write_text("".join(html))
    (d / "previews" / "E2" / "report.json").write_text(json.dumps({"areas": report}))

    regions = [{"id": FORM, "asset": "Sheets/Form", "rect": [10, 5, 12, 6], "crops": {}}]
    regions += [{"id": SEASON_REGION.format(s), "asset": f"Maps/{s}_x", "rect": [5, 5, 10, 4], "crops": {}}
                for s in SEASONS]
    sign = {"kind": "text", "phase": "E", "what": "bridge sign", "en": "SIGN", "et": "SILT"}
    tx = {FORM: {"kind": "text", "phase": "B", "what": "form line", "en": "FORM", "et": "VORM"},
          **{SEASON_REGION.format(s): sign for s in SEASONS}}
    (d / "inventory.json").write_text(json.dumps({"regions": regions}))
    (d / "transcriptions.json").write_text(json.dumps(tx))
    (d / "decisions.json").write_text(json.dumps({"decisions": {}}))
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "textures.json").write_text("[]")
    imageset = im.ImageSet(d, textures=pack / "textures.json", approved=tmp_path / "fps.json",
                           releases=tmp_path / "releases")
    return imageset, content, expected


SIGN_CARD = SEASON_REGION.format("spring")
FALL_PICK = {"page": "E2", "file": "g00a02.c0.png", "label": "SILT"}
FORM_PICK = {"page": "B", "file": "cand04.c0.png", "label": "VORM"}


def test_a_pick_stores_every_piece_of_its_card(world, tmp_path):
    imageset, content, expected = world
    store = Store(tmp_path / "s.db")
    images = im.Images(store.db, imageset, sync_decisions=False, content=content)
    st, res = images.save({"area": SIGN_CARD, "action": "approve", "choice": FALL_PICK})
    assert st == 200 and res["fingerprints_missing"] == []
    st, res = images.save({"area": FORM, "action": "approve", "choice": FORM_PICK})
    assert st == 200 and res["fingerprints_approved"] == [FORM]
    got = {k: v["fingerprint"] for k, v in fp.db_load(store.db).items()}
    assert got == expected  # four seasonal copies (three from the report, winter worked out) and the page-B pick
    assert fp.db_load(store.db)[FORM]["card"] == FORM


def test_without_game_content_the_missing_pieces_are_reported(world, tmp_path):
    imageset, _, _ = world
    images = im.Images(Store(tmp_path / "s.db").db, imageset, sync_decisions=False, content=tmp_path / "none")
    st, res = images.save({"area": FORM, "action": "approve", "choice": FORM_PICK})
    assert res["fingerprints_approved"] == [] and res["fingerprints_missing"] == [FORM]


def test_backfill_fills_the_open_picks_and_is_idempotent(world, tmp_path, capsys):
    imageset, content, expected = world
    db = tmp_path / "s.db"
    store = Store(db)
    fb = im.Feedback(store.db)
    # the VM's state: both picks made before this fix; the fall pick stored fall and spring only
    fb.add(SIGN_CARD, "approve", text="SILT", choice=FALL_PICK, created="2026-12-07 10:00:00")
    fb.add(FORM, "approve", text="VORM", choice=FORM_PICK, created="2026-12-07 10:01:00")
    fb.add("Maps/fall_x@5,5,10,4", "comment", text="not a pick")
    old = {SEASON_PIECE.format(s): {"card": SIGN_CARD, "fingerprint": expected[SEASON_PIECE.format(s)],
                                    "approved": "2026-12-07", "by": "owner-review"} for s in ("fall", "spring")}
    old["Maps/summer_x@4,4,12,6"] = {"card": SIGN_CARD, "fingerprint": "0" * 16, "approved": "2026-11-01", "by": "x"}
    fp.db_store(store.db, old)

    im.main(["backfill-fingerprints", "--db", str(db), "--images", str(imageset.images), "--textures",
             str(imageset.textures), "--content", str(content), "--dry-run"])
    res = json.loads(capsys.readouterr().out)
    assert res["picks"] == 2 and sorted(res["changed"][SIGN_CARD]) == ["Maps/summer_x@4,4,12,6",
                                                                       SEASON_REGION.format("winter")]
    assert res["changed"][FORM] == [FORM] and res["missing"] == {}
    assert fp.db_load(store.db)["Maps/summer_x@4,4,12,6"]["fingerprint"] == "0" * 16  # the dry run wrote nothing

    im.main(["backfill-fingerprints", "--db", str(db), "--images", str(imageset.images), "--textures",
             str(imageset.textures), "--content", str(content)])
    capsys.readouterr()
    got = fp.db_load(Store(db).db)
    assert {k: v["fingerprint"] for k, v in got.items()} == expected
    assert got[FORM]["approved"] == "2026-12-07" and got[FORM]["by"] == "owner-review"  # the pick's date and reviewer

    im.main(["backfill-fingerprints", "--db", str(db), "--images", str(imageset.images), "--textures",
             str(imageset.textures), "--content", str(content)])
    assert json.loads(capsys.readouterr().out)["changed"] == {}  # nothing left to do


# --- picks survive a page rebuild (VM run of #86) ----------------------------------------------------------------

FALL_NEW = "g00a03.c0.png"  # the fall render after the rebuild: one area inserted before it


def rebuild_e2(d):
    """E2 rebuilt with an extra area first and positional names (as E2 named them before): every season's render
    moves one number up, so the old fall file name is now summer's. The old page is kept in ``old-previews``."""
    import shutil
    e2 = d / "previews" / "E2"
    shutil.copytree(e2, d.parent / "old-previews" / "E2")
    html, rep = (e2 / "index.html").read_text(), (e2 / "report.json").read_text()
    for k in reversed(range(4)):
        for suf in ("en", "c0"):
            (e2 / f"g00a{k:02d}.{suf}.png").rename(e2 / f"g00a{k + 1:02d}.{suf}.png")
        html, rep = html.replace(f"g00a{k:02d}.", f"g00a{k + 1:02d}."), rep.replace(f"g00a{k:02d}.", f"g00a{k + 1:02d}.")
    shutil.copy(e2 / "g00a01.c0.png", e2 / "g00a00.c0.png")
    extra = "Maps/other_x@1,1,4,4"
    html = area_html(f"r-{extra}", extra, [("g00a00.c0.png", "<b>SILT</b>")]) + html
    rep = json.loads(rep)
    rep["areas"].insert(0, {"region": extra, "options": [{"text": "SILT", "file": "g00a00.c0.png",
                                                          "fingerprints": {f"{extra}": "e" * 16}}]})
    (e2 / "index.html").write_text(html)
    (e2 / "report.json").write_text(json.dumps(rep))


def fall_fp(world):
    return world[2][SEASON_PIECE.format("fall")]


def test_a_pick_made_now_survives_a_rebuild_that_renumbers_the_page(world, tmp_path):
    imageset, content, expected = world
    store = Store(tmp_path / "s.db")
    images = im.Images(store.db, imageset, sync_decisions=False, content=content)
    images.save({"area": SIGN_CARD, "action": "approve", "choice": FALL_PICK})
    stored = im.Feedback(store.db).by_area()[SIGN_CARD][-1]["choice"]
    assert stored["region"] == SEASON_REGION.format("fall") and stored["fingerprints"] == {
        SEASON_PIECE.format("fall"): expected[SEASON_PIECE.format("fall")]}
    rebuild_e2(imageset.images)
    card = {c["id"]: c for c in im.Images(store.db, imageset, sync_decisions=False).cards()}[SIGN_CARD]
    assert card["choice"]["file"] == FALL_NEW and not card["pick_lost"]
    fall = next(a for a in card["areas"] if a["region"] == SEASON_REGION.format("fall"))
    assert [i["file"] for i in fall["alternatives"] if i["picked"]] == [FALL_NEW]
    assert not any(i["picked"] for a in card["areas"] if a is not fall for i in a["alternatives"])


def test_resolve_picks_moves_an_old_pick_to_the_same_render(world, tmp_path, capsys):
    imageset, content, expected = world
    db = tmp_path / "s.db"
    fb = im.Feedback(Store(db).db)
    fb.add(SIGN_CARD, "approve", text="SILT", choice=FALL_PICK)  # stored before #89: page, file and label only
    fb.add(FORM, "approve", text="VORM", choice=FORM_PICK)
    rebuild_e2(imageset.images)
    args = ["resolve-picks", "--db", str(db), "--images", str(imageset.images), "--textures", str(imageset.textures),
            "--old-pages", str(imageset.images.parent / "old-previews")]
    im.main([*args, "--dry-run"])
    rows = {r["card"]: r for r in json.loads(capsys.readouterr().out)}
    assert rows[SIGN_CARD]["old"] == FALL_PICK["file"] and rows[SIGN_CARD]["new"] == FALL_NEW
    assert rows[SIGN_CARD]["check"] == "same" and not rows[SIGN_CARD]["stored"]
    assert rows[FORM]["new"] == FORM_PICK["file"]  # page B was not rebuilt
    im.main(args)
    capsys.readouterr()
    ch = im.Feedback(Store(db).db).by_area()[SIGN_CARD][-1]["choice"]
    assert ch["file"] == FALL_NEW and ch["region"] == SEASON_REGION.format("fall")
    assert ch["fingerprints"] == {SEASON_PIECE.format("fall"): expected[SEASON_PIECE.format("fall")]}
    card = {c["id"]: c for c in im.Images(Store(db).db, imageset, sync_decisions=False).cards()}[SIGN_CARD]
    assert card["choice"]["file"] == FALL_NEW and card["current_page"] == "E2"
    im.main(args)  # again: nothing to change
    assert not any(r["stored"] for r in json.loads(capsys.readouterr().out))


def test_a_pick_whose_render_is_gone_is_flagged(world, tmp_path):
    imageset, _, _ = world
    db = tmp_path / "s.db"
    im.Feedback(Store(db).db).add(SIGN_CARD, "approve", text="GONE",
                                  choice={"page": "E2", "file": "zz.png", "label": "GONE"})
    card = {c["id"]: c for c in im.Images(Store(db).db, imageset, sync_decisions=False).cards()}[SIGN_CARD]
    assert card["pick_lost"] and any(f.startswith("pick lost") for f in card["flags"])


def test_e2_file_names_do_not_move_when_an_area_is_added():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import image_e2

    def names(regions):
        seen, out = {}, {}
        for r in regions:
            stem = image_e2.stable_stem(r, seen)
            used: set = set()
            out[(r, stem)] = [image_e2.option_file(stem, t, used) for t in ("SILT", "SILD", "SILT")]
        return out

    before = names(["Maps/fall_x@5,5,10,4", "Maps/spring_x@5,5,10,4"])
    after = names(["Maps/aaa@1,1,1,1", "Maps/fall_x@5,5,10,4", "Maps/spring_x@5,5,10,4"])
    assert all(after[k] == v for k, v in before.items())
    files = before[("Maps/fall_x@5,5,10,4", "r-Maps_fall_x_5_5_10_4")]
    assert len(set(files)) == 3 and files[2].endswith("_2.png")  # a repeated text gets its own file
    seen = {}
    assert [image_e2.stable_stem("A/b@1,1,1,1", seen) for _ in range(2)] == ["r-A_b_1_1_1_1", "r-A_b_1_1_1_1_2"]


def test_vm_sequence_resolve_before_the_rebuild_then_after(world, tmp_path, capsys):
    """The VM: picks made on the old E2 (positional names, file and label only). resolve-picks on the old page stores
    each pick's source area and fingerprints; after E2 is rebuilt, resolve-picks moves them to the same renders."""
    imageset, _, expected = world
    db = tmp_path / "s.db"
    im.Feedback(Store(db).db).add(SIGN_CARD, "approve", text="SILT", choice=FALL_PICK)
    args = ["resolve-picks", "--db", str(db), "--images", str(imageset.images), "--textures", str(imageset.textures)]
    im.main(args)
    row = json.loads(capsys.readouterr().out)[0]
    assert row["new"] == FALL_PICK["file"] and row["region"] == SEASON_REGION.format("fall") and row["stored"]
    rebuild_e2(imageset.images)
    im.main(args)
    row = json.loads(capsys.readouterr().out)[0]
    assert row["old"] == FALL_PICK["file"] and row["new"] == FALL_NEW and row["check"] == "same" and row["stored"]
