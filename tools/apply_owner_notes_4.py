"""Owner decisions #4 (2026-12-06): Anchovy -> "Anshoovis" (was "Sardell").

Usage (from the repo root):  uv run python tools/apply_owner_notes_4.py [--db ~/sdvet/work/strings.db] [--no-backup]
                                                                       [--glossary ~/sdvet/work/glossary_decisions.json]
                                                                       [--dry] [--log changes.tsv]
                                                                       [--data ~/sdvet/work/corrections/apply_owner_notes_4.json]

Same approach as tools/apply_owner_notes_3.py (whose helpers it reuses): idempotent, every change is a reviewed
``final_text`` with reviewer "owner-feedback", the DB is backed up first to
``strings.db.bak-<YYYYMMDD>-pre-owner-notes-4`` (once per day), and the decision is recorded in the glossary.
The row edits and glossary entries are in ``--data`` (``{"edits": [...], "glossary": [...]}``, kept outside the
repo, see ``sdvet.corrections``).

Anchovy: Estonians read "Sardell" as "sausage"; the real word is "anšoovis", written "Anshoovis" because the fonts
have no š (same fallback as Artishokk / Baklazhaan). In the shipped ui+items rows the fish only occurs in its item
name (Strings/Objects|Anchovy_Name); its description does not name it, and the only other EN mention (in
Data/Festivals/summer11, an events row) is not shipped yet. The edits therefore hold the name row; ``leftovers``
scans every shipped row for a remaining "sardell…" and lists it, so a later import that brings the fish in under
the old name is caught (sardell in other meanings is not touched: Sardine = "Sardiin").
Inflection if the word ever appears in running text: anshoovis / anshoovise / anshoovist / anshoovisse; plural
anshoovised / anshoovisi / anshoovisi.

Run after apply_owner_notes_2.py and _3.py (notes #2 no longer contains this row).
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
from pathlib import Path

from apply_owner_notes_2 import REVIEWER, EditError, target_text
from sdvet import corrections
from sdvet.build import choose, normalise
from sdvet.db import Store
from sdvet.extract import group_of

# Superseded wording: the fish called "sardell" (any case/ending).
_OLD = re.compile(r"sardell", re.I)


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-owner-notes-4")
    if dest.exists():
        return None
    shutil.copy2(path, dest)
    return dest


def apply(store: Store, edits: dict[tuple[str, str], corrections.Edit],
          dry: bool = False) -> list[tuple[str, str, str, str]]:
    """Returns the change log: (asset|key, en, old, new)."""
    log = []
    for (asset, key), edit in edits.items():
        row = store.db.execute("SELECT id, en FROM strings WHERE asset=? AND key=?", (asset, key)).fetchone()
        if row is None:
            raise EditError(f"no row {asset}|{key}")
        current, _ = choose(store, row["id"])
        new = normalise(target_text(current or "", edit), key)
        if new == current:
            continue
        log.append((f"{asset}|{key}", row["en"], current or "", new))
        if not dry:
            store.add_review(row["id"], "edit", new, needed_edit=True, reviewer=REVIEWER)
    return log


def update_glossary(path: Path, glossary: list[dict], dry: bool = False) -> list[str]:
    """Replace the ``glossary`` entries (matched by "en") in the glossary JSON list, or append them."""
    entries = json.loads(path.read_text(encoding="utf-8"))
    done = []
    for new in glossary:
        for i, e in enumerate(entries):
            if e["en"] == new["en"]:
                if e != new:
                    entries[i] = new
                    done.append(new["en"])
                break
        else:
            entries.append(new)
            done.append(new["en"])
    if done and not dry:
        dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-owner-notes-4")
        if not dest.exists():
            shutil.copy2(path, dest)
        path.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return done


def leftovers(store: Store, groups: set[str]) -> list[str]:
    """Shipped rows that still carry the superseded wording."""
    out = []
    for r in store.db.execute("SELECT id, asset, key, en, grp FROM strings ORDER BY id").fetchall():
        if (r["grp"] or group_of(r["asset"])) not in groups:
            continue
        current, _ = choose(store, r["id"])
        if current and _OLD.search(current):
            out.append(f"{r['asset']}|{r['key']}: {current[:120]}")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--glossary", type=Path, default=Path("~/sdvet/work/glossary_decisions.json").expanduser())
    ap.add_argument("--groups", default="ui,items")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--dry", action="store_true", help="print the changes, write nothing")
    ap.add_argument("--log", type=Path, help="write the change log (TSV) here")
    ap.add_argument("--data", type=Path, default=corrections.default_path("apply_owner_notes_4"))
    a = ap.parse_args(argv)
    data = corrections.load(a.data)
    if not a.no_backup and not a.dry:
        b = backup(a.db)
        print(f"backup: {b}" if b else "backup: already exists for today")
    store = Store(a.db)
    log = apply(store, corrections.key_edits(data["edits"]), a.dry)
    print(("would change" if a.dry else "changed"), len(log), "rows")
    for where, en, old, new in log:
        print(f"  {where}\n    EN : {en}\n    old: {old}\n    new: {new}")
    if a.log:
        with open(a.log, "w", encoding="utf-8") as f:
            f.write("asset|key\ten\told\tnew\n")
            for row in log:
                f.write("\t".join(x.replace("\t", " ").replace("\n", "\\n") for x in row) + "\n")
    print("glossary updated:", update_glossary(a.glossary, data["glossary"], a.dry) or "nothing")
    left = leftovers(store, {g.strip() for g in a.groups.split(",") if g.strip()}) if not a.dry else []
    print("leftover superseded wording:", left or "none")


if __name__ == "__main__":
    main()
