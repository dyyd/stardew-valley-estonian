"""Import to-do (~/sdvet/work/import-todo.md, 2026-12-06): settled terms applied to the ui/items rows and recorded
in the glossary. The five imported groups get the same terms before import (tools/fix_import_batches.py); only
their rows that already carry a reviewed text are edited here. Run after tools/import_grok_review.py.

Usage (repo root):  uv run python tools/apply_import_todo.py [--db ~/sdvet/work/strings.db] [--no-backup] [--dry]
                                                             [--glossary ~/sdvet/work/glossary_decisions.json]
                                                             [--data ~/sdvet/work/corrections/apply_import_todo.json]

Same approach as tools/apply_owner_notes_4.py: idempotent, every change is a reviewed ``final_text`` (reviewer
"import-todo", a machine pass: rows with a person's review are skipped and reported, issue #19), the DB is backed up first to ``strings.db.bak-<YYYYMMDD>-pre-import-todo`` (once per day). The row
edits and glossary entries are in ``--data`` (``{"edits": [...], "glossary": [...]}``, kept outside the repo, see
``sdvet.corrections``). They cover:

* Festival names (owner rule 2026-12-06, already in the glossary): calendar/music titles, festival signs and
  booths, bundles, furniture/clothing and the Coldstar movie still said Luau, Flower Dance, Winter Star, Trout
  Derby, SquidFest, Desert Festival, Night Market ...
* Journey of the Prairie King = "Preeria kuninga teekond" (movie, notes and furniture rows already).
* Pierre's = "Pierre'i ..." (the owner keeps the 'i genitive).
* ``SeedShop.cs.9701`` ("a fresh") replaces the English article slot {1} of the PurchasedItem_* lines for
  vegetables, fruit and forage (ShopLocation.cs / FishShop.cs); the article itself is "" in every non-English
  language (Lexicon.getProperArticleForWord, ShopLocation.cs:44). The Estonian lines glue {1}{2}, so the slot must
  stay empty: "värske" would print "värskeKõrvits".
"""

from __future__ import annotations

import argparse
import datetime
import json
import shutil
from pathlib import Path

from apply_owner_notes_2 import EditError, target_text
from sdvet import corrections
from sdvet.build import choose, normalise
from sdvet.db import Store

REVIEWER = "import-todo"


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-import-todo")
    if dest.exists():
        return None
    shutil.copy2(path, dest)
    return dest


def apply(store: Store, edits: dict[tuple[str, str], corrections.Edit], dry: bool = False,
          guard: corrections.PersonGuard | None = None) -> list[tuple[str, str, str, str]]:
    """Returns the change log: (asset|key, en, old, new). Rows with a person's review are skipped and recorded in
    ``guard`` (``corrections.PersonGuard``, issue #19)."""
    guard = corrections.PersonGuard(store) if guard is None else guard
    log = []
    for (asset, key), edit in edits.items():
        row = store.db.execute("SELECT id, en FROM strings WHERE asset=? AND key=?", (asset, key)).fetchone()
        if row is None:
            raise EditError(f"no row {asset}|{key}")
        if guard.skip(row["id"], f"{asset}|{key}"):
            continue
        current, _ = choose(store, row["id"])
        new = normalise(target_text(current or "", edit), key)
        if new == current:
            continue
        log.append((f"{asset}|{key}", row["en"], current or "", new))
        if not dry:
            store.add_review(row["id"], "edit", new, needed_edit=True, reviewer=REVIEWER)
    return log


def update_glossary(path: Path, entries: list[dict], dry: bool = False) -> list[str]:
    """Replace the entries (matched by "en") in the glossary JSON list, or append them; returns the changed terms."""
    data = json.loads(path.read_text(encoding="utf-8"))
    done = []
    for new in entries:
        for i, e in enumerate(data):
            if e["en"] == new["en"]:
                if e != new:
                    data[i] = new
                    done.append(new["en"])
                break
        else:
            data.append(new)
            done.append(new["en"])
    if done and not dry:
        dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-import-todo")
        if not dest.exists():
            shutil.copy2(path, dest)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return done


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--glossary", type=Path, default=Path("~/sdvet/work/glossary_decisions.json").expanduser())
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--dry", action="store_true", help="print the changes, write nothing")
    ap.add_argument("--data", type=Path, default=corrections.default_path("apply_import_todo"))
    a = ap.parse_args(argv)
    data = corrections.load(a.data)
    if not a.no_backup and not a.dry:
        b = backup(a.db)
        print(f"backup: {b}" if b else "backup: already exists for today")
    store = Store(a.db)
    guard = corrections.PersonGuard(store)
    log = apply(store, corrections.key_edits(data["edits"]), dry=a.dry, guard=guard)
    print(("would change" if a.dry else "changed"), len(log), "rows")
    for where, en, old, new in log:
        print(f"  {where}\n    EN : {en}\n    old: {old}\n    new: {new}")
    guard.report()
    print("glossary updated:", update_glossary(a.glossary, data["glossary"], dry=a.dry) or "nothing")


if __name__ == "__main__":
    main()
