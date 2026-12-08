"""Archive the image renders and preview pages that nothing refers to any more (issue #83).

    uv run python -m sdvet.images_prune [--db ~/sdvet/work/strings.db] [--images DIR] [--pages DIR ...]
                                        [--apply [--delete]] [--list]

Earlier image rounds left renders and pages behind: phase folders (B, C, D, E, E2, clean, phase-a, ...), per-option
PNGs, older copies of a page in another folder. This tool works out what is still **referenced** and moves the rest
to ``<images>/archive/<date>/`` (``--delete`` removes it instead). Without ``--apply`` it is a dry run: it prints, per
folder, how many files and bytes it would keep and archive.

Referenced (``referenced``), from the same cards the Images tab shows (``sdvet.review.images.build_cards`` with the
DB's feedback):

- the current clean bases: the whole clean page (``tools/image_clean.py`` writes it as one round),
  ``<images>/clean/<region>.png`` and its alternatives ``<region>~<alt>.png`` of every inventory region and every
  region on the clean page, and every clean base the cards show from their current round;
- the current round of every card (its newest phase page with an Estonian render, ``current_page``): every image of
  it (English, clean base, official variants, before/after, diff) and its options that are not superseded
  (``mark_superseded``): for an area still awaiting the owner, all of the current round's options;
- everything picked or approved: the latest pick per card (only the newest decision counts; picks superseded by a
  later one are not kept for that), the options the E2 report says the owner approved, the shipped renders;
- the page files (``index.html``, ``manifest.json``, ``report.json``) of every page that keeps at least one image.

Never touched: ``crops/``, ``tx/``, ``releases/`` (the PNGs of earlier releases), ``archive/``, the JSON files at the
top of ``<images>`` (inventory, transcriptions, decisions), the pack (``src/sdvet/pack_assets``) and any file that is
not a PNG or a page file. Scanned: the page folders (``--pages``, ``$SDVET_IMAGE_PAGES``, else ``<images>/previews``
and ``~/sdvet/work/export/images/previews``: the VM layout) and every other folder under ``<images>``.

Archive layout: a file under ``<images>`` goes to ``archive/<date>/<its path under images>``; a file of a page folder
outside ``<images>`` to ``archive/<date>/roots/<that folder's path with / as _>/<its path>``. ``archive/<date>/
manifest.json`` lists every move (from, to), so a file can be put back by hand.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import unquote

from sdvet.review import images as im

KEEP_DIRS = ("crops", "tx", "releases", "archive")  # under <images>: never scanned
PAGE_FILES = ("index.html", "manifest.json", "report.json")
ARCHIVE = "archive"


def _page_files(data: dict) -> dict[str, tuple[Path, Path]]:
    """{page name: (its html file, the folder its images are relative to)} of the pages the Images tab reads."""
    return {name: (pg["path"], im.page_dir(pg["path"])) for name, pg in data["pages"].items()}


def _file(base: Path, rel: str) -> Path:
    return (base / unquote(rel or "")).resolve()


def referenced(data: dict, cards: list[dict], feedback: dict[str, list[dict]]) -> set[Path]:
    """Every file still referenced (see the module doc), as resolved paths."""
    pages = _page_files(data)
    keep: set[Path] = set()

    def add(page: str | None, file: str | None) -> None:
        if page in pages and file:
            keep.add(_file(pages[page][1], file))

    for c in cards:
        cur = c.get("current_page") or im.current_page(c["images"]["groups"])
        for g in c["images"]["groups"]:
            if g["page"] == cur or g["page"] == "clean" or im.page_rank(g["page"]) is None:
                for i in g["images"]:
                    if i.get("role") not in im.PICK_ROLES:
                        add(g["page"], i["file"])
        for a in c["areas"]:
            for i in a["clean"]:
                if i.get("page") in ("clean", cur) or (i.get("page") and im.page_rank(i["page"]) is None):
                    add(i["page"], i["file"])
            for i in a["alternatives"]:
                if not i["superseded"]:
                    add(i["page"], i["file"])
        dec = im.latest_decision(feedback.get(c["id"], []))  # only the newest decision of a card counts
        raw = dec.get("choice") if dec else None
        # the pick as it resolves on the page now (im.resolve_choice: a rebuilt page may have renamed it); a pick
        # that no longer resolves keeps its file
        for ch in (c.get("choice"), raw if c.get("pick_lost") else None):
            if ch and ch.get("page") not in ("pack", "staging"):
                add(ch.get("page"), ch.get("file"))
    clean_regions = set()
    if "clean" in data["pages"]:  # the clean page is one current round (tools/image_clean.py writes it whole)
        for a in data["pages"]["clean"]["manifest"]["areas"]:
            clean_regions |= set(a.get("regions") or [])
            for i in a.get("images", []):
                add("clean", i.get("file"))
    if data.get("clean") and data["clean"].is_dir():  # tools/image_clean.py: <region>.png and <region>~<alt>.png
        stems = {g.replace("/", "_") for g in
                 [*(r["id"] for r in data["inventory"].get("regions", [])), *clean_regions]}
        for p in data["clean"].glob("*.png"):
            if p.stem.split("~")[0] in stems:
                keep.add(p.resolve())
    # a page that keeps any image keeps its own files
    for name, (html, base) in pages.items():
        if any(p.is_relative_to(base.resolve()) and p.suffix == ".png" and _in_page(p, name, html, base)
               for p in keep):
            keep.add(html.resolve())
            if html.name == "index.html":
                keep |= {(html.parent / f).resolve() for f in PAGE_FILES}
    return keep


def _in_page(p: Path, name: str, html: Path, base: Path) -> bool:
    """Whether a kept file belongs to this page: the page's own folder (``<root>/<name>/``)."""
    folder = html.parent if html.name == "index.html" else base / name
    return p.is_relative_to(folder.resolve())


def scan_roots(images: Path | None, page_roots: list[Path]) -> list[Path]:
    """Folders whose files may be archived: the page roots and every folder under ``<images>`` except KEEP_DIRS."""
    roots: list[Path] = []
    for p in page_roots:
        if p.is_dir():
            roots.append(p.resolve())
    if images and images.is_dir():
        for d in sorted(images.iterdir()):
            if d.is_dir() and d.name not in KEEP_DIRS:
                roots.append(d.resolve())
    out: list[Path] = []
    for r in sorted(set(roots), key=lambda p: len(p.parts)):
        if not any(r.is_relative_to(o) for o in out):
            out.append(r)
    return out


def candidates(roots: list[Path], images: Path | None) -> list[Path]:
    """Every PNG and page file under the roots (never under ``<images>/archive`` or another kept folder)."""
    skip = [(images / d).resolve() for d in KEEP_DIRS] if images else []
    out = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            d = Path(dirpath)
            dirnames[:] = [n for n in dirnames if not any((d / n).resolve() == s for s in skip)]
            for f in filenames:
                p = (d / f).resolve()
                if p.suffix == ".png" or f in PAGE_FILES or (p.suffix == ".html" and f != "index.html") \
                        or (f == "index.html" and p.parent != root):
                    out.append(p)
    return sorted(set(out))


def group_of(p: Path, roots: list[Path], depth: int = 2) -> str:
    """The folder a file is counted under in the summary: its root plus up to ``depth`` - 1 sub folders."""
    root = max((r for r in roots if p.is_relative_to(r)), key=lambda r: len(r.parts))
    rel = p.relative_to(root).parts[:-1][:depth - 1]
    return str(Path(root, *rel))


def plan(images: Path | None, page_roots: list[Path], keep: set[Path]) -> dict:
    roots = scan_roots(images, page_roots)
    files = candidates(roots, images)
    by_dir: dict[str, dict[str, list]] = defaultdict(lambda: {"keep": [0, 0], "archive": [0, 0]})
    archive = []
    for p in files:
        size = p.stat().st_size
        what = "keep" if p in keep else "archive"
        g = by_dir[group_of(p, roots)][what]
        g[0] += 1
        g[1] += size
        if what == "archive":
            archive.append(p)
    return {"roots": roots, "files": len(files), "archive": archive, "by_dir": dict(by_dir)}


def _mb(n: int) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.0f} kB"


def summary(pl: dict) -> str:
    lines = [f"{'folder':<64} {'keep':>16} {'archive':>16}"]
    tk, ta = [0, 0], [0, 0]
    for d in sorted(pl["by_dir"]):
        k, a = pl["by_dir"][d]["keep"], pl["by_dir"][d]["archive"]
        lines.append(f"{d:<64} {k[0]:>6} {_mb(k[1]):>9} {a[0]:>6} {_mb(a[1]):>9}")
        tk = [tk[0] + k[0], tk[1] + k[1]]
        ta = [ta[0] + a[0], ta[1] + a[1]]
    lines.append(f"{'total':<64} {tk[0]:>6} {_mb(tk[1]):>9} {ta[0]:>6} {_mb(ta[1]):>9}")
    return "\n".join(lines)


def archive_path(p: Path, images: Path, day: str) -> Path:
    base = images.resolve() / ARCHIVE / day
    if p.is_relative_to(images.resolve()):
        return base / p.relative_to(images.resolve())
    return base / "roots" / str(p.parent).strip("/").replace("/", "_") / p.name


def apply(pl: dict, images: Path, delete: bool = False, day: str | None = None) -> dict:
    """Move (or with ``delete`` remove) the planned files; empty folders left behind are removed."""
    day = day or date.today().isoformat()
    moves = []
    for p in pl["archive"]:
        if delete:
            p.unlink()
            moves.append({"from": str(p), "to": None})
            continue
        dst = archive_path(p, images, day)
        n = 1
        while dst.exists():
            dst = dst.with_name(f"{dst.stem}.{n}{dst.suffix}")
            n += 1
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), dst)
        moves.append({"from": str(p), "to": str(dst)})
    for root in pl["roots"]:
        for dirpath, _dirs, _files in sorted(os.walk(root), key=lambda t: -len(Path(t[0]).parts)):
            d = Path(dirpath)
            if d != root and not any(d.iterdir()):
                d.rmdir()
    if moves and not delete:
        man = images.resolve() / ARCHIVE / day / "manifest.json"
        old = json.loads(man.read_text(encoding="utf-8")) if man.exists() else []
        man.write_text(json.dumps(old + moves, indent=1) + "\n", encoding="utf-8")
    return {"moved" if not delete else "deleted": len(moves)}


def load_cards(db_path: Path | None, imageset: im.ImageSet) -> tuple[dict, list[dict], dict]:
    """The Images tab's cards with the DB's feedback (read-only)."""
    from sdvet import image_fingerprints as fp
    from sdvet.db import Store

    data = imageset.load()
    feedback: dict[str, list[dict]] = {}
    if db_path is not None:
        store = Store(db_path, readonly=True)
        has_fb = store.db.execute("SELECT 1 FROM sqlite_master WHERE name='image_feedback'").fetchone()
        feedback = im.Feedback(store.db).by_area() if has_fb else {}
        data = dict(data, approved_fps=fp.db_load(store.db) or data["approved_fps"])
    return data, im.build_cards(data, feedback), feedback


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.images_prune", description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db"),
                    help="master DB: the picks (default ~/sdvet/work/strings.db)")
    ap.add_argument("--images", type=Path, help="image folder (default ~/sdvet/images or ~/sdvet/work/images)")
    ap.add_argument("--pages", type=Path, nargs="*", help="folders with the phase pages (default: as the Images tab)")
    ap.add_argument("--apply", action="store_true", help="really archive (default: a dry run)")
    ap.add_argument("--delete", action="store_true", help="with --apply: delete instead of archiving")
    ap.add_argument("--list", action="store_true", help="also list every file that would be archived")
    a = ap.parse_args(argv)
    db = a.db.expanduser()
    if not db.is_file():
        sys.exit(f"error: no database at {db}: the picks are in it (give --db)")
    imageset = im.ImageSet(a.images, a.pages)
    if imageset.images is None:
        sys.exit("error: no image folder (inventory.json): give --images")
    data, cards, feedback = load_cards(db, imageset)
    keep = referenced(data, cards, feedback)
    pl = plan(imageset.images, imageset.page_roots, keep)
    unknown = sorted(p for p in data["pages"] if im.page_rank(p) is None)
    print(f"images {imageset.images}; pages {[str(p) for p in imageset.page_roots]}; db {db}")
    print(f"{len(cards)} cards, {sum(c['superseded'] for c in cards)} superseded options, "
          f"{len(data['pages'])} pages read ({', '.join(sorted(data['pages']))})"
          + (f"; pages not in PAGE_ORDER (never superseded by round): {unknown}" if unknown else ""))
    print(summary(pl))
    if a.list:
        for p in pl["archive"]:
            print("  " + str(p))
    if not a.apply:
        print(f"dry run: {len(pl['archive'])} of {pl['files']} files would be "
              f"{'deleted' if a.delete else f'moved to {imageset.images / ARCHIVE / date.today().isoformat()}'} "
              "(--apply to do it)")
        return
    res = apply(pl, imageset.images, delete=a.delete)
    print(res)


if __name__ == "__main__":
    main()
