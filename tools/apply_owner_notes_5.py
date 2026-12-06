"""Owner decisions #5 (2026-12-06): Tiger Slime = "Tiigerlimukas", Yam = "Jamss"; the bundle frame "{0} pakk".

Usage (from the repo root):  uv run python tools/apply_owner_notes_5.py [--db ~/sdvet/work/strings.db] [--no-backup]
                                                                       [--glossary ~/sdvet/work/glossary_decisions.json]
                                                                       [--repo-glossary data/glossary_decisions.json]
                                                                       [--dry] [--log changes.tsv]
                                                                       [--data ~/sdvet/work/corrections/apply_owner_notes_5.json]

Same approach as tools/apply_owner_notes_4.py: idempotent, the DB is backed up first to
``strings.db.bak-<YYYYMMDD>-pre-owner-notes-5`` (once per day), and the decisions are recorded in both glossary copies.
The row edits and glossary entries are in ``--data`` (``{"edits": [...], "glossary": [...]}``, kept outside the
repo, see ``sdvet.corrections``).

1. ``retext`` (reviewer "owner-feedback") rewrites every row of every group whose current text has a superseded
   form, so any inflection or compound is caught, also in rows a later import brings in:
   * Tiigrilimukas -> Tiigerlimukas (compound with the nominative, like Tiigerforell): Tiigrilimuka muna ->
     Tiigerlimuka muna, Tiigrilimukate salu -> Tiigerlimukate salu.
   * bataat -> jamss, declined like "kass": the strong grade (bataat, bataati, bataate, bataatide ...) becomes
     jamss- (jamss, jamssi, jamsse, jamsside), the weak grade (bataadi, bataadid, bataadiga, Bataadiseemned ...)
     becomes jams- (jamsi, jamsid, jamsiga, Jamsiseemned). Glazed Yams = "Glasuuritud jamss".
2. ``edits`` (reviewer "import-todo"): Strings/UI JunimoNote_BundleName "{0} Bundle" was "Pakk: {0}", which reads
   wrong with the bundle names: {0} is Data/Bundles field 6 for the standard bundles, or Strings/BundleNames for
   remixed ones (NetWorldState.UpdateBundleDisplayNames), and the label is shown only through this frame
   (Bundle.cs hover text, JunimoNoteMenu page title). The remix names and the possessive standard ones are
   genitive attributes ("Laste", "Aia", "Sepa", "Koka"), so the frame is "{0} pakk" ("pakk" as in Chat_Bundle,
   AGO_CCB) and the standard names that were nominatives become genitives: Kevadsaak -> "Kevadsaagi pakk",
   Jõekalad -> "Jõekalade pakk". Names that already read as attributes stay: Kadunud, Seikleja, 2500g.

Run after apply_owner_notes_2.py .. _4.py and apply_import_todo.py.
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

TODO_REVIEWER = "import-todo"
ROOT = Path(__file__).resolve().parents[1]

_TIGER = re.compile(r"([Tt])iigrilimuk")
_YAM = re.compile(r"([Bb])ataa([td])")
_OLD = re.compile(r"tiigrilimuk|bataa[td]", re.I)
# SQL prefilter for rows whose candidates or reviews carry a superseded form (LIKE is ASCII case-insensitive)
_LIKE = ("%tiigrilimuk%", "%bataat%", "%bataad%")


def retext(text: str) -> str:
    text = _TIGER.sub(r"\1iigerlimuk", text)
    return _YAM.sub(lambda m: ("J" if m[1] == "B" else "j") + ("amss" if m[2] == "t" else "ams"), text)


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-owner-notes-5")
    if dest.exists():
        return None
    shutil.copy2(path, dest)
    return dest


def _suspects(store: Store) -> list[int]:
    where = " OR ".join(["text LIKE ?"] * len(_LIKE))
    rows = store.db.execute(f"SELECT string_id FROM candidates WHERE {where} UNION "
                            f"SELECT string_id FROM reviews WHERE {where} ORDER BY 1", _LIKE * 2).fetchall()
    return [r[0] for r in rows]


def apply(store: Store, edits: dict[tuple[str, str], corrections.Edit], rules: bool = True,
          dry: bool = False, guard: corrections.PersonGuard | None = None) -> list[tuple[int, str, str, str, str, str]]:
    """Returns the change log: (id, asset|key, en, old, new, reviewer); ``edits`` are stored with reviewer
    "import-todo", a machine reviewer, so rows with a person's review are skipped for them and recorded in
    ``guard`` (issue #19). The ``retext`` rules are the owner's decisions (reviewer "owner-feedback")."""
    guard = corrections.PersonGuard(store) if guard is None else guard
    log = []

    def change(row, current, new, reviewer):
        new = normalise(new, row["key"])
        if new == current:
            return
        log.append((row["id"], f"{row['asset']}|{row['key']}", row["en"], current or "", new, reviewer))
        if not dry:
            store.add_review(row["id"], "edit", new, needed_edit=True, reviewer=reviewer)

    if rules:
        for sid in _suspects(store):
            row = store.db.execute("SELECT id, asset, key, en FROM strings WHERE id=?", (sid,)).fetchone()
            current, _ = choose(store, sid)
            if current:
                change(row, current, retext(current), REVIEWER)
    for (asset, key), edit in edits.items():
        row = store.db.execute("SELECT id, asset, key, en FROM strings WHERE asset=? AND key=?", (asset, key)).fetchone()
        if row is None:
            raise EditError(f"no row {asset}|{key}")
        if guard.skip(row["id"], f"{asset}|{key}"):
            continue
        current, _ = choose(store, row["id"])
        change(row, current, target_text(current or "", edit), TODO_REVIEWER)
    return log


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
            dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-owner-notes-5")
            if not dest.exists():
                shutil.copy2(path, dest)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return done


def leftovers(store: Store) -> list[str]:
    """Rows (any group) whose current text still carries a superseded form."""
    out = []
    for sid in _suspects(store):
        current, _ = choose(store, sid)
        if current and _OLD.search(current):
            r = store.db.execute("SELECT asset, key FROM strings WHERE id=?", (sid,)).fetchone()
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
    ap.add_argument("--data", type=Path, default=corrections.default_path("apply_owner_notes_5"))
    a = ap.parse_args(argv)
    data = corrections.load(a.data)
    if not a.no_backup and not a.dry:
        b = backup(a.db)
        print(f"backup: {b}" if b else "backup: already exists for today")
    store = Store(a.db)
    guard = corrections.PersonGuard(store)
    log = apply(store, corrections.key_edits(data["edits"]), dry=a.dry, guard=guard)
    print(("would change" if a.dry else "changed"), len(log), "rows")
    for sid, where, en, old, new, reviewer in log:
        print(f"  {sid} {where} ({reviewer})\n    EN : {en[:160]}\n    old: {old[:160]}\n    new: {new[:160]}")
    guard.report()
    if a.log and log:
        with open(a.log, "w", encoding="utf-8") as f:
            f.write("id\tasset|key\ten\told\tnew\treviewer\n")
            for row in log:
                f.write("\t".join(str(x).replace("\t", " ").replace("\n", "\\n") for x in row) + "\n")
    print("glossary updated:", update_glossary(a.glossary, data["glossary"], dry=a.dry) or "nothing")
    if str(a.repo_glossary) not in ("", "."):
        print("repo glossary updated:",
              update_glossary(a.repo_glossary, data["glossary"], dry=a.dry, keep_backup=False) or "nothing")
    print("leftover superseded wording:", leftovers(store) or "none")


if __name__ == "__main__":
    main()
