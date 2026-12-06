"""Import the Grok 4.7 second-opinion reviews (``NNNN.review.json`` next to the batches) into the strings DB.

Usage (repo root):  uv run python tools/import_grok_review.py [--root ~/sdvet/work/batches] [--db ~/sdvet/work/strings.db]
                                                              [--groups maps,mail,dialogue,events,other] [--dry]
                                                              [--no-backup] [--log ~/sdvet/work/grok_review.tsv]
                                                              [--data ~/sdvet/work/corrections/import_grok_review.json]

A review file is ``{"batch", "reviewer", "rows": [{"id", "severity": "error"|"minor", "issue", "suggestion"}]}``;
``suggestion`` is the whole masked line. Every suggestion is stored as its own candidate (engine ``grok-review``,
source "multi"; re-importing replaces it). Its problems are the batch check (``sdvet.batches.validate``: placeholders,
untranslated) plus ``grok-flag:<severity>``, so the review queue shows flagged rows first; the build never ships a
``grok-review`` candidate by itself.

``auto`` in ``--data`` (``[{"id", "replace": [[old, new], ...]}]``, kept outside the repo, see
``sdvet.corrections``) lists the suggestions that fix a clear meaning or grammar error. They are applied as
substring edits to the row's current shipped text (the reviews were made before the pre-import fixes, so the full suggestion could undo
them), as a reviewed ``final_text`` with reviewer "grok-review-auto", and only when the suggestion passes the check.
``PROTECTED`` rows are never auto-applied: Grok flags their plural/formal "teie" as wrong, but Pierre speaks to a
married couple (2723) and Morris writes to Pierre formally on purpose (14337). Rows with a person's review are never
auto-applied either (``sdvet.corrections.PersonGuard``, issue #19); they are listed as skipped. Idempotent; the DB is
backed up once a day to ``strings.db.bak-<YYYYMMDD>-pre-grok-review``.
"""

from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import shutil
from pathlib import Path

from apply_owner_notes_2 import target_text
from sdvet import corrections
from sdvet.batches import validate
from sdvet.build import choose
from sdvet.db import Store
from sdvet.mask import mask, unmask

ENGINE = "grok-review"
REVIEWER = "grok-review-auto"
GROUPS = ("maps", "mail", "dialogue", "events", "other")

PROTECTED = {2723, 14337}


def import_reviews(store: Store, root: Path, groups, dry: bool = False) -> list[dict]:
    """Store every suggestion as a grok-review candidate; return one record per suggestion."""
    records = []
    for g in groups:
        for rf in sorted(glob.glob(str(Path(root) / g / "[0-9][0-9][0-9][0-9].review.json"))):
            review = json.loads(Path(rf).read_text(encoding="utf-8"))
            if not review.get("rows"):
                continue
            batch = json.loads(Path(rf.replace(".review.json", ".json")).read_text(encoding="utf-8"))
            batch_rows = {int(r["id"]): r for r in batch["rows"]}
            for s in review["rows"]:
                rid = int(s["id"])
                rec = {"file": f"{g}/{os.path.basename(rf)}", "id": rid, "severity": s.get("severity", ""),
                       "issue": s.get("issue", ""), "status": "stored"}
                db = store.db.execute("SELECT en FROM strings WHERE id=?", (rid,)).fetchone()
                if db is None or rid not in batch_rows or mask(db["en"])[0] != batch_rows[rid]["en"]:
                    rec["status"] = "stale"
                    records.append(rec)
                    continue
                tokens = mask(db["en"])[1]
                one = {"batch": batch["batch"], "rows": [{"id": rid, "et": s["suggestion"]}]}
                rec["check"] = validate({"batch": batch["batch"], "rows": [batch_rows[rid]]}, one, {rid: tokens})[rid]
                rec["text"] = unmask(s["suggestion"], tokens)
                if not dry:
                    store.replace_candidate(rid, ENGINE, "multi", rec["text"],
                                            rec["check"] + [f"grok-flag:{rec['severity']}"])
                records.append(rec)
    return records


def load_auto(path: Path) -> dict[int, list[tuple[str, str]]]:
    """The ``auto`` edits of the data file; a PROTECTED row in it is an error."""
    auto = corrections.id_edits(corrections.load(path)["auto"])
    clash = sorted(set(auto) & PROTECTED)
    if clash:
        raise corrections.DataError(f"{path}: protected rows {clash} must not be auto-applied")
    return auto


def auto_apply(store: Store, records: list[dict], auto: dict[int, list[tuple[str, str]]], protected=None,
               dry: bool = False, guard: corrections.PersonGuard | None = None) -> list[tuple]:
    """Apply the ``auto`` edits of rows whose suggestion was stored with a clean check. Returns (id, old, new).
    Rows with a person's review are skipped and recorded in ``guard`` (``corrections.PersonGuard``)."""
    protected = PROTECTED if protected is None else protected
    guard = corrections.PersonGuard(store) if guard is None else guard
    log = []
    for rec in records:
        rid = rec["id"]
        if rid not in auto or rid in protected or rec["status"] != "stored" or rec["check"]:
            continue
        if guard.skip(rid, rec["file"]):
            continue
        current, _ = choose(store, rid)
        if current is None:
            continue
        new = target_text(current, auto[rid])
        if new == current:
            continue
        log.append((rid, current, new))
        if not dry:
            store.add_review(rid, "edit", new, needed_edit=True, reviewer=REVIEWER)
    return log


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="~/sdvet/work/batches")
    ap.add_argument("--db", default="~/sdvet/work/strings.db")
    ap.add_argument("--groups", default=",".join(GROUPS))
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--log", default="~/sdvet/work/grok_review.tsv")
    ap.add_argument("--data", type=Path, default=corrections.default_path("import_grok_review"))
    a = ap.parse_args(argv)
    auto = load_auto(a.data)
    db = Path(os.path.expanduser(a.db))
    if not a.no_backup and not a.dry:
        dest = db.with_name(f"{db.name}.bak-{datetime.date.today():%Y%m%d}-pre-grok-review")
        if not dest.exists():
            shutil.copy2(db, dest)
            print("backup:", dest)
    store = Store(db)
    records = import_reviews(store, Path(os.path.expanduser(a.root)), a.groups.split(","), a.dry)
    guard = corrections.PersonGuard(store)
    applied = auto_apply(store, records, auto, dry=a.dry, guard=guard)
    done = {rid for rid, _, _ in applied} | {r["id"] for r in records if r["id"] in auto and
                                             (store.decision(r["id"]) or {}).get("reviewer") == REVIEWER}
    by = {}
    for r in records:
        k = (r["file"].split("/")[0], r["severity"], "clean" if not r.get("check") else "check-problems",
             r["status"])
        by[k] = by.get(k, 0) + 1
    print(("would store" if a.dry else "stored"), sum(r["status"] == "stored" for r in records), "grok-review candidates;",
          "stale", sum(r["status"] == "stale" for r in records))
    for k, n in sorted(by.items()):
        print("  ", *k, n)
    print(("would auto-apply" if a.dry else "auto-applied"), len(applied), "rows now;",
          len(done), "rows carry the grok-review-auto text")
    for rid, old, new in applied:
        print(f"  {rid}\n    old: {old}\n    new: {new}")
    guard.report()
    if not a.dry:
        with open(os.path.expanduser(a.log), "w", encoding="utf-8") as f:
            f.write("file\tid\tseverity\tcheck\tauto\tissue\tsuggestion\n")
            for r in records:
                auto = "auto" if r["id"] in done else ("protected" if r["id"] in PROTECTED else "queue")
                f.write("\t".join(str(x).replace("\t", " ").replace("\n", "\\n") for x in (
                    r["file"], r["id"], r["severity"], ",".join(r.get("check") or []), auto, r["issue"],
                    r.get("text", ""))) + "\n")


if __name__ == "__main__":
    main()
