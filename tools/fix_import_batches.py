"""Pre-import fixes in the translators' NNNN.out.json files (maps, mail, dialogue, events, other).

Usage (repo root):  uv run python tools/fix_import_batches.py [--root ~/sdvet/work/batches] [--dry]
                                                             [--log ~/sdvet/work/import_fixes.tsv]
                                                             [--data ~/sdvet/work/corrections/fix_import_batches.json]

Edits the masked ``et`` text in place (the batch files are never touched), so a later
``claude_batches import`` stores the fixed text as the claude-opus-5-5 candidate. Idempotent: a second run
changes nothing. Every change is logged (file, id, rule, old, new).

* ``[#]`` mail-title separator: translators put a space right after it (the old checker wanted one). The
  space is removed unless the English has one there too.
* ``rules`` in ``--data`` (``[{"name", "pattern", "repl"}]``): regex replacements for variants of settled glossary
  terms (festival names, Pierre'i pood, ruudupall, kuuvalguse meduusid ...), applied in order to every row.
* ``edits`` in ``--data`` (``[{"id", "replace": [[old, new], ...]}]``): per-row substring edits (old must occur
  exactly once in the row's masked ``et``) for item, fish and monster names that must match the item-name rows,
  the Hat Mouse voice, and other to-do items (see ~/sdvet/work/import-todo.md).
* Article slots of the PurchasedItem lines (below).

The data is kept outside the repo (see ``sdvet.corrections``).
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from pathlib import Path

from sdvet import corrections

GROUPS = ("maps", "mail", "dialogue", "events", "other")
X = r'<x id="\d+"/>'


# PurchasedItem_*: {1} is the English article ("a"/"an", or StringsFromCSFiles:SeedShop.cs.9701, empty for et),
# in _5_Cooking also {3} (article of the adjective {4}). Glue the slot to the next placeholder so an empty
# article leaves no double space.
ARTICLE_KEYS = re.compile(r"^PurchasedItem_")


def article_ids(row: dict) -> set[str]:
    codes = row.get("codes") or {}
    want = {"{1}"} | ({"{3}"} if row["key"] == "PurchasedItem_5_Cooking" else set())
    return {i for i, c in codes.items() if c in want}


def load_rules(items: list[dict]) -> list[tuple[str, str, str]]:
    """``[{"name", "pattern", "repl"}]`` -> [(name, pattern, repl)], each pattern compiled once to fail early."""
    out = []
    for r in items:
        try:
            re.compile(r["pattern"])
        except re.error as e:
            raise corrections.DataError(f"rule {r['name']}: bad pattern {r['pattern']!r}: {e}")
        out.append((r["name"], r["pattern"], r["repl"]))
    return out


def fix_row(row: dict, et: str, rules: list[tuple[str, str, str]],
            edits: dict[int, list[tuple[str, str]]]) -> list[tuple[str, str]]:
    """Return [(rule, new_et), ...] steps applied to `et` (empty if nothing changed)."""
    steps = []
    codes = row.get("codes") or {}
    # [#] separator: no space after it unless English has one
    for i, c in codes.items():
        if c == "[#]":
            tag = f'<x id="{i}"/>'
            if not re.search(re.escape(tag) + " ", row["en"]):
                new = re.sub(re.escape(tag) + " +", tag, et)
                if new != et:
                    steps.append(("[#] space", new))
                    et = new
    for old, new_s in edits.get(int(row["id"]), []):  # before the rules: the edits quote the translator's text
        if new_s in et and old not in et:
            continue  # already applied
        n = et.count(old)
        if n != 1:
            raise SystemExit(f"row {row['id']}: {old!r} occurs {n} times in {et!r}")
        et = et.replace(old, new_s)
        steps.append(("edit", et))
    for name, pat, repl in rules:
        new = re.sub(pat, repl, et)
        if new != et:
            steps.append((name, new))
            et = new
    if row["asset"] == "Data/ExtraDialogue" and ARTICLE_KEYS.match(row["key"]):
        for i in article_ids(row):
            new = re.sub(rf'(<x id="{i}"/>) +(?=<x id=)', r"\1", et)
            if new != et:
                steps.append(("article slot", new))
                et = new
    return steps


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="~/sdvet/work/batches")
    ap.add_argument("--groups", default=",".join(GROUPS))
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--log", default="~/sdvet/work/import_fixes.tsv")
    ap.add_argument("--data", type=Path, default=corrections.default_path("fix_import_batches"))
    a = ap.parse_args(argv)
    data = corrections.load(a.data)
    rules, edits = load_rules(data["rules"]), corrections.id_edits(data["edits"])
    root = Path(os.path.expanduser(a.root))
    log, seen_edit_ids = [], set()
    for g in a.groups.split(","):
        for bf in sorted(glob.glob(str(root / g / "[0-9][0-9][0-9][0-9].json"))):
            of = bf[:-5] + ".out.json"
            batch = json.load(open(bf, encoding="utf-8"))
            out = json.load(open(of, encoding="utf-8"))
            rows = {int(r["id"]): r for r in batch["rows"]}
            changed = False
            for o in out["rows"]:
                row = rows.get(int(o["id"]))
                if row is None or not isinstance(o.get("et"), str):
                    continue
                if int(o["id"]) in edits:
                    seen_edit_ids.add(int(o["id"]))
                old = o["et"]
                for rule, new in fix_row(row, old, rules, edits):
                    log.append((f"{g}/{os.path.basename(of)}", str(o["id"]), rule, old, new))
                    old = new
                if old != o["et"]:
                    o["et"] = old
                    changed = True
            if changed and not a.dry:
                Path(of).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    missing = set(edits) - seen_edit_ids
    if missing:
        print(f"warning: edits rows not found in any out file: {sorted(missing)}", file=sys.stderr)
    if not a.dry:
        p = Path(os.path.expanduser(a.log))
        prev = p.read_text(encoding="utf-8") if p.exists() else "file\tid\trule\told\tnew\n"
        with open(p, "w", encoding="utf-8") as f:
            f.write(prev)
            for row in log:
                f.write("\t".join(x.replace("\t", " ").replace("\n", "\\n") for x in row) + "\n")
    by_rule: dict[str, int] = {}
    for r in log:
        by_rule[r[2]] = by_rule.get(r[2], 0) + 1
    print(("would apply" if a.dry else "applied"), len(log), "changes in", len({(r[0], r[1]) for r in log}), "rows:", by_rule)


if __name__ == "__main__":
    main()
