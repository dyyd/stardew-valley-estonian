"""Owner decision #7 (2026-12-06, PR #20 / issue #19): rows whose shipped text the owner confirms as their own.

Usage (from the repo root):  uv run python tools/apply_owner_notes_7.py [--db ~/sdvet/work/strings.db] [--no-backup]
                                                                       [--dry] [--log changes.tsv]
                                                                       [--data ~/sdvet/work/corrections/apply_owner_notes_7.json]

Since #19 a person's review beats any later machine review (``Store.decision``). On a few rows a machine pass
(``import-todo``) had replaced an earlier owner edit with text the owner wants to keep, e.g. a translated game title.
This script stores that text again as the owner's own review (reviewer "owner-feedback"), so it keeps shipping
under the new rule.

Same approach as tools/apply_owner_notes_6.py: idempotent (a row whose deciding review is already a person's review
with the target text is left alone), and the DB is backed up first to
``strings.db.bak-<YYYYMMDD>-pre-owner-notes-7`` (once per day, with SQLite's online backup, so the DB may be in use).
``--data`` (kept outside the repo, see ``sdvet.corrections``) holds

* ``edits``: ``{"asset", "key", "text" | "replace"}`` rows; the result is stored as an "owner-feedback" edit.
"""

from __future__ import annotations

import argparse
import datetime
import sqlite3
from pathlib import Path

from apply_owner_notes_2 import REVIEWER, EditError, target_text
from sdvet import corrections
from sdvet.build import choose, normalise
from sdvet.db import Store, is_person


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-owner-notes-7")
    if dest.exists():
        return None
    src, dst = sqlite3.connect(path), sqlite3.connect(dest)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    return dest


def apply(store: Store, edits: dict[tuple[str, str], corrections.Edit],
          dry: bool = False) -> list[tuple[int, str, str, str, str, str]]:
    """Returns the change log: (id, asset|key, en, old, new, reviewer)."""
    log = []
    for (asset, key), edit in edits.items():
        row = store.db.execute("SELECT id, asset, key, en FROM strings WHERE asset=? AND key=?", (asset, key)).fetchone()
        if row is None:
            raise EditError(f"no row {asset}|{key}")
        current, _ = choose(store, row["id"])
        new = normalise(target_text(current or "", edit), key)
        decision = store.decision(row["id"])
        if decision is not None and is_person(decision["reviewer"]) and decision["text"] == new:
            continue
        log.append((row["id"], f"{asset}|{key}", row["en"], current or "", new, REVIEWER))
        if not dry:
            store.add_review(row["id"], "edit", new, needed_edit=True, reviewer=REVIEWER)
    return log


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--dry", action="store_true", help="print the changes, write nothing")
    ap.add_argument("--log", type=Path, help="write the change log (TSV) here")
    ap.add_argument("--data", type=Path, default=corrections.default_path("apply_owner_notes_7"))
    a = ap.parse_args(argv)
    data = corrections.load(a.data)
    if not a.no_backup and not a.dry:
        b = backup(a.db)
        print(f"backup: {b}" if b else "backup: already exists for today")
    store = Store(a.db)
    log = apply(store, corrections.key_edits(data["edits"]), dry=a.dry)
    print(("would change" if a.dry else "changed"), len(log), "rows")
    for sid, where, en, old, new, reviewer in log:
        print(f"  {sid} {where} ({reviewer})\n    EN : {en[:160]}\n    old: {old[:160]}\n    new: {new[:160]}")
    if a.log and log:
        with open(a.log, "w", encoding="utf-8") as f:
            f.write("id\tasset|key\ten\told\tnew\treviewer\n")
            for row in log:
                f.write("\t".join(str(x).replace("\t", " ").replace("\n", "\\n") for x in row) + "\n")


if __name__ == "__main__":
    main()
