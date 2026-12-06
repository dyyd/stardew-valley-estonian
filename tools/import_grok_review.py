"""Import the Grok 4.7 second-opinion reviews (``NNNN.review.json`` next to the batches) into the strings DB.

Usage (repo root):  uv run python tools/import_grok_review.py [--root ~/sdvet/work/batches] [--db ~/sdvet/work/strings.db]
                                                              [--groups maps,mail,dialogue,events,other] [--dry]
                                                              [--no-backup] [--log ~/sdvet/work/grok_review.tsv]
                                                              [--data ~/sdvet/work/corrections/import_grok_review.json]
                                                              [--glossary data/glossary_decisions.json]
                                                              [--content <unpacked game content, for the fonts>]

A review file is ``{"batch", "reviewer", "rows": [{"id", "severity": "error"|"minor", "issue", "suggestion"}]}``;
``suggestion`` is the whole masked line. Every suggestion is stored as its own candidate (engine ``grok-review``,
source "multi"; re-importing replaces it). Its problems are the batch check (``sdvet.batches.validate``: placeholders,
untranslated) plus ``grok-flag:<severity>``, so the review queue shows flagged rows first; the build never ships a
``grok-review`` candidate by itself.

The Estonian the reviewer saw is ``NNNN.remote.out.json`` when present (the reviewer's copy, kept aside when the local
``NNNN.out.json`` was edited after the batch went out for review), else ``NNNN.out.json``.

``auto`` in ``--data`` (``[{"id", "replace": [[old, new], ...]}]``, kept outside the repo, see
``sdvet.corrections``) lists the suggestions that fix a clear meaning or grammar error. They are applied as
substring edits to the row's current shipped text, as a reviewed ``final_text`` with reviewer "grok-review-auto".
A listed row is skipped (and reported by reason, see ``SKIP_REASONS``) when:

- ``protected``: in ``PROTECTED``: Grok flags their plural/formal "teie" as wrong, but Pierre speaks to a married
  couple (2723) and Morris writes to Pierre formally on purpose (14337);
- ``person``: a person reviewed or flagged the row (``sdvet.corrections.PersonGuard``, issue #19);
- ``changed``: the shipped text differs (beyond whitespace) from the text the reviewer saw: the row was edited after
  the review (many flags were fixed at import), so the suggestion may undo that edit;
- ``checks``: the suggestion or the edited text fails a hard check: placeholders exactly once, no case ending glued to
  a runtime insert, characters the fonts can draw, and no ``FALLBACK_FORBIDDEN`` character that the English line
  lacks beyond the full-mode set (š ž Š Ž „ “ ” … –, issue #23: the build derives the sh/zh / ASCII fallback);
- ``glossary``: the edit brings in a spelling a glossary decision rejected, or drops the approved term
  (``data/glossary_decisions.json``).

Idempotent; the DB is backed up once a day to ``strings.db.bak-<YYYYMMDD>-pre-grok-review``.
"""

from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import re
import shutil
from pathlib import Path

from apply_owner_notes_2 import target_text
from sdvet import corrections
from sdvet.batches import validate
from sdvet.build import choose
from sdvet.db import Store
from sdvet.mask import mask, unmask
from sdvet.review.api import FALLBACK_FORBIDDEN, Review
from sdvet.textmode import allowed_chars

ENGINE = "grok-review"
REVIEWER = "grok-review-auto"
GROUPS = ("maps", "mail", "dialogue", "events", "other")
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GLOSSARY = ROOT / "data" / "glossary_decisions.json"

PROTECTED = {2723, 14337}
SKIP_REASONS = ("protected", "person", "changed", "checks", "glossary")


def _seen_texts(review_file: str) -> dict[int, str]:
    """The masked Estonian the reviewer saw for each row of the batch (see the module docstring)."""
    remote = Path(review_file.replace(".review.json", ".remote.out.json"))
    local = Path(review_file.replace(".review.json", ".out.json"))
    path = remote if remote.exists() else local
    if not path.exists():
        return {}
    return {int(r["id"]): r.get("et", "") for r in json.loads(path.read_text(encoding="utf-8")).get("rows", [])}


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
            seen = _seen_texts(rf)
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
                rec["en"] = db["en"]
                rec["seen"] = unmask(seen[rid], tokens) if rid in seen else None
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


def load_glossary(path: Path | None) -> list[dict]:
    if path is None or not Path(path).exists():
        return []
    return json.loads(Path(path).read_text(encoding="utf-8"))


def changed_since_review(current: str, seen: str | None) -> bool:
    """True when the shipped text is not the text the reviewer saw (whitespace differences don't count)."""
    return seen is None or "".join(current.split()) != "".join(seen.split())


def hard_errors(checker: Review, en: str, text: str) -> list[str]:
    """The review tool's blocking checks plus no character outside what the pack ships: the full-mode characters
    (š ž „ “ ” … –) are fine since issue #23, the build derives their fallback; others (em dash, ’, no-break space)
    are not."""
    errors = list(checker.problems(en, text)[0])
    bad = sorted({c for c in text if c in FALLBACK_FORBIDDEN - allowed_chars(True) and c not in en})
    if bad:
        errors.append("not in the shipped character set: " + " ".join(repr(c) for c in bad))
    return errors


def _stem(term: str) -> str:
    t = term.lower()
    return t if len(t) <= 4 else t[: max(4, len(t) - 2)]


def glossary_conflicts(glossary: list[dict], en: str, old: str, new: str) -> list[str]:
    """Glossary decisions the edit old -> new goes against: a rejected spelling it brings in, or the approved term of
    an English term in the line that it drops (compared on a short stem, so inflected forms count)."""
    out = []
    en_l, old_l, new_l = en.lower(), old.lower(), new.lower()
    for d in glossary:
        for rej in d.get("rejected") or []:
            r = rej.lower()
            if r and r != d["et"].lower() and r in new_l and r not in old_l:
                out.append(f"{d['en']}: brings in rejected {rej!r}")
        if re.search(r"\b" + re.escape(d["en"].lower()) + r"\b", en_l):
            stem = _stem(d["et"])
            if stem in old_l and stem not in new_l:
                out.append(f"{d['en']}: drops approved {d['et']!r}")
    return out


def auto_apply(store: Store, records: list[dict], auto: dict[int, list[tuple[str, str]]], protected=None,
               dry: bool = False, guard: corrections.PersonGuard | None = None, glossary: list[dict] | None = None,
               checker: Review | None = None, skipped: dict[str, list] | None = None) -> list[tuple]:
    """Apply the ``auto`` edits of rows whose suggestion was stored with a clean check. Returns (id, old, new).
    Skipped rows are added to ``skipped`` by reason (``SKIP_REASONS``) as (id, detail); rows with a person's review
    are recorded in ``guard`` (``corrections.PersonGuard``) as well."""
    protected = PROTECTED if protected is None else protected
    guard = corrections.PersonGuard(store) if guard is None else guard
    checker = Review(store) if checker is None else checker
    glossary = [] if glossary is None else glossary
    skipped = {} if skipped is None else skipped
    log = []
    for rec in records:
        rid = rec["id"]
        if rid not in auto or rec["status"] != "stored":
            continue
        if (store.decision(rid) or {}).get("reviewer") == REVIEWER:
            continue  # applied by an earlier run
        if rid in protected:
            skipped.setdefault("protected", []).append((rid, ""))
            continue
        if guard.skip(rid, rec["file"]):
            skipped.setdefault("person", []).append((rid, guard.skipped[-1][2]))
            continue
        current, _ = choose(store, rid)
        if current is None:
            continue
        if changed_since_review(current, rec.get("seen")):
            skipped.setdefault("changed", []).append((rid, ""))
            continue
        try:
            new = target_text(current, auto[rid])
        except ValueError as e:
            skipped.setdefault("checks", []).append((rid, str(e)))
            continue
        if new == current:
            continue
        errors = list(rec["check"]) + hard_errors(checker, rec.get("en") or store.row(rid)["en"], new)
        if errors:
            skipped.setdefault("checks", []).append((rid, "; ".join(errors)))
            continue
        clash = glossary_conflicts(glossary, rec.get("en") or "", current, new)
        if clash:
            skipped.setdefault("glossary", []).append((rid, "; ".join(clash)))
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
    ap.add_argument("--glossary", type=Path, default=DEFAULT_GLOSSARY)
    ap.add_argument("--content", type=Path, default=None, help="unpacked game content: check against the real fonts")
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
    skipped: dict[str, list] = {}
    applied = auto_apply(store, records, auto, dry=a.dry, guard=guard, glossary=load_glossary(a.glossary),
                         checker=Review(store, a.content), skipped=skipped)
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
    for reason in SKIP_REASONS:
        items = skipped.get(reason, [])
        print(f"skipped auto-apply ({reason}): {len(items)}")
        for rid, detail in items:
            print(f"  {rid} {detail}".rstrip())
    guard.report()
    reason_of = {rid: reason for reason, items in skipped.items() for rid, _ in items}
    if not a.dry:
        with open(os.path.expanduser(a.log), "w", encoding="utf-8") as f:
            f.write("file\tid\tseverity\tcheck\tauto\tissue\tsuggestion\n")
            for r in records:
                state = "auto" if r["id"] in done else (f"skip-{reason_of[r['id']]}" if r["id"] in reason_of
                                                        else "queue")
                f.write("\t".join(str(x).replace("\t", " ").replace("\n", "\\n") for x in (
                    r["file"], r["id"], r["severity"], ",".join(r.get("check") or []), state, r["issue"],
                    r.get("text", ""))) + "\n")


if __name__ == "__main__":
    main()
