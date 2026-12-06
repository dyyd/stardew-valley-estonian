"""Agreement between the machine drafts of a row (every draft engine, every source language).

Only the machine-draft engines take part (``ENGINE_WEIGHTS``); Claude's translation and Grok's review are what the
agreement is meant to check, so they stay out. TranslateGemma counts much less than TartuNLP: it breaks placeholders
in about 18% of its drafts and sometimes invents a meaning (PLAN, phase 1), so it is a weak vote. Its
placeholder-broken drafts (any problem: missing or changed codes, glued case endings, a runaway) are left out
entirely. Every draft stays in the ``candidates`` table for comparison; this only decides what the score counts.

The row score ('agreement', candidate 0) feeds the review queue's confidence (``sdvet.quality.WEIGHTS``).

    uv run python -m sdvet.agreement STRINGS_DB [--groups ui,items,...]   # rescore every row of the groups
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict

from sdvet.chrf import pairwise_agreement
from sdvet.db import Store

# Weight of each machine-draft engine in the agreement; a pair of drafts counts with the product of their weights.
ENGINE_WEIGHTS = {"tartunlp": 1.0, "translategemma": 0.1}
# Engines whose drafts are left out when they have any problem (PLAN: drop placeholder-broken TranslateGemma drafts).
DROP_BROKEN = {"translategemma"}
GROUPS = ("ui", "items", "dialogue", "events", "mail", "maps", "other")


def counts(engine: str, problems: list[str]) -> bool:
    """Whether a draft of ``engine`` with ``problems`` takes part in the agreement."""
    return engine in ENGINE_WEIGHTS and not (engine in DROP_BROKEN and problems)


def score_agreement(store: Store, groups=None, ids=None) -> int:
    """Weighted mean pairwise chrF over a row's counted drafts (score 'agreement', candidate_id 0) and each counted
    draft's weighted mean chrF vs the rest ('agreement' on the candidate). Rescores the rows of ``groups``, or the
    rows ``ids``; their old agreement scores are replaced, so a row left with fewer than two counted drafts has
    none. Returns rows scored."""
    if (groups is None) == (ids is None):
        raise ValueError("pass groups or ids")
    if groups is not None:
        marks = ",".join("?" * len(groups))
        rows = [sid for (sid,) in store.db.execute(f"SELECT id FROM strings WHERE grp IN ({marks})", list(groups))]
    else:
        rows = sorted(set(ids))
    drafts: dict[int, dict[int, str]] = defaultdict(dict)
    weights: dict[int, float] = {}
    engines = list(ENGINE_WEIGHTS)
    emarks = ",".join("?" * len(engines))
    for chunk in _chunks(rows):
        smarks = ",".join("?" * len(chunk))
        for r in store.db.execute(
                f"SELECT id, string_id, engine, text, problems FROM candidates"
                f" WHERE engine IN ({emarks}) AND string_id IN ({smarks})", engines + chunk):
            if counts(r["engine"], json.loads(r["problems"])):
                drafts[r["string_id"]][r["id"]] = r["text"]
                weights[r["id"]] = ENGINE_WEIGHTS[r["engine"]]
    out = []
    for sid, texts in drafts.items():
        row, per = pairwise_agreement(texts, weights)
        if row is None:
            continue
        out.append((sid, 0, row))
        out += [(sid, cid, v) for cid, v in per.items()]
    with store.db:
        for chunk in _chunks(rows):
            store.db.execute(f"DELETE FROM scores WHERE signal='agreement' AND string_id IN "
                             f"({','.join('?' * len(chunk))})", chunk)
        store.db.executemany(
            "INSERT OR REPLACE INTO scores (string_id, candidate_id, signal, value) VALUES (?,?,'agreement',?)", out)
    return len({sid for sid, _, _ in out})


def _chunks(items: list[int], n: int = 500):
    for i in range(0, len(items), n):
        yield items[i:i + n]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.agreement")
    ap.add_argument("db")
    ap.add_argument("--groups", default=",".join(GROUPS), help="comma-separated (default: all seven)")
    a = ap.parse_args(argv)
    groups = [g.strip() for g in a.groups.split(",") if g.strip()]
    print(f"agreement scored for {score_agreement(Store(a.db), groups)} rows")


if __name__ == "__main__":
    main()
