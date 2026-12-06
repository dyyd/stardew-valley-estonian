"""Back-translation signal ``backtrans_chrf``: TartuNLP et->en on the shipped Estonian, chrF against the English.

Usage (from the repo root):  uv run python tools/quality_backtrans.py [--db ~/sdvet/work/strings.db]
                                                                     [--set shipped|owner-before] [--out FILE]
                                                                     [--url http://localhost:8000/v2] [--batch 16]
                                                                     [--limit N] [--no-backup]

The Estonian goes to TartuNLP masked (``<x id="N"/>`` tags survive it); the tags in the result and the codes in the
English are then neutralised the same way (``sdvet.quality.neutralise``) before chrF, so codes neither help nor hurt.
The back-translations are kept in the signal file (``~/sdvet/work/quality/backtrans_chrf.jsonl``, field ``back``),
not in the database: the schema has no place for English text. A rerun only translates rows whose text changed.
``--set shipped`` also writes the scores to the database (backed up first, once per day); ``owner-before`` (the
machine text of the owner's proofread rows, see ``sdvet.quality.scored_rows``) only writes its own file.
"""

from __future__ import annotations

import argparse
import datetime
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sdvet import quality
from sdvet.chrf import chrf
from sdvet.db import Store
from sdvet.engines.tartunlp import TartuNLP
from sdvet.mask import mask

SIGNAL = "backtrans_chrf"


def robust(translate, retries: int = 3, wait: float = 5.0):
    """Wrap ``translate`` so a failed batch (e.g. the API's 408 on a batch of long mail) is split in halves and
    retried; a single line is retried ``retries`` times before the error is raised."""

    def go(texts: list[str]) -> list[str]:
        try:
            return translate(texts)
        except Exception:
            if len(texts) > 1:
                mid = len(texts) // 2
                return go(texts[:mid]) + go(texts[mid:])
            for attempt in range(retries):
                time.sleep(wait * (attempt + 1))
                try:
                    return translate(texts)
                except Exception:
                    if attempt == retries - 1:
                        raise
            raise AssertionError("unreachable")

    return go


def make_translator(url: str):
    client = TartuNLP(base_url=url, timeout=300.0)
    return robust(lambda texts: client.translate(list(texts), "est", "eng"))


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-quality-signals")
    if dest.exists():
        return None
    shutil.copy2(path, dest)
    return dest


def run(store: Store, translate, out: quality.SignalFile, which: str = "shipped", batch: int = 16,
        limit: int | None = None, workers: int = 1, log=lambda *a: None) -> dict[int, float]:
    """``workers`` batches are in flight at once (useful with several TartuNLP workers behind the API)."""
    rows = list(quality.scored_rows(store, which))
    todo = [r for r in rows if out.value(r[0], r[3]) is None][:limit]
    log(f"{len(rows)} rows, {len(todo)} to translate")
    t0 = time.time()

    def one(chunk):
        masked = [mask(et) for _, _, _, et in chunk]
        return chunk, masked, translate([m for m, _ in masked])

    chunks = [todo[i:i + batch] for i in range(0, len(todo), batch)]
    done = 0
    with ThreadPoolExecutor(workers) as pool:
        for n, (chunk, masked, backs) in enumerate(pool.map(one, chunks)):
            for (rid, _, en, et), (_, tokens), back in zip(chunk, masked, backs):
                neutral = quality.neutralise_masked(back, tokens)
                out.add(rid, et, chrf(neutral, quality.neutralise(en)), back=neutral)
            done += len(chunk)
            if n % 5 == 4 or n == len(chunks) - 1:
                out.save()
                log(f"  {done}/{len(todo)} ({quality.rate(done, time.time() - t0):.1f} rows/s)")
    return {rid: out.value(rid, et) for rid, _, _, et in rows if out.value(rid, et) is not None}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--set", dest="which", default="shipped", choices=("shipped", "owner-before"))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--url", default="http://localhost:8000/v2")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=1, help="batches in flight at once")
    ap.add_argument("--no-backup", action="store_true")
    a = ap.parse_args(argv)
    suffix = "" if a.which == "shipped" else "." + a.which.replace("-", "_")
    out = quality.SignalFile(a.out or quality.WORK / f"{SIGNAL}{suffix}.jsonl")
    store = Store(a.db.expanduser())
    t0 = time.time()
    values = run(store, make_translator(a.url), out, a.which, a.batch, a.limit, a.workers, log=print)
    print(f"{len(values)} rows scored in {time.time() - t0:.0f} s -> {out.path}")
    if a.which == "shipped":
        if not a.no_backup:
            b = backup(a.db.expanduser())
            print(f"backup: {b}" if b else "backup: already exists for today")
        quality.store_scores(store, SIGNAL, values)
        print(f"stored {len(values)} '{SIGNAL}' scores")


if __name__ == "__main__":
    main()
