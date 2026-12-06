"""Masking coverage: which game codes does mask() leave in the text it sends to MT?

Usage: python -m sdvet.maskcheck STRINGS_DB
"""

from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict

from sdvet.db import Store
from sdvet.mask import mask

CODE_CHARS = set("$%#{}[]^|@\n")
_PLACEHOLDER = re.compile(r'<x id="\d+"/>')


def leftovers(text: str) -> set[str]:
    masked, _ = mask(text)
    return set(_PLACEHOLDER.sub("", masked)) & CODE_CHARS


def token_counts(texts) -> dict[str, Counter]:
    counts: dict[str, Counter] = defaultdict(Counter)
    for t in texts:
        for tok in mask(t)[1]:
            counts[tok.kind][tok.text] += 1
    return counts


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    texts = [r[0] for r in Store(argv[0]).db.execute("SELECT en FROM strings")]
    hits: dict[str, list[str]] = defaultdict(list)
    any_left = 0
    for t in texts:
        left = leftovers(t)
        any_left += bool(left)
        for c in left:
            hits[c].append(t)
    print(f"{len(texts)} rows, {any_left} with leftover code characters after masking")
    for c, ts in sorted(hits.items(), key=lambda x: -len(x[1])):
        print(f"\n{c!r}: {len(ts)} rows")
        shown = 0
        for t in sorted(ts, key=len):
            if shown == 5:
                break
            if len(t) <= 80:
                print("   ", repr(t))
                shown += 1
    for kind, cnt in token_counts(texts).items():
        print(f"\ntop {kind} tokens:", ", ".join(f"{t!r}×{n}" for t, n in cnt.most_common(10)))


if __name__ == "__main__":
    main()
