"""Batch files for the Claude engine (engine 2): export rows, import the translated files.

Usage:
  python -m sdvet.passes.claude_batches make   --groups ui,items --size 40 --out DIR [--sample N --seed S]
  python -m sdvet.passes.claude_batches import --dir DIR --engine claude-sonnet-5-5 [--show-notes]
  python -m sdvet.passes.claude_batches status --dir DIR

``make`` writes ``NNNN.json`` batches (masked English/German/Russian/French lines, the clean machine
drafts re-masked onto the English placeholder ids, glossary hits, the previous row's key), plus
``style.md`` and a ``README.md`` that tells a translator what to produce. A Claude child task writes
``NNNN.out.json`` = ``{"batch", "rows": [{"id", "et", "note"}]}`` next to each batch; ``import``
validates it, unmasks it and stores one candidate per row (engine name as given, source "multi").
Re-importing replaces that engine's earlier candidate, so it is safe to run repeatedly.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path

from sdvet.batches import codes_of, validate
from sdvet.db import Store
from sdvet.mask import Token, check, mask, unmask

DEFAULT_ENGINE = "claude-sonnet-5-5"
DEFAULT_DB = "~/sdvet/work/strings.db"
STYLE_GUIDE = Path(__file__).resolve().parents[3] / "prompts" / "style-et.md"

# (engine, source label stored by the passes) -> key under "drafts"
DRAFT_KEYS = {
    ("tartunlp", "eng"): "tartunlp-eng", ("tartunlp", "ger"): "tartunlp-ger", ("tartunlp", "rus"): "tartunlp-rus",
    ("translategemma", "eng"): "translategemma-en", ("translategemma", "ger"): "translategemma-de",
    ("translategemma", "rus"): "translategemma-ru",
}
OFFICIAL_LANGS = ("de", "ru", "fr")  # strings.sources keys sent along as meaning aids
MAX_GLOSSARY_PER_ROW = 10
MAX_CANDIDATES_PER_TERM = 4
SCRIPT_SLASHES = 6  # an English line with this many '/' is an event script, not text

_PH = re.compile(r'<x id="(\d+)"/>')
_WORD = re.compile(r"[a-z0-9]+(?:['’][a-z]+)?")


# --- masking helpers ---------------------------------------------------------------------------------------
def align(text: str, en_tokens: list[Token]) -> str:
    """Mask `text` (a line in another language, or an unmasked draft) so that its codes carry the English
    line's placeholder ids: the n-th occurrence of a code gets the id of the n-th identical English code.
    Codes the English line lacks get fresh ids above the English ones."""
    masked, toks = mask(text)
    pool: dict[str, deque[int]] = defaultdict(deque)
    for t in en_tokens:
        pool[t.text].append(t.id)
    spare = max((t.id for t in en_tokens), default=0)
    ids: dict[int, int] = {}
    for t in toks:
        if pool[t.text]:
            ids[t.id] = pool[t.text].popleft()
        else:
            spare += 1
            ids[t.id] = spare
    return _PH.sub(lambda m: f'<x id="{ids[int(m.group(1))]}"/>', masked)


# --- glossary ----------------------------------------------------------------------------------------------
def _words(text: str) -> list[str]:
    return _WORD.findall(_PH.sub(" ", text).lower())


class GlossaryIndex:
    """Greedy longest-match lookup of glossary terms in an English line."""

    def __init__(self, store: Store):
        self.terms: dict[tuple[str, ...], dict] = {}
        self.max_words = 1
        has = store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='glossary'").fetchone()
        if not has:
            return
        for r in store.db.execute("SELECT term_en, asset, key, et_candidates, et_final FROM glossary ORDER BY id"):
            words = tuple(_words(r["term_en"]))
            if not words:
                continue
            term = self.terms.setdefault(words, {"en": r["term_en"], "et_candidates": [], "et_final": None, "origin": set()})
            term["origin"].add((r["asset"], r["key"]))
            for c in json.loads(r["et_candidates"]):
                if c["text"] not in term["et_candidates"]:
                    term["et_candidates"].append(c["text"])
            term["et_final"] = term["et_final"] or r["et_final"]
            self.max_words = max(self.max_words, len(words))

    def hits(self, en_masked: str, asset: str, key: str) -> list[dict]:
        words, i, out = _words(en_masked), 0, []
        while i < len(words):
            for n in range(min(self.max_words, len(words) - i), 0, -1):
                term = self.terms.get(tuple(words[i:i + n]))
                if term:
                    if (asset, key) not in term["origin"] and term["en"] not in {h["en"] for h in out}:
                        hit = {"en": term["en"], "et_candidates": term["et_candidates"][:MAX_CANDIDATES_PER_TERM]}
                        if term["et_final"]:
                            hit["et_final"] = term["et_final"]
                        out.append(hit)
                    i += n - 1
                    break
            i += 1
        return out[:MAX_GLOSSARY_PER_ROW]


# --- make --------------------------------------------------------------------------------------------------
def collect_rows(store: Store, groups, skip_engine: str | None = None) -> tuple[list[dict], Counter]:
    """Every row of `groups` as a batch row, one asset after another, each in file (id) order. A row that
    already has a candidate of `skip_engine`, or is an event script, is left out (counted in the stats)."""
    marks = ",".join("?" * len(groups))
    strings = store.db.execute(
        f"SELECT id, asset, key, en, sources, speaker, grp, max_len FROM strings WHERE grp IN ({marks})"
        " ORDER BY id", list(groups)).fetchall()
    first = {}
    for r in strings:
        first.setdefault(r["asset"], r["id"])
    strings.sort(key=lambda r: (first[r["asset"]], r["id"]))

    drafts: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for c in store.db.execute(
            f"SELECT c.string_id, c.engine, c.source, c.text FROM candidates c JOIN strings s ON s.id=c.string_id"
            f" WHERE s.grp IN ({marks}) AND c.problems='[]' ORDER BY c.id", list(groups)):
        if (c["engine"], c["source"]) in DRAFT_KEYS:
            drafts[c["string_id"]].append((DRAFT_KEYS[c["engine"], c["source"]], c["text"]))
    done = set()
    if skip_engine:
        done = {r[0] for r in store.db.execute("SELECT DISTINCT string_id FROM candidates WHERE engine=?", (skip_engine,))}
    glossary = GlossaryIndex(store)

    stats = Counter()
    rows, prev_key, prev_asset = [], None, None
    for s in strings:
        key_prev = prev_key if prev_asset == s["asset"] else None
        prev_key, prev_asset = s["key"], s["asset"]
        if s["en"].count("/") >= SCRIPT_SLASHES:
            stats["skipped_script"] += 1
            continue
        if s["id"] in done:
            stats["skipped_done"] += 1
            continue
        en, tokens = mask(s["en"])
        row = {"id": s["id"], "group": s["grp"], "asset": s["asset"], "key": s["key"], "en": en}
        if tokens:
            row["codes"] = codes_of(en, tokens)
        sources = json.loads(s["sources"])
        for lang in OFFICIAL_LANGS:
            line = sources.get(lang)
            if isinstance(line, str) and line.strip():
                row[lang] = align(line, tokens)
        row_drafts = {}
        for name, text in drafts.get(s["id"], []):
            masked = align(text, tokens)
            if not check(masked, tokens):  # same codes exactly once each, nothing glued on an insert
                row_drafts[name] = masked
        row["drafts"] = row_drafts
        row["glossary"] = glossary.hits(en, s["asset"], s["key"])
        row["prev"] = key_prev
        for field in ("speaker", "max_len"):
            if s[field] is not None:
                row[field] = s[field]
        rows.append(row)
    return rows, stats


def sample_rows(rows: list[dict], n: int, seed: int) -> list[dict]:
    """A fixed random sample of n rows, kept in their original (asset, file) order."""
    picked = set(random.Random(seed).sample(range(len(rows)), min(n, len(rows))))
    return [r for i, r in enumerate(rows) if i in picked]


def write_batch(path: Path, name: str, rows: list[dict]) -> None:
    lines = ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
    path.write_text(f'{{"batch": {json.dumps(name)}, "rows": [\n{lines}\n]}}\n', encoding="utf-8")


def batch_files(directory: Path) -> list[Path]:
    return sorted(p for p in directory.glob("*.json") if re.fullmatch(r"\d+\.json", p.name))


def make(store: Store, groups, size: int, out_dir: Path, sample: int | None = None, seed: int = 0,
         skip_engine: str | None = None, style: Path = STYLE_GUIDE, force: bool = False) -> dict:
    if size < 1:
        raise ValueError("--size must be at least 1")
    out_dir = Path(out_dir)
    if batch_files(out_dir) and not force:
        raise FileExistsError(f"{out_dir} already holds batch files; choose another --out or pass --force")
    rows, stats = collect_rows(store, groups, skip_engine)
    if sample is not None:
        rows = sample_rows(rows, sample, seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in batch_files(out_dir):
        old.unlink()
    chunks = [rows[i:i + size] for i in range(0, len(rows), size)]
    for n, chunk in enumerate(chunks, 1):
        write_batch(out_dir / f"{n:04d}.json", f"{out_dir.name}/{n:04d}", chunk)
    shutil.copyfile(style, out_dir / "style.md")
    (out_dir / "README.md").write_text(README, encoding="utf-8")
    return {"rows": len(rows), "batches": len(chunks), **stats,
            "kb": sum(p.stat().st_size for p in batch_files(out_dir)) / 1024}


README = """\
# Translation batch: English -> Estonian (Stardew Valley)

You translate the game's text into Estonian. Read `style.md` in this directory first; it is binding.
Do not edit the batch files; write only the `.out.json` files described below.

## Input: `NNNN.json`

```json
{"batch": "<name>/NNNN", "rows": [ {row}, {row}, ... ]}
```

Each row is one game string. Rows of one asset are consecutive and in file order, so the neighbouring
rows (and `prev`) show what the line belongs to (a menu, an item list, a dialogue).

| field | meaning |
|---|---|
| `id` | row id; copy it unchanged into the output |
| `group`, `asset`, `key` | where the string lives; the key often says what it is (`..._Name`, `..._Description`, a menu label) |
| `en` | the English line, the source of truth. Game codes are replaced by placeholders `<x id="N"/>` |
| `codes` | what each placeholder stands for, e.g. `{"1": "@", "2": "#"}` |
| `de`, `ru`, `fr` | the official German / Russian / French lines (when present), with the same placeholder ids: use them to settle meaning and wording, never copy their word order blindly |
| `drafts` | machine drafts (TartuNLP, TranslateGemma, from en/de/ru), placeholders aligned to `en`. They are rough hints, often wrong or stiff; fix, merge or ignore them |
| `glossary` | game terms that occur in the line, with Estonian candidates (`et_final` = approved, use it as is). Pick one candidate and use it consistently |
| `prev` | key of the preceding row of the same asset (`null` for the first) |
| `speaker`, `max_len` | only when known; keep the text within `max_len` characters, counted on the sh/zh fallback spelling (see below) |

### Placeholders

* Runtime inserts (`@` = player name, `%noun`, `%place`, `{0}`, `[...]`): the game pastes a word there,
  so never glue a case ending, hyphen-suffix or any letter to the placeholder. Rephrase so the slot
  stays in the nominative, or put a noun beside it ("sõber <x id="1"/>").
* Structural codes (`#` segment break, `$h` portrait, `^` gender split, `|` variants, `${`...`}$` inline gender
  switch): keep each where it belongs in the sentence flow. Words inside `${a^b}$` or on either side of `^`
  are separate variants and both are translated.
* Every placeholder of `en` appears exactly once in `et`: not missing, not twice, no new ids.
* Keep the spacing around placeholders and leading/trailing whitespace as in `en`.

## Output: `NNNN.out.json` (next to `NNNN.json`)

```json
{"batch": "<name>/NNNN", "rows": [{"id": 123, "et": "Eesti tekst", "note": "optional"}, ...]}
```

* `batch`: copy it from the input file exactly.
* One entry per input row, same `id`s (any order is fine). Never skip a row; if a line should stay
  identical (a name, "OK"), still output it.
* `et`: the Estonian line with the `<x id="N"/>` placeholders, informal **sina** register (sa, sul, sind),
  never formal teie/te. Character, place and festival names stay English. Natural, short, spoken
  Estonian in the tone of the original, not word-for-word.
* Real Estonian spelling and punctuation: š ž Š Ž are allowed and preferred (artišokk, šokolaad), never the
  sh/zh workaround and never a rephrasing to avoid them; quotes „nii“, the dash – with spaces, the ellipsis … .
  The pack builds a fallback for players without Font Smasher (š→sh, ž→zh, „“→", …→..., –→-), and `max_len`
  is counted on that longer fallback spelling.
* `note`: optional, one short sentence, only when you are unsure (ambiguous source, a pun, a term that
  needs a decision). Leave it out otherwise.
* Output valid JSON only, no commentary. Write the file, then reply with one line: the file path and the row count.
"""


# --- import / status ---------------------------------------------------------------------------------------
def _load(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
            return None
        return data
    except (OSError, ValueError):
        return None


IMPORT_KEYS = ("batches", "imported_files", "without_out", "bad_batch_files", "bad_out_files", "wrong_batch_files",
               "unknown_rows", "stale_rows", "no_output_rows", "rows_stored", "clean_rows", "rows_with_problems")
STATUS_KEYS = ("batches", "rows", "with_out", "without_out", "bad_batch_files", "bad_out_files", "rows_clean",
               "rows_with_problems")


def out_path(batch: Path) -> Path:
    return batch.with_name(batch.stem + ".out.json")


def import_dir(store: Store, directory: Path, engine: str = DEFAULT_ENGINE) -> dict:
    """Validate and store every NNNN.out.json under `directory`. Rows whose English changed since the
    batch was made (stale), rows without output and wrong-batch files are skipped and reported."""
    stats = Counter()
    problems: Counter = Counter()
    notes: list[tuple[str, str, str]] = []
    for bf in batch_files(Path(directory)):
        stats["batches"] += 1
        of = out_path(bf)
        batch = _load(bf)
        if batch is None:
            stats["bad_batch_files"] += 1
            continue
        if not of.exists():
            stats["without_out"] += 1
            continue
        out = _load(of)
        if out is None:
            stats["bad_out_files"] += 1
            continue
        if out.get("batch") != batch["batch"]:
            stats["wrong_batch_files"] += 1
            continue
        stats["imported_files"] += 1
        known = {int(r["id"]) for r in batch["rows"]}
        stats["unknown_rows"] += sum(1 for r in out["rows"] if not isinstance(r, dict) or int(r.get("id", -1)) not in known)
        db_rows = {}
        for r in batch["rows"]:
            s = store.db.execute("SELECT id, en FROM strings WHERE id=?", (int(r["id"]),)).fetchone()
            if s is not None and mask(s["en"])[0] == r["en"]:
                db_rows[int(r["id"])] = mask(s["en"])[1]
        report = validate(batch, out, db_rows)
        texts = {int(r["id"]): r for r in out["rows"] if isinstance(r, dict) and "id" in r}
        for rid, probs in report.items():
            if rid not in db_rows:
                stats["stale_rows"] += 1
            elif probs in (["no_output"], ["bad_output"]):
                stats["no_output_rows"] += 1
            else:
                tokens = db_rows[rid]
                store.replace_candidate(rid, engine, "multi", unmask(texts[rid]["et"], tokens), probs)
                stats["rows_stored"] += 1
                stats["clean_rows" if not probs else "rows_with_problems"] += 1
                problems.update(p.split(":")[0] for p in probs)
                if texts[rid].get("note"):
                    row = next(r for r in batch["rows"] if int(r["id"]) == rid)
                    notes.append((f"{row['asset']}|{row['key']}", unmask(texts[rid]["et"], tokens), str(texts[rid]["note"])))
    return {**dict.fromkeys(IMPORT_KEYS, 0), **stats, "problems": dict(problems), "notes": notes}


def status_dir(directory: Path) -> dict:
    stats = Counter()
    problems: Counter = Counter()
    per_batch = []
    for bf in batch_files(Path(directory)):
        batch = _load(bf)
        if batch is None:
            stats["bad_batch_files"] += 1
            continue
        of = out_path(bf)
        info = {"name": bf.stem, "rows": len(batch["rows"]), "out": of.exists()}
        stats["batches"] += 1
        stats["rows"] += info["rows"]
        if not of.exists():
            stats["without_out"] += 1
        else:
            out = _load(of)
            if out is None:
                stats["bad_out_files"] += 1
                info["out"] = "unreadable"
            else:
                stats["with_out"] += 1
                report = validate(batch, out)
                info["problems"] = Counter(p.split(":")[0] for ps in report.values() for p in ps)
                stats["rows_clean"] += sum(1 for ps in report.values() if not ps)
                stats["rows_with_problems"] += sum(1 for ps in report.values() if ps)
                problems.update(info["problems"])
        per_batch.append(info)
    return {**dict.fromkeys(STATUS_KEYS, 0), **stats, "problems": dict(problems), "per_batch": per_batch}


# --- CLI ---------------------------------------------------------------------------------------------------
def _store(args) -> Store:
    path = Path(os.path.expanduser(args.db or os.environ.get("SDVET_DB") or DEFAULT_DB))
    if not path.exists():
        sys.exit(f"no database at {path}")
    return Store(path)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.passes.claude_batches")
    sub = ap.add_subparsers(dest="cmd", required=True)
    mk = sub.add_parser("make", help="write batch files for a translator")
    mk.add_argument("--groups", required=True, help="comma-separated, e.g. ui,items")
    mk.add_argument("--size", type=int, default=40, help="rows per batch file")
    mk.add_argument("--out", required=True, help="batch directory; its name is the batch name")
    mk.add_argument("--sample", type=int, help="take a fixed random sample of N rows instead of all")
    mk.add_argument("--seed", type=int, default=0)
    mk.add_argument("--skip-engine", help="leave out rows that already have a candidate from this engine")
    mk.add_argument("--force", action="store_true", help="overwrite batch files already in --out")
    imp = sub.add_parser("import", help="validate and store the .out.json files")
    imp.add_argument("--dir", required=True)
    imp.add_argument("--engine", default=DEFAULT_ENGINE)
    imp.add_argument("--show-notes", action="store_true", help="print the translator's notes")
    st = sub.add_parser("status", help="batches with/without output, problem counts")
    st.add_argument("--dir", required=True)
    for p in (mk, imp):
        p.add_argument("--db", help=f"strings database (default: $SDVET_DB or {DEFAULT_DB})")
    args = ap.parse_args(argv)

    if args.cmd == "make":
        groups = [g.strip() for g in args.groups.split(",") if g.strip()]
        out = Path(os.path.expanduser(args.out)).resolve()
        try:
            res = make(_store(args), groups, args.size, out, args.sample, args.seed, args.skip_engine, force=args.force)
        except FileExistsError as e:
            sys.exit(str(e))
        extra = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in res.items() if k.startswith("skipped"))
        print(f"{res['rows']} rows -> {res['batches']} batches in {out} ({res['kb']:.0f} KB)" + (f"; {extra}" if extra else ""))
    elif args.cmd == "import":
        res = import_dir(_store(args), Path(os.path.expanduser(args.dir)), args.engine)
        if not res["batches"]:
            sys.exit(f"no batch files in {args.dir}")
        print(f"{res['imported_files']}/{res['batches']} batches imported as {args.engine}: "
              f"{res['rows_stored']} rows stored ({res['clean_rows']} clean, {res['rows_with_problems']} with problems)")
        for key, label in (("without_out", "batches without out file"), ("bad_out_files", "unreadable out files"),
                           ("wrong_batch_files", "out files for another batch"), ("bad_batch_files", "unreadable batch files"),
                           ("no_output_rows", "rows without output"), ("stale_rows", "stale rows (English changed)"),
                           ("unknown_rows", "output rows not in the batch")):
            if res[key]:
                print(f"  {label}: {res[key]}")
        if res["problems"]:
            print("  problems: " + ", ".join(f"{k} {v}" for k, v in sorted(res["problems"].items(), key=lambda x: -x[1])))
        if res["notes"]:
            print(f"  {len(res['notes'])} rows carry a translator note" + ("" if args.show_notes else " (--show-notes to list)"))
            if args.show_notes:
                for where, et, note in res["notes"]:
                    print(f"    {where}: {et!r} -- {note}")
    else:
        res = status_dir(Path(os.path.expanduser(args.dir)))
        for b in res["per_batch"]:
            probs = ", ".join(f"{k} {v}" for k, v in sorted(b.get("problems", {}).items()))
            print(f"  {b['name']}  {b['rows']} rows  out: {'yes' if b['out'] is True else b['out'] or 'no'}"
                  + (f"  problems: {probs}" if probs else ""))
        print(f"{res['batches']} batches, {res['rows']} rows: {res['with_out']} with out file, {res['without_out']} without"
              + (f", {res['bad_out_files']} unreadable" if res["bad_out_files"] else ""))
        print(f"rows clean {res['rows_clean']}, with problems {res['rows_with_problems']}"
              + (": " + ", ".join(f"{k} {v}" for k, v in sorted(res["problems"].items(), key=lambda x: -x[1])) if res["problems"] else ""))


if __name__ == "__main__":
    main()
