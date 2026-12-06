"""TartuNLP drafts for every row in some groups: one candidate per source language
(English, plus the official German/Russian lines when present), then a chrF agreement score.

Usage: SDVET_TARTUNLP_URL=http://localhost:8000/v2 \\
       python -m sdvet.passes.tartunlp_pass STRINGS_DB --groups ui,items [--limit N] [--workers K]

Resumable: a (row, source) that already has a tartunlp candidate is skipped, and every
candidate is committed as soon as it arrives, so the pass can be interrupted at any time.
Bulk runs need a self-hosted API; the public one is refused.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass

import httpx

from sdvet.agreement import score_agreement  # re-exported; scores every draft engine (TranslateGemma discounted)
from sdvet.db import Store
from sdvet.engines.tartunlp import PUBLIC_URL, TartuNLP
from sdvet.mask import check, mask, unmask

ENGINE = "tartunlp"
# strings.sources key -> TartuNLP language code ("en" is the row's own English)
SOURCE_LANGS = {"en": "eng", "de": "ger", "ru": "rus"}
MAX_CONSECUTIVE_ERRORS = 20


@dataclass(frozen=True)
class Job:
    string_id: int
    source: str  # eng | ger | rus
    text: str  # line in the source language
    en: str  # the row's English, for the codes_differ check


def codes(text: str) -> Counter:
    return Counter(t.text for t in mask(text)[1])


def pending_jobs(store: Store, groups, limit: int | None = None, engine: str = ENGINE,
                 sources: dict[str, str] = SOURCE_LANGS) -> list[Job]:
    """(row, source) pairs with no `engine` candidate yet; `sources` maps strings.sources keys to labels."""
    done = {(r[0], r[1]) for r in store.db.execute(
        "SELECT string_id, source FROM candidates WHERE engine=?", (engine,))}
    marks = ",".join("?" * len(groups))
    jobs, rows = [], 0
    for r in store.db.execute(f"SELECT id, en, sources FROM strings WHERE grp IN ({marks}) ORDER BY id", list(groups)):
        lines = {"en": r["en"], **{k: v for k, v in json.loads(r["sources"]).items() if k != "en"}}
        row_jobs = [Job(r["id"], lang, lines[key], r["en"]) for key, lang in sources.items()
                    if isinstance(lines.get(key), str) and lines[key].strip() and (r["id"], lang) not in done]
        if row_jobs:
            if limit is not None and rows >= limit:
                break
            rows += 1
            jobs += row_jobs
    return jobs


def draft(raw: str, job: Job) -> tuple[str, list[str]]:
    """Unmask the engine output for one job and list its problems."""
    _, tokens = mask(job.text)
    problems = check(raw, tokens)
    text = unmask(raw, tokens)
    if codes(text) != codes(job.en):
        problems.append("codes_differ")
    return text, problems


def run(store: Store, client: TartuNLP, groups, limit: int | None = None, workers: int = 1,
        progress_every: float | None = None) -> Counter:
    """Translate every pending (row, source). Identical source lines are sent once.
    Returns counts: rows, requests, done (candidates stored), errors."""
    jobs = pending_jobs(store, groups, limit)
    by_line: dict[tuple[str, str], list[Job]] = defaultdict(list)
    for j in jobs:
        by_line[j.source, j.text].append(j)
    stats = Counter(rows=len({j.string_id for j in jobs}))
    todo = iter(by_line)
    t0 = last = time.monotonic()
    streak = 0

    def send(key):
        src, text = key
        return client.translate(mask(text)[0], src=src)

    pool = ThreadPoolExecutor(max_workers=max(1, workers))
    inflight = {}
    try:
        while True:
            while len(inflight) < max(1, workers) * 2:
                key = next(todo, None)
                if key is None:
                    break
                inflight[pool.submit(send, key)] = key
            if not inflight:
                break
            finished, _ = wait(inflight, return_when=FIRST_COMPLETED)
            for fut in finished:
                key = inflight.pop(fut)
                stats["requests"] += 1
                try:
                    raw = fut.result()
                except httpx.HTTPError as e:
                    stats["errors"] += 1
                    streak += 1
                    if streak >= MAX_CONSECUTIVE_ERRORS:
                        raise RuntimeError(f"{streak} consecutive errors, last: {e!r}") from e
                    continue
                streak = 0
                for job in by_line[key]:
                    text, problems = draft(raw, job)
                    store.add_candidate(job.string_id, ENGINE, job.source, text, problems)
                    stats["done"] += 1
            now = time.monotonic()
            if progress_every and now - last >= progress_every:
                last = now
                rate = stats["requests"] / (now - t0)
                print(f"  {stats['requests']}/{len(by_line)} requests, {rate:.1f}/s, {stats['errors']} errors",
                      flush=True)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    stats["seconds"] = round(time.monotonic() - t0, 1)
    return stats


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.passes.tartunlp_pass")
    ap.add_argument("db")
    ap.add_argument("--groups", required=True, help="comma-separated, e.g. ui,items")
    ap.add_argument("--limit", type=int, help="at most N rows")
    ap.add_argument("--workers", type=int, default=1, help="concurrent requests")
    ap.add_argument("--url", help="TartuNLP endpoint (default: $SDVET_TARTUNLP_URL)")
    args = ap.parse_args(argv)
    url = args.url or os.environ.get("SDVET_TARTUNLP_URL")
    if not url or url.rstrip("/") == PUBLIC_URL:
        sys.exit("set SDVET_TARTUNLP_URL (or --url) to a self-hosted TartuNLP API; bulk runs never use the public one")
    groups = [g.strip() for g in args.groups.split(",") if g.strip()]
    store = Store(args.db)
    client = TartuNLP(base_url=url)
    try:
        stats = run(store, client, groups, limit=args.limit, workers=args.workers, progress_every=60)
    except KeyboardInterrupt:
        print("interrupted; finished candidates are saved, rerun to continue")
        sys.exit(130)
    secs = stats["seconds"] or 1e-9
    print(f"rows {stats['rows']}, requests {stats['requests']} ({stats['requests'] / secs:.2f}/s), "
          f"candidates {stats['done']}, errors {stats['errors']}, {stats['seconds']}s")
    print(f"agreement scored for {score_agreement(store, groups)} rows")


if __name__ == "__main__":
    main()
