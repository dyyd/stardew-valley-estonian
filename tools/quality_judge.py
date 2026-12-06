"""Naturalness signal ``judge``: G-Eval style 1-5 rating by Llama-3.1-EstLLM-8B-Instruct.

Usage (from the repo root, with llama-server running the instruct model, e.g.
``~/sdvet/llama/llama.sh start Llama-3.1-EstLLM-8B-Instruct-1125.Q6_K.gguf``):
    uv run python tools/quality_judge.py [--db ~/sdvet/work/strings.db] [--url http://localhost:8080]
                                         [--set shipped|owner-before] [--out FILE] [--limit N] [--workers 4]
                                         [--no-backup]

The model sees an Estonian rating instruction, a few invented rated examples (``EXAMPLES``) and the English line
with its Estonian translation (codes neutralised), and answers with one digit. The score is the expected value
over the probabilities of the digits 1-5 among the top log-probabilities of that token (Liu et al. 2023), not the
digit it prints. A rerun only scores rows whose text changed.
"""

from __future__ import annotations

import argparse
import datetime
import math
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sdvet import quality
from sdvet.db import Store

SIGNAL = "judge"
SYSTEM = ("Sa oled kogenud eesti keele toimetaja, kes hindab mängutõlgete keelt. Hinda, kui loomulik on eestikeelne "
          "tõlge emakeelse lugeja jaoks, skaalal 1-5: 1 = otsetõlge või tõlkekeel, eesti keeles nii ei öelda; "
          "2 = arusaadav, aga kohmakas või võõra lauseehitusega; 3 = korrektne, kuid kohati kunstlik; "
          "4 = loomulik, väikeste kõrvalekalletega; 5 = täiesti loomulik eesti keel. Hinda ainult keele "
          "loomulikkust, mitte tõlke täpsust. Vasta ühe numbriga.")
# Invented lines (not game text), one per score level.
EXAMPLES = [
    ("I'm going to the store, do you need anything?", "Ma lähen poodi, kas sul on midagi vaja?", 5),
    ("It's raining cats and dogs out there!", "Väljas sajab kasse ja koeri!", 1),
    ("Thanks for stopping by, it means a lot to me.", "Tänan sind peatumise eest, see tähendab mulle palju.", 2),
    ("The bridge was fixed last week.", "Sild sai eelmisel nädalal parandatud.", 4),
    ("I have been thinking about what you said.", "Ma olen olnud mõtlemas selle üle, mida sa ütlesid.", 2),
    ("Could you bring me some wood?", "Kas sa saaksid mulle natuke puitu tuua?", 4),
    ("Welcome! Make yourself at home.", "Tere tulemast! Tunne end nagu kodus.", 5),
]


def _user(en: str, et: str) -> str:
    return f"Inglise: {en}\nEesti: {et}"


def messages(en: str, et: str) -> list[dict]:
    msgs = [{"role": "system", "content": SYSTEM}]
    for ex_en, ex_et, score in EXAMPLES:
        msgs += [{"role": "user", "content": _user(ex_en, ex_et)}, {"role": "assistant", "content": str(score)}]
    msgs.append({"role": "user", "content": _user(quality.neutralise(en), quality.neutralise(et))})
    return msgs


def expected_score(top: dict[str, float]) -> float | None:
    """``top``: token -> log-probability. Digits 1-5 (stripped) are pooled and renormalised."""
    mass = {}
    for tok, lp in top.items():
        t = tok.strip()
        if t in {"1", "2", "3", "4", "5"}:
            mass[int(t)] = mass.get(int(t), 0.0) + math.exp(lp)
    total = sum(mass.values())
    return sum(s * p for s, p in mass.items()) / total if total else None


def make_asker(url: str):
    import httpx

    client = httpx.Client(timeout=120.0)

    def ask(msgs: list[dict]) -> dict[str, float]:
        r = client.post(f"{url}/v1/chat/completions", json={
            "messages": msgs, "max_tokens": 1, "temperature": 0, "logprobs": True, "top_logprobs": 10,
            "cache_prompt": True})
        r.raise_for_status()
        content = r.json()["choices"][0]["logprobs"]["content"][0]
        return {c["token"]: c["logprob"] for c in content["top_logprobs"]}

    return ask


def run(store: Store, ask, out: quality.SignalFile, which: str = "shipped", workers: int = 1,
        limit: int | None = None, log=lambda *a: None) -> dict[int, float]:
    rows = list(quality.scored_rows(store, which))
    todo = [r for r in rows if out.value(r[0], r[3]) is None][:limit]
    log(f"{len(rows)} rows, {len(todo)} to score")
    t0 = time.time()

    def one(row):
        rid, _, en, et = row
        top = ask(messages(en, et))
        return row, expected_score(top), max(top, key=top.get) if top else None

    with ThreadPoolExecutor(workers) as pool:
        for i, ((rid, _, _, et), score, best) in enumerate(pool.map(one, todo)):
            out.add(rid, et, score, top=best)
            if i % 500 == 499 or i == len(todo) - 1:
                out.save()
                log(f"  {i + 1}/{len(todo)} ({quality.rate(i + 1, time.time() - t0):.1f} rows/s)")
    return {rid: out.value(rid, et) for rid, _, _, et in rows if out.value(rid, et) is not None}


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-quality-signals-judge")
    if dest.exists():
        return None
    shutil.copy2(path, dest)
    return dest


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--url", default="http://localhost:8080")
    ap.add_argument("--set", dest="which", default="shipped", choices=("shipped", "owner-before"))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--no-backup", action="store_true")
    a = ap.parse_args(argv)
    suffix = "" if a.which == "shipped" else "." + a.which.replace("-", "_")
    out = quality.SignalFile(a.out or quality.WORK / f"{SIGNAL}{suffix}.jsonl")
    store = Store(a.db.expanduser())
    t0 = time.time()
    values = run(store, make_asker(a.url), out, a.which, a.workers, a.limit, log=print)
    print(f"{len(values)} rows scored in {time.time() - t0:.0f} s -> {out.path}")
    if a.which == "shipped":
        if not a.no_backup:
            b = backup(a.db.expanduser())
            print(f"backup: {b}" if b else "backup: already exists for today")
        quality.store_scores(store, SIGNAL, values)
        print(f"stored {len(values)} '{SIGNAL}' scores")


if __name__ == "__main__":
    main()
