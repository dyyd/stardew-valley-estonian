"""Naturalness signal ``slor``: SLOR of the shipped Estonian under the base Llama-3.1-EstLLM-8B-0525.

Usage (from the repo root, in an environment with llama-cpp-python built for CUDA and numpy):
    python tools/quality_slor.py [--db ~/sdvet/work/strings.db] [--model ~/sdvet/models/Llama-3.1-EstLLM-8B-0525.Q8_0.gguf]
                                 [--set shipped|owner-before] [--out FILE] [--limit N] [--no-backup]

llama-server cannot return prompt log-probabilities, so this runs one forward pass per line in-process
(llama-cpp-python with ``logits_all``). Each line is scored after a fixed Estonian context (``PREFIX``), with its codes
swapped for neutral words (``sdvet.quality.neutralise``); only the line's own tokens count. SLOR = (sum of the
line's LM log-probabilities - its unigram log-probability) / tokens, with the unigram model estimated from all shipped
lines (``sdvet.quality.Unigram``). The signal file keeps each line's LM log-probability sum, so a rerun only runs
the model on changed lines and recomputes SLOR for all. GPU jobs run one at a time: stop TartuNLP first (the Q8_0
model takes about 9 GB).
"""

from __future__ import annotations

import argparse
import datetime
import shutil
import subprocess
import time
from pathlib import Path

from sdvet import quality
from sdvet.db import Store

SIGNAL = "slor"
MODEL = Path("~/sdvet/models/Llama-3.1-EstLLM-8B-0525.Q8_0.gguf").expanduser()
PREFIX = "Järgnev rida on pärit Stardew Valley mängu eestikeelsest tõlkest.\n\n"


class LlamaLM:
    """llama-cpp-python model: tokenize, and the log-probability of each next token of a sequence."""

    def __init__(self, path: Path, n_ctx: int = 2048):
        from llama_cpp import Llama

        self.llm = Llama(model_path=str(path), n_gpu_layers=-1, n_ctx=n_ctx, n_batch=512, logits_all=True,
                         verbose=False)
        self.n_vocab = self.llm.n_vocab()
        self.n_ctx = n_ctx

    def tokenize(self, text: str, bos: bool = False) -> list[int]:
        return self.llm.tokenize(text.encode(), add_bos=bos, special=False)

    def next_logprobs(self, tokens: list[int]) -> list[float]:
        """log p(tokens[i+1] | tokens[:i+1]) for every i."""
        import numpy as np

        self.llm.reset()
        self.llm.eval(tokens)
        logits = np.asarray(self.llm.scores[:len(tokens) - 1], dtype=np.float32)
        m = logits.max(axis=1, keepdims=True)
        lse = (m[:, 0] + np.log(np.exp(logits - m).sum(axis=1)))
        nxt = np.asarray(tokens[1:])
        return (logits[np.arange(len(nxt)), nxt] - lse).tolist()


def line_logprobs(lm, prefix: list[int], line: list[int]) -> list[float]:
    return lm.next_logprobs(prefix + line)[len(prefix) - 1:]


def run(store: Store, lm, out: quality.SignalFile, which: str = "shipped", prefix: str = PREFIX,
        max_tokens: int = 1900, limit: int | None = None, log=lambda *a: None) -> dict[int, float]:
    shipped = list(quality.scored_rows(store, "shipped"))
    rows = shipped if which == "shipped" else list(quality.scored_rows(store, which))
    tokens = {}
    for rid, _, _, et in rows:
        tokens[rid] = lm.tokenize(quality.neutralise(et))
    uni = quality.Unigram([lm.tokenize(quality.neutralise(et)) for _, _, _, et in shipped] if which != "shipped"
                          else tokens.values(), vocab=lm.n_vocab)
    pre = lm.tokenize(prefix, bos=True)
    todo = [r for r in rows if r[0] not in out.records or out.records[r[0]]["hash"] != quality.text_hash(r[3])]
    todo = [r for r in todo if 0 < len(tokens[r[0]]) <= max_tokens][:limit]
    log(f"{len(rows)} rows, {len(todo)} to score")
    t0 = time.time()
    for i, (rid, _, _, et) in enumerate(todo):
        lps = line_logprobs(lm, pre, tokens[rid])
        out.add(rid, et, None, lm=sum(lps), tokens=len(lps), neutral=quality.neutralise(et))
        if i % 500 == 499 or i == len(todo) - 1:
            out.save()
            log(f"  {i + 1}/{len(todo)} ({quality.rate(i + 1, time.time() - t0):.1f} rows/s)")
    values = {}
    for rid, _, _, et in rows:
        r = out.records.get(rid)
        if r is None or r["hash"] != quality.text_hash(et) or r.get("lm") is None:
            continue
        r["value"] = values[rid] = (r["lm"] - sum(uni.logprob(t) for t in tokens[rid])) / r["tokens"]
    out.save()
    return values


def vram() -> str:
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except OSError:
        return "?"


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-quality-signals-slor")
    if dest.exists():
        return None
    shutil.copy2(path, dest)
    return dest


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--model", type=Path, default=MODEL)
    ap.add_argument("--set", dest="which", default="shipped", choices=("shipped", "owner-before"))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-backup", action="store_true")
    a = ap.parse_args(argv)
    suffix = "" if a.which == "shipped" else "." + a.which.replace("-", "_")
    out = quality.SignalFile(a.out or quality.WORK / f"{SIGNAL}{suffix}.jsonl")
    print("VRAM before load:", vram())
    t0 = time.time()
    lm = LlamaLM(a.model.expanduser())
    print(f"model loaded in {time.time() - t0:.0f} s; VRAM: {vram()}")
    store = Store(a.db.expanduser())
    t0 = time.time()
    values = run(store, lm, out, a.which, limit=a.limit, log=print)
    print(f"{len(values)} rows scored in {time.time() - t0:.0f} s -> {out.path}; VRAM at end: {vram()}")
    if a.which == "shipped":
        if not a.no_backup:
            b = backup(a.db.expanduser())
            print(f"backup: {b}" if b else "backup: already exists for today")
        quality.store_scores(store, SIGNAL, values)
        print(f"stored {len(values)} '{SIGNAL}' scores")


if __name__ == "__main__":
    main()
