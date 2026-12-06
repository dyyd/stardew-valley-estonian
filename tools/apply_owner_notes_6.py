"""Owner decision #6 (2026-12-06, issue #2): a Community Center bundle is "pakk" everywhere, never "kimp".

Usage (from the repo root):  uv run python tools/apply_owner_notes_6.py [--db ~/sdvet/work/strings.db] [--no-backup]
                                                                       [--glossary ~/sdvet/work/glossary_decisions.json]
                                                                       [--repo-glossary data/glossary_decisions.json]
                                                                       [--dry] [--log changes.tsv]
                                                                       [--data ~/sdvet/work/corrections/apply_owner_notes_6.json]

Same approach as tools/apply_owner_notes_5.py: idempotent, the DB is backed up first to
``strings.db.bak-<YYYYMMDD>-pre-owner-notes-6`` (once per day), and the decision is recorded in both glossary copies.

"kimp" (weak grade "kimb-": kimbu, kimbud, kimbus) is also the right word for a real bouquet (the Bouquet item, the
flower dance, Pierre's bouquet mail) and for a bunch (Marnie's amaranth), so there is no blanket rule: each row was
read in context. ``--data`` (kept outside the repo, see ``sdvet.corrections``) holds

* ``edits``: the bundle rows, as ``{"asset", "key", "replace": [[old, new], ...]}`` with the matching "pakk" form
  (kimp -> pakk, kimbu -> paki, kimpu -> pakki, kimbud -> pakid, kimpe -> pakke, kimpude -> pakkide, kimbus -> pakis);
  stored as reviewed text with reviewer "owner-feedback";
* ``keep``: ``{"asset", "key"}`` of the rows checked and left alone (bouquets, bunches);
* ``glossary``: the Bundle -> pakk entry.

Any row whose current text has a kimp/kimb form and is in neither list is printed as unchecked, so a later import
that brings in a new one is noticed.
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

ROOT = Path(__file__).resolve().parents[1]
_KIMP = re.compile(r"kim[pb]", re.I)
# SQL prefilter (LIKE is ASCII case-insensitive)
_LIKE = ("%kimp%", "%kimb%")


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-owner-notes-6")
    if dest.exists():
        return None
    shutil.copy2(path, dest)
    return dest


def update_glossary(path: Path, entries: list[dict], dry: bool = False, keep_backup: bool = True) -> list[str]:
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
        if keep_backup:
            dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-owner-notes-6")
            if not dest.exists():
                shutil.copy2(path, dest)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return done


def keys(items: list[dict]) -> set[tuple[str, str]]:
    return {(i["asset"], i["key"]) for i in items}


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
        if new == current:
            continue
        log.append((row["id"], f"{asset}|{key}", row["en"], current or "", new, REVIEWER))
        if not dry:
            store.add_review(row["id"], "edit", new, needed_edit=True, reviewer=REVIEWER)
    return log


def unchecked(store: Store, edits: dict, keep: set[tuple[str, str]]) -> list[str]:
    """Rows whose current text has a kimp/kimb form and that are neither edited nor marked as kept."""
    where = " OR ".join(["text LIKE ?"] * len(_LIKE))
    ids = [r[0] for r in store.db.execute(f"SELECT string_id FROM candidates WHERE {where} UNION "
                                          f"SELECT string_id FROM reviews WHERE {where} ORDER BY 1", _LIKE * 2)]
    out = []
    for sid in ids:
        r = store.db.execute("SELECT asset, key FROM strings WHERE id=?", (sid,)).fetchone()
        if (r["asset"], r["key"]) in edits or (r["asset"], r["key"]) in keep:
            continue
        current, _ = choose(store, sid)
        if current and _KIMP.search(current):
            out.append(f"{sid} {r['asset']}|{r['key']}: {current[:120]}")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--glossary", type=Path, default=Path("~/sdvet/work/glossary_decisions.json").expanduser())
    ap.add_argument("--repo-glossary", type=Path, default=ROOT / "data" / "glossary_decisions.json",
                    help="the repo copy, written without a backup; pass '' to skip")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--dry", action="store_true", help="print the changes, write nothing")
    ap.add_argument("--log", type=Path, help="write the change log (TSV) here")
    ap.add_argument("--data", type=Path, default=corrections.default_path("apply_owner_notes_6"))
    a = ap.parse_args(argv)
    data = corrections.load(a.data)
    if not a.no_backup and not a.dry:
        b = backup(a.db)
        print(f"backup: {b}" if b else "backup: already exists for today")
    store = Store(a.db)
    edits = corrections.key_edits(data["edits"])
    log = apply(store, edits, dry=a.dry)
    print(("would change" if a.dry else "changed"), len(log), "rows")
    for sid, where, en, old, new, reviewer in log:
        print(f"  {sid} {where} ({reviewer})\n    EN : {en[:160]}\n    old: {old[:160]}\n    new: {new[:160]}")
    if a.log and log:
        with open(a.log, "w", encoding="utf-8") as f:
            f.write("id\tasset|key\ten\told\tnew\treviewer\n")
            for row in log:
                f.write("\t".join(str(x).replace("\t", " ").replace("\n", "\\n") for x in row) + "\n")
    print("glossary updated:", update_glossary(a.glossary, data["glossary"], dry=a.dry) or "nothing")
    if str(a.repo_glossary) not in ("", "."):
        print("repo glossary updated:",
              update_glossary(a.repo_glossary, data["glossary"], dry=a.dry, keep_backup=False) or "nothing")
    print("unchecked kimp rows:", unchecked(store, edits, keys(data.get("keep", []))) or "none")


if __name__ == "__main__":
    main()
