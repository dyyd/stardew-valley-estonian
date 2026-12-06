"""TranslateGemma drafts (llama-server, raw /completion prompt) for every row in some groups:
one candidate per source language, then chrF agreement over all of a row's candidates.

Usage: python -m sdvet.passes.translategemma_pass STRINGS_DB --groups ui,items --sources en,de,ru
           [--limit N] [--workers K] [--url http://localhost:8080]

Start the server first: cd ~/sdvet/llama && NP=4 ./llama.sh start translategemma-12b-it.Q5_K_M.gguf
(NP parallel slots pair with --workers). Sources are processed in the order given, so
`--sources en,de,ru` drafts every English line before any German one.
Resumable like the TartuNLP pass: a (row, source) with a translategemma candidate is skipped and
every candidate is committed as soon as it arrives.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import httpx

from sdvet.agreement import score_agreement
from sdvet.db import Store
from sdvet.engines.llamacpp import LlamaCpp, translategemma_prompt
from sdvet.mask import Token, mask
from sdvet.passes.tartunlp_pass import SOURCE_LANGS, Job, draft, pending_jobs

ENGINE = "translategemma"
LANG_CODE = {label: key for key, label in SOURCE_LANGS.items()}  # eng -> en (TranslateGemma's codes)
MAX_PREDICT = 600
STOP = ["<end_of_turn>"]
MAX_CONSECUTIVE_ERRORS = 20

_TAG_WS_RE = re.compile(r'([ \t]*)<x id="(\d+)"/>([ \t]*)')
_TAG_RE = re.compile(r'<x id="(\d+)"/>')
_CLOSING = set(".,!?:;)]…%")
_OPENING = set("([„“\"")
_FINAL_PUNCT_RE = re.compile(r"[.!?…:;。]\W*\s*$")


def n_predict_for(masked: str) -> int:
    """Generation cap: generous for a normal draft, small enough to cut off a repetition loop."""
    return min(MAX_PREDICT, 32 + len(masked))


def tidy(raw: str, masked_src: str, tokens: list[Token]) -> str:
    """Drop whitespace the model put around placeholders where the source had none, and give the line
    the source's leading/trailing whitespace. Structural codes ('^', '#', newline...) get the source's
    tight spacing back; inserts ('{0}', '@'...) only lose a space before/after punctuation."""
    kinds = {t.id: t.kind for t in tokens}
    tight = {}  # id -> (no space before in source, no space after in source)
    for m in _TAG_RE.finditer(masked_src):
        before = masked_src[:m.start()]
        after = masked_src[m.end():]
        tight[int(m.group(1))] = (not before[-1:].isspace(), not after[:1].isspace())
    out = raw.strip()

    def repl(m: re.Match) -> str:
        tid = int(m.group(2))
        pre, post = m.group(1), m.group(3)
        if tid not in tight:
            return m.group(0)
        tb, ta = tight[tid]
        prev_ch = out[m.start() - 1] if m.start() > 0 else ""
        next_ch = out[m.end()] if m.end() < len(out) else ""
        if kinds.get(tid) == "structural":
            pre = "" if tb else pre
            post = "" if ta else post
        else:
            if tb and pre and prev_ch in _OPENING:
                pre = ""
            if ta and post and next_ch in _CLOSING:
                post = ""
        return f'{pre}<x id="{tid}"/>{post}'

    out = _TAG_WS_RE.sub(repl, out)
    # TranslateGemma ends nearly every item name / label with '.'; keep it only if the source has one
    if out.endswith(".") and not out.endswith("..") and not _FINAL_PUNCT_RE.search(masked_src):
        out = out[:-1]
    stripped = masked_src.strip()
    lead = masked_src[:len(masked_src) - len(masked_src.lstrip())]
    trail = masked_src[len(stripped) + len(lead):]
    return lead + out + trail


def run(store: Store, client: LlamaCpp, groups, sources=("en",), limit: int | None = None, workers: int = 1,
        progress_every: float | None = None) -> Counter:
    """Translate every pending (row, source), sources in the order given. Identical lines are sent once.
    Returns counts: rows, requests, done, errors, runaway, tokens, prompt_tokens, seconds."""
    labels = {k: SOURCE_LANGS[k] for k in sources}
    order = {lab: i for i, lab in enumerate(labels.values())}
    jobs = sorted(pending_jobs(store, groups, limit, engine=ENGINE, sources=labels), key=lambda j: order[j.source])
    by_line: dict[tuple[str, str], list[Job]] = defaultdict(list)
    for j in jobs:
        by_line[j.source, j.text].append(j)
    stats = Counter(rows=len({j.string_id for j in jobs}))
    todo = iter(by_line)
    t0 = last = time.monotonic()
    streak = 0

    def send(key):
        label, text = key
        masked = mask(text)[0]
        return client.complete(translategemma_prompt(masked, src=LANG_CODE[label]),
                               n_predict=n_predict_for(masked), temperature=0.0, stop=STOP)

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
                    res = fut.result()
                except httpx.HTTPError as e:
                    stats["errors"] += 1
                    streak += 1
                    if streak >= MAX_CONSECUTIVE_ERRORS:
                        raise RuntimeError(f"{streak} consecutive errors, last: {e!r}") from e
                    continue
                streak = 0
                stats["tokens"] += res.tokens
                stats["prompt_tokens"] += res.prompt_tokens
                masked, tokens = mask(key[1])
                raw = tidy(res.content, masked, tokens)
                for job in by_line[key]:
                    text, problems = draft(raw, job)
                    if res.truncated:
                        problems.append("runaway")
                        stats["runaway"] += 1
                    store.add_candidate(job.string_id, ENGINE, job.source, text, problems)
                    stats["done"] += 1
            now = time.monotonic()
            if progress_every and now - last >= progress_every:
                last = now
                el = now - t0
                print(f"  {stats['requests']}/{len(by_line)} requests ({key[0]}), {stats['requests'] / el:.2f}/s, "
                      f"{stats['tokens'] / el:.0f} tok/s, {stats['errors']} errors, {stats['runaway']} runaway",
                      flush=True)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    stats["seconds"] = round(time.monotonic() - t0, 1)
    return stats


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.passes.translategemma_pass")
    ap.add_argument("db")
    ap.add_argument("--groups", required=True, help="comma-separated, e.g. ui,items")
    ap.add_argument("--sources", default="en", help="comma-separated of en,de,ru (processed in this order)")
    ap.add_argument("--limit", type=int, help="at most N rows")
    ap.add_argument("--workers", type=int, default=1, help="concurrent requests (match llama-server -np)")
    ap.add_argument("--url", help="llama-server base URL (default: $SDVET_LLAMA_URL or http://localhost:8080)")
    args = ap.parse_args(argv)
    groups = [g.strip() for g in args.groups.split(",") if g.strip()]
    sources = [x.strip() for x in args.sources.split(",") if x.strip()]
    bad = [x for x in sources if x not in SOURCE_LANGS]
    if bad:
        sys.exit(f"unknown source(s) {bad}; choose from {sorted(SOURCE_LANGS)}")
    store = Store(args.db)
    client = LlamaCpp(base_url=args.url)
    try:
        stats = run(store, client, groups, sources=sources, limit=args.limit, workers=args.workers,
                    progress_every=60)
    except KeyboardInterrupt:
        print("interrupted; finished candidates are saved, rerun to continue")
        sys.exit(130)
    secs = stats["seconds"] or 1e-9
    print(f"rows {stats['rows']}, requests {stats['requests']} ({stats['requests'] / secs:.2f}/s), "
          f"candidates {stats['done']}, errors {stats['errors']}, runaway {stats['runaway']}, "
          f"{stats['tokens'] / secs:.0f} tok/s, {stats['seconds']}s")
    print(f"agreement scored for {score_agreement(store, groups)} rows")


if __name__ == "__main__":
    main()
