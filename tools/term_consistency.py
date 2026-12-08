"""Term consistency inventory for the ui+items Claude batches.

For every English glossary term: the Estonian chosen in the term's own name row(s), and every other ui/items
row whose English contains the term (word boundary, case-insensitive, longest term first, optional plural
-s/-es), with whether that row's Estonian contains the chosen name's stems.

Usage: uv run python tools/term_consistency.py [--db DB] [--dir BATCHDIR[,BATCHDIR...]] [--decisions JSON]
                                               [--out DIR]

Writes to --out (default ~/sdvet/work; the reports quote game text, so never into the repo):
  term_report.tsv        term, chosen_et, n_rows, n_consistent, variants
  term_rows.tsv          one line per (term, row) occurrence, for review
  term_inconsistent.txt  terms whose name rows disagree, or with >= 1 non-matching row
If a decisions file exists (glossary_decisions.json), its `et` replaces the name-row choice and its
`rejected` forms are reported as variants.

The image rows of the DB (group ``image``, the image areas' texts mirrored by ``sdvet.images_sync``, issue #76) are
checked too: they are "other rows" of every term their English has (never name rows); in term_rows.tsv their key
is the area id (``Asset@x,y,w,h``).
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from sdvet.consistency import PH, WORD, has_form, norm, stems, word_stems  # noqa: F401 (the shared stem logic)

WORK = Path("~/sdvet/work").expanduser()


def same_name(a: str, b: str) -> bool:
    """Two name-row renderings agree when they are the same words up to case, quotes and inflection/number."""
    return a.lower() == b.lower() or (has_form(a, b) and has_form(b, a))


def load_rows(batch_dir: Path) -> dict[int, dict]:
    rows = {}
    for bf in sorted(glob.glob(str(batch_dir / "[0-9][0-9][0-9][0-9].json"))):
        batch = json.load(open(bf, encoding="utf-8"))
        out = json.load(open(bf.replace(".json", ".out.json"), encoding="utf-8"))
        ets = {int(r["id"]): r for r in out["rows"]}
        for r in batch["rows"]:
            o = ets.get(int(r["id"]), {})
            rows[int(r["id"])] = {"id": int(r["id"]), "asset": r["asset"], "key": r["key"], "en": r["en"],
                                  "et": o.get("et", ""), "note": o.get("note"), "file": os.path.basename(bf)}
    return rows


def image_rows(db: sqlite3.Connection) -> list[dict]:
    """The image rows (group image) with their Estonian (newest image-sync review), as batch rows."""
    from sdvet.db import IMAGE_GROUP, IMAGE_REVIEWER

    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='image_texts'").fetchone():
        return []
    out = []
    for r in db.execute("SELECT s.id, s.asset, s.key, s.en, t.status, (SELECT text FROM reviews WHERE string_id = s.id "
                        "AND reviewer = ? AND action != 'flag' ORDER BY id DESC LIMIT 1) AS et FROM strings s "
                        "JOIN image_texts t ON t.string_id = s.id WHERE s.grp = ?", (IMAGE_REVIEWER, IMAGE_GROUP)):
        if r["et"]:
            out.append({"id": r["id"], "asset": r["asset"], "key": r["key"], "en": r["en"], "et": r["et"],
                        "note": None, "file": f"image:{r['status']}"})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="~/sdvet/work/strings.db")
    ap.add_argument("--dir", default="~/sdvet/work/batches/ui-items")
    ap.add_argument("--decisions", default=str(WORK / "glossary_decisions.json"))
    ap.add_argument("--out", default=str(WORK))
    args = ap.parse_args()
    db = sqlite3.connect(os.path.expanduser(args.db))
    db.row_factory = sqlite3.Row
    rows = {}
    for d in args.dir.split(","):  # several batch dirs: ui-items,maps,mail,...
        rows.update(load_rows(Path(os.path.expanduser(d))))
    image_ids = set()
    for r in image_rows(db):  # the image areas' texts (sdvet.images_sync): checked like any other row
        rows[r["id"]] = r
        image_ids.add(r["id"])
    # a reviewed final text (e.g. owner feedback) is what ships: it replaces the batch output
    for r in rows.values():
        f = db.execute("SELECT text FROM reviews WHERE string_id=? AND action != 'flag' ORDER BY id DESC LIMIT 1",
                       (r["id"],)).fetchone()
        if f is not None and f["text"] is not None:
            r["et"] = f["text"]
    by_ak = {(r["asset"], r["key"]): r["id"] for r in rows.values()}
    decisions = {}
    if os.path.exists(args.decisions):
        decisions = {d["en"].lower(): d for d in json.load(open(args.decisions, encoding="utf-8"))}

    # terms: lowercase English -> origins + glossary candidates
    terms: dict[str, dict] = {}
    n_glossary = 0
    for g in db.execute("SELECT term_en, asset, key, et_candidates FROM glossary ORDER BY id"):
        en = norm(g["term_en"])  # 'Mysterium' (a poster) and Mysterium (the movie) are one term
        if len(WORD.findall(en.lower())) == 0 or len(re.sub(r"\W", "", en)) < 2:  # 'J' (a letter) is not a term
            continue
        if en.lower() not in terms:
            n_glossary += 1
        t = terms.setdefault(en.lower(), {"en": en, "own": set(), "cands": []})
        if (g["asset"], g["key"]) in by_ak:
            t["own"].add(by_ak[g["asset"], g["key"]])
        for c in json.loads(g["et_candidates"]):
            if c["text"] not in t["cands"]:
                t["cands"].append(c["text"])
    # decided terms that the glossary lacks (Dwarf, Mermaid, Star Token, protected names such as Stardrop Saloon)
    for key, dec in decisions.items():
        terms.setdefault(key, {"en": dec["en"], "own": set(), "cands": []})
    # rows that are exactly the term are name rows too (display-name fields, *_Name keys, menu labels)
    for r in rows.values():
        en = norm(r["en"]).lower()
        if en in terms and not PH.search(r["en"]) and r["id"] not in image_ids:
            terms[en]["own"].add(r["id"])

    # longest-term-first occurrence scan; plural -s, and -es only after sibilants (so 'Cloth' is not 'clothes')
    ordered = sorted(terms, key=lambda s: (-len(s), s))
    rx = re.compile(r"(?<![\w'’])(" + "|".join(re.escape(t) for t in ordered) + r")(?:(?<=[sxz])es|(?<=ch)es|(?<=sh)es|s)?(?![\w])", re.I)
    occ: dict[str, list[int]] = defaultdict(list)
    for r in rows.values():
        text = PH.sub(" ", r["en"])
        for m in rx.finditer(text):
            occ[m.group(1).lower()].append(r["id"])

    report, detail, inconsistent = [], [], []
    for key in sorted(terms, key=lambda k: terms[k]["en"].lower()):
        t = terms[key]
        own = sorted(t["own"])
        own_et = [norm(rows[i]["et"]) for i in own if rows[i]["et"]]
        dec = decisions.get(key)
        if dec:
            chosen = dec["et"]
        elif own_et:
            chosen = Counter(own_et).most_common(1)[0][0]
        else:
            chosen = ""
        others = sorted(set(occ.get(key, [])) - set(own))
        known_forms = [f for f in dict.fromkeys(own_et + t["cands"] + (dec.get("rejected", []) if dec else []))
                       if f and f.lower() != chosen.lower()]
        n_cons, variants = 0, Counter()
        own_disagree = any(not same_name(o, chosen) for o in own_et)
        for i in own:
            if not same_name(norm(rows[i]["et"]), chosen):
                variants[norm(rows[i]["et"])] += 1
        for i in others:
            r = rows[i]
            ok = bool(chosen) and has_form(r["et"], chosen)
            n_cons += ok
            if not ok:
                hit = next((f for f in known_forms if has_form(r["et"], f)), "?")
                variants[hit] += 1
            detail.append((t["en"], chosen, "ok" if ok else "DIFF", f"{r['asset']}|{r['key']}", str(i),
                           r["en"].replace("\t", " ").replace("\n", " "), r["et"].replace("\t", " ").replace("\n", " ")))
        for i in own:
            detail.append((t["en"], chosen, "own", f"{rows[i]['asset']}|{rows[i]['key']}", str(i), rows[i]["en"], rows[i]["et"]))
        var = "; ".join(f"{v} ({n})" for v, n in variants.most_common())
        report.append((t["en"], chosen, str(len(others)), str(n_cons), var))
        if chosen and (own_disagree or n_cons < len(others)):
            why = (dec or {}).get("residual") or ""
            inconsistent.append((t["en"], chosen, own_et, len(others), n_cons, var, why))

    outd = Path(args.out)
    with open(outd / "term_report.tsv", "w", encoding="utf-8") as f:
        f.write("term\tchosen_et\tn_rows\tn_consistent\tvariants\n")
        f.writelines("\t".join(r) + "\n" for r in report)
    with open(outd / "term_rows.tsv", "w", encoding="utf-8") as f:
        f.write("term\tchosen_et\tstatus\tasset|key\tid\ten\tet\n")
        f.writelines("\t".join(r) + "\n" for r in detail)
    with open(outd / "term_inconsistent.txt", "w", encoding="utf-8") as f:
        for en, chosen, own_et, n, nc, var, why in inconsistent:
            f.write(f"{en} -> {chosen} | own: {sorted(set(own_et))} | {nc}/{n} consistent | variants: {var}"
                    + (f" | residual: {why}" if why else "") + "\n")
    unexplained = [x for x in inconsistent if not x[6]]
    print(f"terms checked: {len(terms)} ({n_glossary} glossary + {len(terms) - n_glossary} decided-only); "
          f"occurring in other rows: {sum(1 for r in report if r[2] != '0')}; inconsistent: {len(inconsistent)} "
          f"(name rows disagree: {sum(1 for x in inconsistent if any(not same_name(o, x[1]) for o in x[2]))}; "
          f"explained residuals: {len(inconsistent) - len(unexplained)}; unexplained: {len(unexplained)})")
    for x in unexplained:
        print(f"  UNEXPLAINED {x[0]} -> {x[1]} ({x[4]}/{x[3]}) {x[5]}")


if __name__ == "__main__":
    main()
