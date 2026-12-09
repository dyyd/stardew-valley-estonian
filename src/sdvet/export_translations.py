"""Export the shipped Estonian text to ``data/translations/`` (issue #64), or check the committed export.

Usage:
    uv run python -m sdvet.export_translations [--db ~/sdvet/work/strings.db] [--content CONTENT_DIR]
                                               [--out data/translations]
    uv run python -m sdvet.export_translations --check [--out data/translations]

Run it after a review round and commit the result: ``git diff data/`` shows exactly which shipped lines changed.
On a machine without the master database (the VM's checkout is pull-only), ``python -m sdvet.sync_from_db`` runs it
on the database restored from the ``db-backup`` branch (notes/db-sync.md).
The format is described in ``sdvet.translations``. Only Estonian text, sources and hashes of the English are written;
the database is read, never changed.

``images.json`` comes from the same database: its image rows (``sdvet.images_sync``, run it first; without image rows
images.json is left as it is). When the unpacked game content (``--content``, ``SDVET_CONTENT``
or a usual place) and the generated textures (``tools/make_textures.py``) are there, the image and font source hashes
for ``sdvet.update_check`` (``data/translations/source-hashes.json``) are refreshed too.

``image-fingerprints.json`` comes from the database too: the approved fingerprints of the packaged images (table
``image_fingerprints``, issue #83), which the Images tab writes when the owner approves or picks an image. Packaging
(tools/make_textures.py, ``sdvet.build``) reads the committed file, so a machine without the database can build.
Without fingerprints in the database the file is left as it is.

``image-picks.json`` comes from the database too: the owner's picks of E2 renders that ship (table ``image_picks``,
``sdvet.pick_store``), which tools/image_picks.py builds. Without that table the file is left as it is.

``--check`` validates the committed files (CI): the schema, only the allowed fields, hash format, canonical order. It
needs no database and no game files. With ``--db`` it also compares the committed files with what an export from that
database would write (the text files, images.json, image-fingerprints.json and image-picks.json) and fails on any drift.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sdvet import image_fingerprints, paths, pick_store, translations
from sdvet.db import Store

DEFAULT_DB = Path("~/sdvet/work/strings.db").expanduser()


def expected(store: Store) -> dict[str, str]:
    """{path relative to the export dir: the text an export from ``store`` writes there}. Files the database has
    nothing for (no image rows, no fingerprints) are left out: the export leaves them as they are."""
    out: dict[str, str] = {}
    for asset, d in translations.collect(store).items():
        out[translations.asset_path(Path("."), asset).as_posix()] = translations.dumps(d)
    images = translations.image_data(store)
    if images is not None:
        out[translations.IMAGES_FILE] = translations.dumps(images)
    fps = image_fingerprints.db_load(store.db)
    if fps:
        out[translations.FINGERPRINTS_FILE] = image_fingerprints.dumps(fps)
    if pick_store.db_has_table(store.db):
        out[translations.PICKS_FILE] = pick_store.dumps(pick_store.db_load(store.db))
    return out


def drift(store: Store, out: Path) -> list[str]:
    """Committed files that differ from what an export from ``store`` would write."""
    want = expected(store)
    errs = []
    for rel, text in sorted(want.items()):
        path = out / rel
        if not path.exists():
            errs.append(f"{rel}: missing (the database has it)")
        elif path.read_text(encoding="utf-8") != text:
            errs.append(f"{rel}: differs from the database")
    text_dir = out / translations.TEXT
    if text_dir.exists():
        for path in sorted(text_dir.rglob("*.json")):
            rel = path.relative_to(out).as_posix()
            if rel not in want:
                errs.append(f"{rel}: not in the database's export")
    return errs


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.export_translations")
    ap.add_argument("--db", type=Path, help=f"master DB (default {DEFAULT_DB}; with --check: compare with it)")
    ap.add_argument("--out", type=Path, default=translations.EXPORT_DIR)
    ap.add_argument("--content", type=Path, help="unpacked game content, for the image and font source hashes")
    ap.add_argument("--check", action="store_true", help="only validate the committed export")
    a = ap.parse_args(argv)
    if a.check:
        errs = translations.validate(a.out)
        for e in errs[:100]:
            print(e)
        if errs:
            sys.exit(f"{len(errs)} problem(s) in {a.out}")
        n = len(list((a.out / translations.TEXT).rglob("*.json")))
        print(f"export OK: {n} asset files")
        if a.db is not None:
            if not a.db.expanduser().is_file():
                sys.exit(f"error: no database at {a.db}")
            errs = drift(Store(a.db.expanduser(), readonly=True), a.out)
            for e in errs[:100]:
                print(e)
            if errs:
                sys.exit(f"{len(errs)} file(s) in {a.out} differ from {a.db}: run python -m sdvet.export_translations "
                         "and commit")
            print(f"no drift from {a.db}")
        return
    a.db = (a.db or DEFAULT_DB).expanduser()
    if not a.db.is_file():
        sys.exit(f"error: no database at {a.db}")
    store = Store(a.db, readonly=True)  # the export never writes to the (master) database
    data = translations.collect(store)
    images = translations.image_data(store)
    changed, removed = translations.write(a.out, data, images)
    fp_changed = image_fingerprints.export_json(store.db, a.out / translations.FINGERPRINTS_FILE)
    changed += bool(fp_changed)
    changed += bool(pick_store.export_json(store.db, a.out / translations.PICKS_FILE))
    rows = sum(len(d["rows"]) for d in data.values())
    untr = sum(len(d["untranslated"]) for d in data.values())
    print(f"{len(data)} assets, {rows} shipped rows, {untr} untranslated hashes"
          + (f", {len(images['areas'])} image areas" if images else
             " (no image rows: run python -m sdvet.images_sync --db ... first; images.json left as it is)"))
    if fp_changed is None:
        print("note: no approved image fingerprints in the database (python -m sdvet.image_fingerprints import): "
              f"{translations.FINGERPRINTS_FILE} left as it is")
    print(f"files changed {changed}, removed {removed} under {a.out}")
    content = paths.find_content(a.content)
    from sdvet import update_check

    if paths.has_images(content):
        hashes = update_check.source_hashes(content, images or update_check.load_images(a.out))
        if update_check.write_hashes(a.out, hashes):
            print(f"source hashes refreshed: {a.out / update_check.HASHES_FILE}")
    else:
        print("note: game images not found (--content): source-hashes.json left as it is")
    errs = translations.validate(a.out)
    if errs:
        sys.exit(f"export is not well-formed: {errs[:5]}")


if __name__ == "__main__":
    main()
