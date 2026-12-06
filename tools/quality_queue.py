"""Turn the quality signals into the review-queue ``confidence`` and write the signal report.

Usage (from the repo root):  uv run python tools/quality_queue.py [--db ~/sdvet/work/strings.db] [--no-backup]
                                                                 [--work ~/sdvet/work/quality] [--report-only]

``Store.queue`` sorts unreviewed rows by ``(1 - confidence) x visibility``. Every shipped row with at least one
signal gets a ``confidence`` (candidate 0): each signal is turned into a percentile within the row's string group,
and the percentiles are averaged with ``sdvet.quality.WEIGHTS``; the naturalness signals count a quarter on rows
under four words (PLAN). Not calibrated yet: refit the weights once rated rows exist.

The report (``<work>/report.md``, outside the repo: it quotes game text) has each signal's distribution, the 20 worst
rows, and a sanity check on the owner's proofread rows: how many fall in the worst 10% of a signal, and, where the
scorers were also run with ``--set owner-before``, how the machine text the owner replaced scored.
"""

from __future__ import annotations

import argparse
import datetime
import shutil
import statistics
from collections import defaultdict
from pathlib import Path

from sdvet import quality
from sdvet.db import Store

SIGNALS = ("cometkiwi", "backtrans_chrf", "slor", "judge", "agreement")


def _rows(store: Store) -> dict[int, tuple[str, str, str]]:
    return {rid: (grp, en, et) for rid, grp, en, et in quality.scored_rows(store, "shipped")}


def _signals(store: Store, rows) -> dict[str, dict[int, float]]:
    out = defaultdict(dict)
    marks = ",".join("?" * len(SIGNALS))
    for rid, signal, value in store.db.execute(
            f"SELECT string_id, signal, value FROM scores WHERE candidate_id=0 AND signal IN ({marks})", SIGNALS):
        if rid in rows:
            out[signal][rid] = value
    return out


def compute(store: Store) -> dict[int, float]:
    rows = _rows(store)
    groups = {rid: r[0] for rid, r in rows.items()}
    pct = {s: quality.percentiles(v, groups) for s, v in _signals(store, rows).items()}
    out = {}
    for rid, (_, _, et) in rows.items():
        c = quality.confidence({s: p[rid] for s, p in pct.items() if rid in p}, quality.word_count(et))
        if c is not None:
            out[rid] = c
    return out


def store(store_: Store, conf: dict[int, float]) -> None:
    quality.store_scores(store_, "confidence", conf)


def _excerpt(text: str, n: int = 70) -> str:
    text = " / ".join(quality.neutralise(text).split("\n")).replace("|", "\\|")
    return text if len(text) <= n else text[:n - 1] + "…"


def _quantiles(values: list[float]) -> str:
    v = sorted(values)
    q = lambda p: v[min(len(v) - 1, int(p * len(v)))]  # noqa: E731
    return (f"n={len(v)}, mean {statistics.fmean(v):.3f}; min {v[0]:.3f}, p5 {q(.05):.3f}, p25 {q(.25):.3f}, "
            f"median {q(.5):.3f}, p75 {q(.75):.3f}, p95 {q(.95):.3f}, max {v[-1]:.3f}")


def _histogram(values: list[float], bins: int = 10) -> list[str]:
    lo, hi = min(values), max(values)
    width = (hi - lo) / bins or 1
    counts = [0] * bins
    for x in values:
        counts[min(bins - 1, int((x - lo) / width))] += 1
    top = max(counts)
    return [f"    {lo + i * width:8.3f} .. {lo + (i + 1) * width:8.3f} {c:6d} {'#' * round(40 * c / top)}"
            for i, c in enumerate(counts)]


def report(store_: Store, conf: dict[int, float], work: Path) -> str:
    rows = _rows(store_)
    sig = dict(_signals(store_, rows))
    if conf:
        sig["confidence"] = conf
    owner = quality.owner_rows(store_) & set(rows)
    words = {rid: quality.word_count(r[2]) for rid, r in rows.items()}
    lines = [f"# Quality signals ({datetime.date.today()})", "",
             f"{len(rows)} shipped rows; {len(owner)} of them proofread by the owner. Higher = better for every "
             "signal. Naturalness lists skip rows under 4 words (their scores are noise and are down-weighted).", ""]
    p10 = {}
    for s, values in sig.items():
        v = list(values.values())
        p10[s] = sorted(v)[int(0.1 * len(v))]
        lines += [f"## {s}", "", _quantiles(v), "", "```", *_histogram(v), "```", "", "Median by group: " + ", ".join(
            f"{g} {statistics.median(x):.3f}" for g, x in sorted(_by_group(values, rows).items())), "",
            "| id | group | value | English | Estonian |", "|---|---|---|---|---|"]
        pool = [rid for rid in values if s not in quality.NATURALNESS or words[rid] >= quality.SHORT]
        for rid in sorted(pool, key=values.get)[:20]:
            grp, en, et = rows[rid]
            lines.append(f"| {rid} | {grp} | {values[rid]:.3f} | {_excerpt(en)} | {_excerpt(et)} |")
        lines.append("")
    lines += ["## Owner's proofread rows", "",
              f"{len(owner)} rows whose shipped text is the owner's decision (reviewer owner-feedback or "
              "owner-review, see `Store.decision`), scored on the "
              "corrected text. \"Looks bad\" = in the worst 10% of all shipped rows for that signal, so about 10% "
              "is what chance gives.", "", "| signal | scored | looks bad | share |", "|---|---|---|---|"]
    for s, values in sig.items():
        scored = [rid for rid in owner if rid in values]
        bad = [rid for rid in scored if values[rid] < p10[s]]
        lines.append(f"| {s} | {len(scored)} | {len(bad)} | {len(bad) / len(scored):.0%} |" if scored
                     else f"| {s} | 0 | - | - |")
    flagged = [rid for rid in owner if any(rid in v and v[rid] < p10[s] for s, v in sig.items() if s != "confidence")]
    lines += ["", f"In the worst 10% of at least one signal: {len(flagged)} of {len(owner)}.", ""]
    before_lines = []
    for s in SIGNALS:
        f = work / f"{s}.owner_before.jsonl"
        if not f.exists() or s not in sig:
            continue
        before = {rid: r["value"] for rid, r in quality.SignalFile(f).records.items() if r.get("value") is not None}
        pairs = [(before[rid], sig[s][rid]) for rid in before if rid in sig[s]]
        if not pairs:
            continue
        worse = sum(b < a for b, a in pairs)
        bad = sum(b < p10[s] for b, _ in pairs)
        before_lines.append(f"| {s} | {len(pairs)} | {statistics.median(b for b, _ in pairs):.3f} | "
                            f"{statistics.median(a for _, a in pairs):.3f} | {worse} ({worse / len(pairs):.0%}) | "
                            f"{bad} ({bad / len(pairs):.0%}) |")
    if before_lines:
        lines += ["Machine text the owner replaced (`--set owner-before`) against the corrected text of the same rows:",
                  "", "| signal | rows | median before | median after | before scores lower | before looks bad |",
                  "|---|---|---|---|---|---|", *before_lines, ""]
    return "\n".join(lines)


def _by_group(values: dict[int, float], rows) -> dict[str, list[float]]:
    out = defaultdict(list)
    for rid, v in values.items():
        out[rows[rid][0]].append(v)
    return out


def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-quality-confidence")
    if dest.exists():
        return None
    shutil.copy2(path, dest)
    return dest


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--work", type=Path, default=quality.WORK)
    ap.add_argument("--report-only", action="store_true", help="write the report, leave the confidence alone")
    ap.add_argument("--no-backup", action="store_true")
    a = ap.parse_args(argv)
    st = Store(a.db.expanduser())
    conf = compute(st)
    if not a.report_only:
        if not a.no_backup:
            b = backup(a.db.expanduser())
            print(f"backup: {b}" if b else "backup: already exists for today")
        store(st, conf)
        print(f"stored 'confidence' for {len(conf)} rows")
    work = a.work.expanduser()
    work.mkdir(parents=True, exist_ok=True)
    (work / "report.md").write_text(report(st, conf, work) + "\n", encoding="utf-8")
    print(f"report: {work / 'report.md'}")


if __name__ == "__main__":
    main()
