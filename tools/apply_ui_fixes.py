"""Owner in-game feedback of 2026-12-06: farm names left in English and the clunky advanced-options labels.

Usage (from the repo root):  uv run python tools/apply_ui_fixes.py [--db ~/sdvet/work/strings.db] [--no-backup]
                                                                  [--data ~/sdvet/work/corrections/apply_ui_fixes.json]
                                                                  [--dry]

Idempotent. Backs the DB up first to ``strings.db.bak-<YYYYMMDD>-pre-ui-fixes`` (once per day).

The texts are in ``--data`` (kept outside the repo, see ``sdvet.corrections``):
``{"candidates": [{"asset", "key", "text"}], "reviews": [{"asset", "key", "text"}]}``.

- ``candidates``: ``Name_Description`` farm tooltips whose ``claude-opus-5-5`` candidate kept the English farm
  name get a new candidate with the name translated in the style of the other farms (Metsafarm, Jõefarm ...).
- ``reviews``: advanced game options get reviewed ``final_text`` (reviewer "owner-feedback"), which the build
  prefers over any machine candidate.
"""

from __future__ import annotations

import argparse
import datetime
import shutil
from pathlib import Path

from sdvet import corrections
from sdvet.db import Store

ENGINE = "claude-opus-5-5"
REVIEWER = "owner-feedback"


def backup(db: Path) -> Path | None:
    dest = db.with_name(f"{db.name}.bak-{datetime.date.today():%Y%m%d}-pre-ui-fixes")
    if dest.exists():
        return None
    shutil.copy2(db, dest)
    return dest


def apply(store: Store, candidates: dict[tuple[str, str], str], reviews: dict[tuple[str, str], str],
          dry: bool = False) -> dict[str, int]:
    done = {"candidates": 0, "reviews": 0}
    for (asset, key), text in candidates.items():
        sid = store.row_id(asset, key)
        if not any(c["engine"] == ENGINE and c["text"] == text for c in store.candidates(sid)):
            if not dry:
                store.replace_candidate(sid, ENGINE, "eng", text, [])
            done["candidates"] += 1
    for (asset, key), text in reviews.items():
        sid = store.row_id(asset, key)
        if store.final_text(sid) != text:
            if not dry:
                store.add_review(sid, "edit", text, needed_edit=True, reviewer=REVIEWER)
            done["reviews"] += 1
    return done


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--data", type=Path, default=corrections.default_path("apply_ui_fixes"))
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--dry", action="store_true", help="count the changes, write nothing")
    a = ap.parse_args(argv)
    data = corrections.load(a.data)
    if not a.no_backup and not a.dry:
        b = backup(a.db)
        print(f"backup: {b}" if b else "backup: already exists for today")
    done = apply(Store(a.db), corrections.key_edits(data["candidates"]), corrections.key_edits(data["reviews"]), a.dry)
    print(("would change" if a.dry else "changed"), done)


if __name__ == "__main__":
    main()
