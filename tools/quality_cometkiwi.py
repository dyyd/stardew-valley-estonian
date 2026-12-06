"""Meaning signal ``cometkiwi``: CometKiwi (Unbabel/wmt22-cometkiwi-da) QE, English -> shipped Estonian.

Usage (from the repo root, in an environment with ``unbabel-comet``):
    python tools/quality_cometkiwi.py [--db ~/sdvet/work/strings.db] [--set shipped|owner-before] [--out FILE]
                                      [--batch 32] [--limit N] [--no-backup]

The model is gated on Hugging Face: the account must have accepted its licence (CC BY-NC-SA) and be logged in
(``hf auth login``). Codes are neutralised the same way in source and translation (``sdvet.quality.neutralise``).
The 0.5B model needs about 3 GB of VRAM; GPU jobs still run one at a time (stop TartuNLP first). A rerun only scores
rows whose text changed.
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

SIGNAL = "cometkiwi"
MODEL = "Unbabel/wmt22-cometkiwi-da"


def make_predictor(batch: int):
    from comet import download_model, load_from_checkpoint

    model = load_from_checkpoint(download_model(MODEL))
    return lambda pairs: model.predict(pairs, batch_size=batch, gpus=1, progress_bar=False).scores


def run(store: Store, predict, out: quality.SignalFile, which: str = "shipped", chunk: int = 1024,
        limit: int | None = None, log=lambda *a: None) -> dict[int, float]:
    rows = list(quality.scored_rows(store, which))
    todo = [r for r in rows if out.value(r[0], r[3]) is None][:limit]
    log(f"{len(rows)} rows, {len(todo)} to score")
    t0 = time.time()
    for i in range(0, len(todo), chunk):
        part = todo[i:i + chunk]
        scores = predict([{"src": quality.neutralise(en), "mt": quality.neutralise(et)} for _, _, en, et in part])
        for (rid, _, _, et), s in zip(part, scores):
            out.add(rid, et, float(s))
        out.save()
        log(f"  {i + len(part)}/{len(todo)} ({quality.rate(i + len(part), time.time() - t0):.1f} rows/s)")
    return {rid: out.value(rid, et) for rid, _, _, et in rows if out.value(rid, et) is not None}


def vram() -> str:
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except OSError:
        return "?"


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-quality-signals-cometkiwi")
    if dest.exists():
        return None
    shutil.copy2(path, dest)
    return dest


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--set", dest="which", default="shipped", choices=("shipped", "owner-before"))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-backup", action="store_true")
    a = ap.parse_args(argv)
    suffix = "" if a.which == "shipped" else "." + a.which.replace("-", "_")
    out = quality.SignalFile(a.out or quality.WORK / f"{SIGNAL}{suffix}.jsonl")
    print("VRAM before load:", vram())
    predict = make_predictor(a.batch)
    store = Store(a.db.expanduser())
    t0 = time.time()
    values = run(store, predict, out, a.which, limit=a.limit, log=print)
    print(f"{len(values)} rows scored in {time.time() - t0:.0f} s -> {out.path}; VRAM at end: {vram()}")
    if a.which == "shipped":
        if not a.no_backup:
            b = backup(a.db.expanduser())
            print(f"backup: {b}" if b else "backup: already exists for today")
        quality.store_scores(store, SIGNAL, values)
        print(f"stored {len(values)} '{SIGNAL}' scores")


if __name__ == "__main__":
    main()
