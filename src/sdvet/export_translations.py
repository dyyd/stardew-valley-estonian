"""Export the shipped Estonian text to ``data/translations/`` (issue #64), or check the committed export.

Usage:
    uv run python -m sdvet.export_translations [--db ~/sdvet/work/strings.db] [--content CONTENT_DIR]
                                               [--out data/translations]
    uv run python -m sdvet.export_translations --check [--out data/translations]

Run it after a review round and commit the result: ``git diff data/`` shows exactly which shipped lines changed.
The format is described in ``sdvet.translations``. Only Estonian text, sources and hashes of the English are written;
the database is read, never changed.

``images.json`` comes from the same database: its image rows (``sdvet.images_sync``, run it first; without image rows
images.json is left as it is). When the unpacked game content (``--content``, ``SDVET_CONTENT``
or a usual place) and the generated textures (``tools/make_textures.py``) are there, the image and font source hashes
for ``sdvet.update_check`` (``data/translations/source-hashes.json``) are refreshed too.

``--check`` only validates the committed files (CI): the schema, only the allowed fields, hash format, canonical
order. It needs no database and no game files.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sdvet import paths, translations
from sdvet.db import Store

def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.export_translations")
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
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
        return
    if not a.db.is_file():
        sys.exit(f"error: no database at {a.db}")
    store = Store(a.db, readonly=True)  # the export never writes to the (master) database
    data = translations.collect(store)
    images = translations.image_data(store)
    changed, removed = translations.write(a.out, data, images)
    rows = sum(len(d["rows"]) for d in data.values())
    untr = sum(len(d["untranslated"]) for d in data.values())
    print(f"{len(data)} assets, {rows} shipped rows, {untr} untranslated hashes"
          + (f", {len(images['areas'])} image areas" if images else
             " (no image rows: run python -m sdvet.images_sync --db ... first; images.json left as it is)"))
    print(f"files changed {changed}, removed {removed} under {a.out}")
    content = paths.find_content(a.content)
    from sdvet import update_check

    if paths.has_images(content) and update_check.textures_available():
        hashes = update_check.source_hashes(content, images or update_check.load_images(a.out))
        if update_check.write_hashes(a.out, hashes):
            print(f"source hashes refreshed: {a.out / update_check.HASHES_FILE}")
    else:
        print("note: game images or textures.json not found: source-hashes.json left as it is")
    errs = translations.validate(a.out)
    if errs:
        sys.exit(f"export is not well-formed: {errs[:5]}")


if __name__ == "__main__":
    main()
