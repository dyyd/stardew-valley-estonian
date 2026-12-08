"""Superseded options in the Images tab and ``sdvet.images_prune`` (issue #83): what is still referenced, the dry
run, archiving and deleting. Invented areas, texts and files only (never game art)."""

import json
import os
import re
import time

from test_review_images import A, by_id, imgdir  # noqa: F401 - the Images tab fixture (invented areas)

from sdvet import images_prune as pr
from sdvet.db import Store
from sdvet.review import images as im

SIGN, STOP = "Maps/spring_village@10,10,20,8", f"{A}@40,0,10,5"
C_HTML = f"""<div class=area><b>STOP</b><div class=muted>{A}@40,0,10,5</div><div class=row>
<figure><img src="old00.en.png" alt=""><figcaption>English</figcaption></figure>
<figure><img src="old00.c0.png" alt=""><figcaption>SEIS</figcaption></figure></div></div>"""


def fill(d):
    """Every image the fixture's pages name, plus an older C round for STOP, a stray render, a stale clean base."""
    (d / "previews" / "C").mkdir()
    (d / "previews" / "C" / "index.html").write_text(C_HTML)
    for page in ("E2", "D", "C"):
        for src in re.findall(r'src="([^"]+)"', (d / "previews" / page / "index.html").read_text()):
            (d / "previews" / page / src).write_bytes(b"\x89PNG fake")
    (d / "previews" / "E2" / "stray.c9.png").write_bytes(b"\x89PNG stray")
    (d / "clean").mkdir()
    for stem in ("Sheets_Signs@40,0,10,5", "Sheets_Signs@40,0,10,5~alt-base", "Gone_Sheet@1,1,1,1"):
        (d / "clean" / f"{stem}.png").write_bytes(b"\x89PNG clean")
    (d / "releases" / "0.1.0").mkdir(parents=True)
    (d / "releases" / "0.1.0" / "Text_x.png").write_bytes(b"\x89PNG release")


def run(d, db, pages=None):
    imageset = im.ImageSet(d, pages, textures=d.parent / "pack" / "textures.json", approved=d.parent / "fps.json",
                           releases=d.parent / "releases")
    data, cards, feedback = pr.load_cards(db, imageset)
    keep = pr.referenced(data, cards, feedback)
    return cards, pr.plan(d, imageset.page_roots, keep)


def names(paths, d):
    return {p.relative_to(d.resolve()).as_posix() for p in paths}


def test_older_rounds_and_unpicked_options_of_a_settled_card_are_superseded(imgdir, tmp_path):  # noqa: F811
    d, _ = imgdir
    fill(d)
    db = tmp_path / "s.db"
    Store(db).db.close()
    cards, pl = run(d, db)
    c = by_id(cards)
    # STOP: C is an older round than D, so C's option is superseded; D's is the current round, awaiting the owner
    stop = {i["file"]: i["superseded"] for i in c[STOP]["areas"][0]["alternatives"]}
    assert stop == {"cand00.c0.png": False, "old00.c0.png": True} and c[STOP]["current_page"] == "D"
    # the sign: the E2 report approved LAUD (c0), so its other option is superseded
    sign = {i["file"]: i["superseded"] for i in c[SIGN]["areas"][0]["alternatives"]}
    assert sign == {"g00a00.c0.png": False, "g00a00.c1.png": True}
    assert c[SIGN]["superseded"] == 1

    gone = names(pl["archive"], d)
    assert gone == {"previews/C/old00.c0.png", "previews/C/old00.en.png", "previews/C/index.html",  # a dead page
                    "previews/E2/g00a00.c1.png", "previews/E2/stray.c9.png",
                    "previews/D/g00a00.c0.png",  # left from an earlier run: no page names it
                    "clean/Gone_Sheet@1,1,1,1.png"}
    # crops, releases and the top-level JSON are never looked at
    assert not any(p.startswith(("crops/", "releases/")) for p in gone)

    # the owner picks the old C option for STOP: only the latest pick counts, so D's option is now superseded
    st = Store(db)
    fb = im.Feedback(st.db)
    fb.add(STOP, "approve", text="SEIS", choice={"page": "D", "file": "cand00.c0.png", "label": "SEIS"})
    fb.add(STOP, "approve", text="SEIS", choice={"page": "C", "file": "old00.c0.png", "label": "SEIS"})
    assert [r["resolution"] for r in fb.by_area()[STOP]] == ["superseded by approve", None]
    cards, pl = run(d, db)
    stop = {i["file"]: i["superseded"] for i in by_id(cards)[STOP]["areas"][0]["alternatives"]}
    assert stop == {"cand00.c0.png": True, "old00.c0.png": False}
    gone = names(pl["archive"], d)
    assert "previews/D/cand00.c0.png" in gone and "previews/C/old00.c0.png" not in gone
    assert "previews/C/index.html" not in gone  # the page keeps its picked image, so it keeps its files


def test_the_old_renders_of_a_card_the_owner_restarted_are_archived(imgdir, tmp_path, monkeypatch):  # noqa: F811
    d, _ = imgdir
    fill(d)
    db = tmp_path / "s.db"
    Store(db).db.close()
    real = im.module_dicts

    def dicts(path, names):
        if path.name == "image_superseded.py":  # tools/image_superseded.py, for the invented STOP card
            return {"SUPERSEDED": {STOP: "restarted"}, "SUPERSEDED_PAGES": ("E", "D", "C")}
        return real(path, names)

    monkeypatch.setattr(im, "module_dicts", dicts)
    cards, pl = run(d, db)
    stop = by_id(cards)[STOP]
    assert all(i["superseded"] for i in stop["areas"][0]["alternatives"]) and stop["current_page"] is None
    gone = names(pl["archive"], d)
    assert {"previews/D/cand00.c0.png", "previews/C/old00.c0.png", "previews/C/index.html"} <= gone
    assert "previews/E2/g00a00.c0.png" not in gone  # the sign was not restarted: its approved option stays


def test_dry_run_summary_apply_and_delete(imgdir, tmp_path, capsys):  # noqa: F811
    d, _ = imgdir
    fill(d)
    db = tmp_path / "s.db"
    Store(db).db.close()
    # an older copy of the E2 page in a second page folder (the VM's export folder): all of it goes
    other = tmp_path / "export" / "previews"
    (other / "E2").mkdir(parents=True)
    (other / "E2" / "index.html").write_text((d / "previews" / "E2" / "index.html").read_text())
    (other / "E2" / "g00a00.c0.png").write_bytes(b"\x89PNG old copy")
    old = time.time() - 3600
    os.utime(other / "E2" / "index.html", (old, old))
    before = {p for p in d.rglob("*") if p.is_file()}

    pr.main(["--db", str(db), "--images", str(d), "--pages", str(d / "previews"), str(other)])
    out = capsys.readouterr().out
    assert "dry run: 9 of" in out and "previews/C" in out and str(other / "E2") in out
    assert {p for p in d.rglob("*") if p.is_file()} == before  # nothing moved

    pr.main(["--db", str(db), "--images", str(d), "--pages", str(d / "previews"), str(other), "--apply"])
    day = time.strftime("%Y-%m-%d")
    arch = d / "archive" / day
    assert (arch / "previews" / "C" / "old00.c0.png").exists() and not (d / "previews" / "C").exists()
    assert (arch / "roots" / str(other / "E2").strip("/").replace("/", "_") / "g00a00.c0.png").exists()
    assert not (other / "E2").exists()
    moves = json.loads((arch / "manifest.json").read_text())
    assert len(moves) == 9 and all(m["to"].startswith(str(arch.resolve())) for m in moves)
    assert (d / "previews" / "E2" / "g00a00.c0.png").exists() and (d / "releases" / "0.1.0" / "Text_x.png").exists()

    # a second run finds nothing more (the archive is never scanned); --delete removes instead of moving
    (d / "previews" / "E2" / "stray.c8.png").write_bytes(b"\x89PNG stray")
    pr.main(["--db", str(db), "--images", str(d), "--apply", "--delete"])
    assert not (d / "previews" / "E2" / "stray.c8.png").exists()
    assert len(json.loads((arch / "manifest.json").read_text())) == 9


def test_after_archiving_the_api_links_no_missing_file(imgdir, tmp_path):  # noqa: F811
    """The older pages keep listing the archived renders; the cards must not link them (issue: VM run of #83)."""
    d, _ = imgdir
    fill(d)
    db = tmp_path / "s.db"
    Store(db).db.close()
    pr.main(["--db", str(db), "--images", str(d), "--apply"])
    assert (d / "previews" / "E2" / "index.html").exists() and not (d / "previews" / "E2" / "g00a00.c1.png").exists()
    imageset = im.ImageSet(d, textures=d.parent / "pack" / "textures.json", approved=d.parent / "fps.json",
                           releases=d.parent / "releases")
    imgs = im.Images(Store(db).db, imageset, sync_decisions=False)
    cards = imgs.listing()["cards"]

    def srcs(x):
        if isinstance(x, dict):
            if isinstance(x.get("src"), str):
                yield x["src"]
            for v in x.values():
                yield from srcs(v)
        elif isinstance(x, list):
            for v in x:
                yield from srcs(v)

    links = [s for s in srcs(cards) if s.startswith("/img/page/")]
    assert links and all(imgs.static(s[len("/img/"):]) is not None for s in links)
    sign = {i["file"]: i for i in by_id(cards)[SIGN]["areas"][0]["alternatives"]}
    gone = sign["g00a00.c1.png"]
    assert gone["src"] is None and gone["archived"] and gone["superseded"] and gone["state"] == "archived"
    assert sign["g00a00.c0.png"]["src"] and not sign["g00a00.c0.png"].get("archived")
    hist = [i for g in by_id(cards)[SIGN]["images"]["groups"] for i in g["images"] if i["file"] == "g00a00.c1.png"]
    assert hist and all(i["src"] is None and i["archived"] for i in hist)  # the history keeps it, unlinked
