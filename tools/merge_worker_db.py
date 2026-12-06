"""Merge a GPU worker's machine drafts into the master strings database (logic: ``sdvet.merge``).

    uv run python tools/merge_worker_db.py --from WORKER.db[.gz] --into ~/sdvet/work/strings.db \\
        --engines tartunlp,translategemma [--replace] [--dry-run]

Copies the worker's drafts of the given engines that the master lacks, matched by (string_id, engine, source) and
checked to be the same string (asset, key and English); reviews and row-level scores are never copied. Then the
agreement score of every row that gained a draft is recomputed over all its drafts. A second run adds nothing.
--replace lets a worker draft replace a master draft of the same key with different text (default: keep the
master's). Run ~/sdvet/snapshot.sh before a real merge; try --dry-run first.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from sdvet.agreement import ENGINE_WEIGHTS
from sdvet.merge import merge


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="tools/merge_worker_db.py")
    ap.add_argument("--from", dest="src", type=Path, required=True, help="worker DB (.db or .db.gz)")
    ap.add_argument("--into", type=Path, required=True, help="master DB")
    ap.add_argument("--engines", required=True, help=f"comma-separated of {','.join(ENGINE_WEIGHTS)}")
    ap.add_argument("--replace", action="store_true", help="worker drafts replace master drafts with other text")
    ap.add_argument("--dry-run", action="store_true", help="count only, write nothing")
    a = ap.parse_args(argv)
    engines = [e.strip() for e in a.engines.split(",") if e.strip()]
    bad = [e for e in engines if e not in ENGINE_WEIGHTS]
    if bad or not engines:
        ap.error(f"unknown engine(s) {bad}; choose from {','.join(ENGINE_WEIGHTS)}")
    src, dest = a.src.expanduser(), a.into.expanduser()
    if not dest.is_file():
        ap.error(f"no master DB at {dest}")
    if src.resolve() == dest.resolve():
        ap.error("--from and --into are the same file")
    r = merge(src, dest, engines, replace=a.replace, dry_run=a.dry_run)
    print(("dry run, nothing written: " if a.dry_run else "") + f"{src} -> {dest}")
    print("\n".join(r.lines()))
    if r.mismatched_rows:
        sample = ", ".join(str(i) for i in sorted(r.mismatched_rows)[:20])
        print(f"skipped {len(r.mismatched_rows)} rows that are not the same string on the master (ids {sample}"
              f"{', ...' if len(r.mismatched_rows) > 20 else ''})")
    if a.dry_run:
        print(f"would rescore agreement on {len(r.affected)} rows")
    else:
        print(f"agreement rescored on {len(r.affected)} rows ({r.rescored} with two or more counted drafts)")


if __name__ == "__main__":
    main()
