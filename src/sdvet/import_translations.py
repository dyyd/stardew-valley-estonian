"""Load the committed Estonian text (``data/translations/``) into a database made from your own game files.

Usage:
    uv run python -m sdvet.extract ~/sdvet/content-unpacked my.db        # your game files -> database
    uv run python -m sdvet.import_translations my.db [--from data/translations] [--report import-report.md]
    uv run python -m sdvet.build --db my.db --groups ui,items,dialogue,events,mail,maps,other --out "pack/[CP] Eesti keel"

The build then ships the same pack as the one released from the master database (same game version). Rows whose
English changed since the export are imported as stale (``sdvet.translations``): they are not shipped, the report lists
them, and the review tool's "stale" filter finds them. Running the import again changes nothing.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from sdvet import translations
from sdvet.db import Store


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.import_translations")
    ap.add_argument("db", type=Path, help="database made by sdvet.extract")
    ap.add_argument("--from", dest="src", type=Path, default=translations.EXPORT_DIR)
    ap.add_argument("--report", type=Path, help="write the Markdown report (stale, missing, new rows) here")
    a = ap.parse_args(argv)
    if not a.db.is_file():
        raise SystemExit(f"error: no database at {a.db} (run python -m sdvet.extract first)")
    errs = translations.validate(a.src)
    if errs:
        raise SystemExit(f"error: {a.src} is not a well-formed export: {errs[:5]}")
    rep = translations.import_export(Store(a.db), translations.load(a.src))
    print(rep.summary())
    if a.report:
        a.report.write_text(rep.markdown(), encoding="utf-8")
        print(f"report: {a.report}")
    elif rep.stale or rep.missing:
        print("stale or missing rows: pass --report FILE for the list")


if __name__ == "__main__":
    main()
