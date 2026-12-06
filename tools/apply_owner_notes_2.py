"""Owner in-game feedback #2 (2026-12-06): fonts, š/ž words, titles Wizard/Dwarf, skill names, settings labels.

Usage (from the repo root):  uv run python tools/apply_owner_notes_2.py [--db ~/sdvet/work/strings.db] [--no-backup]
                                                                       [--groups ui,items] [--dry]
                                                                       [--data ~/sdvet/work/corrections/apply_owner_notes_2.json]

Idempotent. Backs the DB up first to ``strings.db.bak-<YYYYMMDD>-pre-owner-notes-2`` (once per day). Every change
is stored as a reviewed ``final_text`` with reviewer "owner-feedback", so machine passes never overwrite it.

1. ``edits`` in ``--data`` (kept outside the repo, see ``sdvet.corrections``): explicit per-row changes, either a
   full new text or a list of (old, new) substring replacements applied to the row's current shipped text. A
   replacement whose ``old`` is gone and whose ``new`` is present counts as already applied. ``pending`` lists rows
   whose wording waits for an owner decision (``{"asset", "key", "why"}``).
2. Punctuation: every shipped row of ``--groups`` whose text changes under ``sdvet.build.normalise`` (dashes,
   curly quotes, ellipsis, no-break spaces) gets the normalised text as its final text. Since issue #1
   ``normalise`` keeps the full-mode characters (š ž „ “ ” … –); the build derives the sh/zh fallback.

Decisions behind the edits are recorded in ~/sdvet/work/glossary_decisions.json.
"""

from __future__ import annotations

import argparse
import datetime
import shutil
from pathlib import Path

from sdvet import corrections
from sdvet.build import choose, normalise
from sdvet.db import Store
from sdvet.extract import group_of

REVIEWER = "owner-feedback"

def backup(db: Path) -> Path | None:
    dest = db.with_name(f"{db.name}.bak-{datetime.date.today():%Y%m%d}-pre-owner-notes-2")
    if dest.exists():
        return None
    shutil.copy2(db, dest)
    return dest


class EditError(ValueError):
    pass


def target_text(current: str, edit: str | list[tuple[str, str]]) -> str:
    if isinstance(edit, str):
        return edit
    text = current
    for old, new in edit:
        n = text.count(old)
        if n == 1:
            text = text.replace(old, new)
        elif n == 0 and new in text:
            continue  # already applied
        else:
            raise EditError(f"{old!r} occurs {n} times in {current!r}")
    return text


def apply(store: Store, edits: dict[tuple[str, str], corrections.Edit], groups: set[str],
          dry: bool = False) -> list[tuple[str, str, str, str, str]]:
    """Returns the change log: (asset|key, kind, en, old, new)."""
    log = []

    def put(sid: int, where: str, kind: str, en: str, old: str | None, new: str) -> None:
        if old == new:
            return
        log.append((where, kind, en, old or "", new))
        if not dry:
            store.add_review(sid, "edit", new, needed_edit=True, reviewer=REVIEWER)

    for (asset, key), edit in edits.items():
        row = store.db.execute("SELECT id, en FROM strings WHERE asset=? AND key=?", (asset, key)).fetchone()
        if row is None:
            raise EditError(f"no row {asset}|{key}")
        current, _ = choose(store, row["id"])
        new = normalise(target_text(current or "", edit), key)
        put(row["id"], f"{asset}|{key}", "edit", row["en"], current, new)
    for r in store.db.execute("SELECT id, asset, key, en, grp FROM strings ORDER BY id").fetchall():
        if (r["grp"] or group_of(r["asset"])) not in groups:
            continue
        current, _ = choose(store, r["id"])
        if current is None:
            continue
        put(r["id"], f"{r['asset']}|{r['key']}", "punct", r["en"], current, normalise(current, r["key"]))
    return log


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--groups", default="ui,items")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--dry", action="store_true", help="print the changes, write nothing")
    ap.add_argument("--log", type=Path, help="write the change log (TSV) here")
    ap.add_argument("--data", type=Path, default=corrections.default_path("apply_owner_notes_2"))
    a = ap.parse_args(argv)
    data = corrections.load(a.data)
    if not a.no_backup and not a.dry:
        b = backup(a.db)
        print(f"backup: {b}" if b else "backup: already exists for today")
    groups = {g.strip() for g in a.groups.split(",") if g.strip()}
    log = apply(Store(a.db), corrections.key_edits(data["edits"]), groups, a.dry)
    kinds = {}
    for _, kind, *_ in log:
        kinds[kind] = kinds.get(kind, 0) + 1
    print(("would change" if a.dry else "changed"), kinds or "nothing")
    if a.log:
        with open(a.log, "w", encoding="utf-8") as f:
            f.write("asset|key\tkind\ten\told\tnew\n")
            for row in log:
                f.write("\t".join(x.replace("\t", " ").replace("\n", "\\n") for x in row) + "\n")
    print("pending owner decisions:")
    for p in data.get("pending", []):
        print(f"  {p['asset']}|{p['key']}: {p['why']}")


if __name__ == "__main__":
    main()
