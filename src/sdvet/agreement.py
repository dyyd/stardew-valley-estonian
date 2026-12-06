"""Agreement between all MT drafts of a row (every engine, every source language)."""

from __future__ import annotations

from collections import defaultdict

from sdvet.chrf import pairwise_agreement
from sdvet.db import Store


def score_agreement(store: Store, groups) -> int:
    """Mean pairwise chrF over all of a row's candidates (score 'agreement', candidate_id 0) and each
    candidate's mean chrF vs the rest ('agreement' on the candidate). Returns rows scored (>= 2 drafts)."""
    marks = ",".join("?" * len(groups))
    drafts: dict[int, dict[int, str]] = defaultdict(dict)
    for r in store.db.execute(
            f"SELECT c.id, c.string_id, c.text FROM candidates c JOIN strings s ON s.id = c.string_id"
            f" WHERE s.grp IN ({marks})", list(groups)):
        drafts[r["string_id"]][r["id"]] = r["text"]
    out = []
    for sid, texts in drafts.items():
        row, per = pairwise_agreement(texts)
        if row is None:
            continue
        out.append((sid, 0, row))
        out += [(sid, cid, v) for cid, v in per.items()]
    with store.db:
        store.db.executemany(
            "INSERT OR REPLACE INTO scores (string_id, candidate_id, signal, value) VALUES (?,?,'agreement',?)", out)
    return len({sid for sid, _, _ in out})
