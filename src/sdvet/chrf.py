"""chrF (character n-gram F-score, Popović 2015) and agreement between MT drafts.

Same recipe as sacrebleu's default chrF (n=6, beta=2, whitespace removed), scaled 0-1.
When a string is shorter than n characters only the orders both strings have are used.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations


def _ngrams(s: str, n: int) -> Counter:
    return Counter(s[i:i + n] for i in range(len(s) - n + 1))


def chrf(hyp: str, ref: str, order: int = 6, beta: float = 2.0) -> float:
    h, r = "".join(hyp.split()), "".join(ref.split())
    if not h or not r:
        return 1.0 if h == r else 0.0
    precs, recs = [], []
    for n in range(1, order + 1):
        hc, rc = _ngrams(h, n), _ngrams(r, n)
        if not hc or not rc:
            break
        match = sum((hc & rc).values())
        precs.append(match / sum(hc.values()))
        recs.append(match / sum(rc.values()))
    p, rr = sum(precs) / len(precs), sum(recs) / len(recs)
    if p + rr == 0:
        return 0.0
    b2 = beta * beta
    return (1 + b2) * p * rr / (b2 * p + rr)


def symmetric_chrf(a: str, b: str) -> float:
    """chrF is asymmetric (recall-weighted); drafts have no reference, so average both directions."""
    return (chrf(a, b) + chrf(b, a)) / 2


def pairwise_agreement(texts: dict, weights: dict | None = None) -> tuple[float | None, dict]:
    """texts: {candidate_id: text}. Returns (mean pairwise chrF, {candidate_id: mean chrF vs the others}).

    ``weights`` ({candidate_id: weight}, default 1 each) discounts some drafts: a pair counts with the product of
    its two weights in the row mean, and each other draft counts with its own weight in a candidate's mean.
    Fewer than two drafts (or no pair with a positive weight): (None, {})."""
    if len(texts) < 2:
        return None, {}
    ids = list(texts)
    w = {i: 1.0 if weights is None else float(weights.get(i, 1.0)) for i in ids}
    pair = {}
    for a, b in combinations(ids, 2):
        pair[a, b] = pair[b, a] = symmetric_chrf(texts[a], texts[b])
    pairs = list(combinations(ids, 2))
    den = sum(w[a] * w[b] for a, b in pairs)
    if den <= 0:
        return None, {}
    row = sum(w[a] * w[b] * pair[a, b] for a, b in pairs) / den
    per = {}
    for i in ids:
        others = sum(w[j] for j in ids if j != i)
        if others > 0:
            per[i] = sum(w[j] * pair[i, j] for j in ids if j != i) / others
    return row, per
