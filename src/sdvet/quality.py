"""Quality signals for the review queue (PLAN "Proofreading, worst first").

The scorers (``tools/quality_*.py``) read the shipped Estonian of every row and write one value per row and signal,
higher = better:

- ``cometkiwi``: CometKiwi QE, English -> shipped Estonian;
- ``backtrans_chrf``: chrF of the TartuNLP et->en back-translation against the English;
- ``slor``: SLOR of the Estonian line under the base EstLLM-8B;
- ``judge``: G-Eval style 1-5 rating by EstLLM-8B-Instruct (optional);
- ``agreement``: chrF agreement between the machine drafts (``sdvet.agreement``, stored by the draft passes and
  ``tools/merge_worker_db.py``): TranslateGemma counts a tenth as much as TartuNLP, and its placeholder-broken
  drafts are left out.

Every scorer sees the line with its codes neutralised the same way (``neutralise``): runtime inserts become a name
("Alex", or "5" before the gold unit "g"), box and segment separators become line breaks, other codes are dropped.

Each scorer keeps its results in a JSONL file under ``~/sdvet/work/quality/`` keyed by row id and a hash of the scored
text, so a rerun only scores rows whose text changed; the values are also written to the ``scores`` table
(candidate 0). ``confidence`` turns the signals into the row's ``confidence`` score, which the review queue sorts by.
The confidence is not calibrated yet (PLAN: fit the weights on rated rows); until then it is a weighted mean of
within-group percentiles.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from sdvet.db import PEOPLE
from sdvet.mask import Token, mask

WORK = Path("~/sdvet/work/quality").expanduser()
GROUPS = ("ui", "items", "dialogue", "events", "mail", "maps", "other")
OWNER = set(PEOPLE)  # the owner's reviewers: in-game notes (owner-feedback) and the review tool (owner-review)
NAME, NUMBER = "Alex", "5"
_BREAKS = {"#", "^", "|", "\n", "[#]"}
_PLACEHOLDER_RE = re.compile(r'<x id="(\d+)"/>')
_SLOT_RE = re.compile(r"\{\d+\}")

# Weights of the uncalibrated confidence; naturalness counts a quarter on rows under SHORT words.
WEIGHTS = {"cometkiwi": 1.0, "backtrans_chrf": 1.0, "slor": 0.75, "judge": 0.75, "agreement": 0.5}
NATURALNESS = {"slor", "judge"}
SHORT, SHORT_FACTOR = 4, 0.25


def rate(done: int, elapsed: float) -> float:
    """Rows per second for the progress lines. ``elapsed`` can be 0 on a coarse clock (Windows' ``time.time``
    ticks every ~16 ms, so a fast run measures nothing; issue #40), so it is floored at a microsecond."""
    return done / max(elapsed, 1e-6)


def neutralise_masked(masked: str, tokens: list[Token]) -> str:
    """Replace the ``<x id="N"/>`` tags of ``masked`` (made from a text whose ``mask`` gave ``tokens``)."""
    by_id = {t.id: t for t in tokens}

    def repl(m: re.Match[str]) -> str:
        t = by_id.get(int(m.group(1)))
        if t is None:
            return " "
        if t.kind == "insert":
            return NUMBER if _SLOT_RE.fullmatch(t.text) and masked[m.end():m.end() + 1] == "g" else NAME
        if t.text in _BREAKS or t.text.startswith("#$"):
            return "\n"
        return " "

    text = _PLACEHOLDER_RE.sub(repl, masked)
    lines = (re.sub(r" +([.,!?;:])", r"\1", re.sub(r"[ \t]+", " ", ln)).strip() for ln in text.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def neutralise(text: str) -> str:
    masked, tokens = mask(text)
    return neutralise_masked(masked, tokens)


def word_count(text: str) -> int:
    return len(neutralise(text).split())


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def slor(lm_logprobs: list[float], unigram_logprobs: list[float]) -> float | None:
    """Syntactic log-odds ratio (Kann et al. 2018): (log p_LM(line) - log p_unigram(line)) / tokens."""
    if not lm_logprobs:
        return None
    return (sum(lm_logprobs) - sum(unigram_logprobs)) / len(lm_logprobs)


class Unigram:
    """Add-k smoothed unigram model over token ids, estimated from the scored lines themselves."""

    def __init__(self, sequences, vocab: int | None = None, k: float = 0.5):
        self.counts = Counter(t for seq in sequences for t in seq)
        self.total = sum(self.counts.values())
        self.vocab = max(vocab or 0, len(self.counts) + 1)
        self.k = k
        self._norm = math.log(self.total + k * self.vocab)

    def logprob(self, token: int) -> float:
        return math.log(self.counts.get(token, 0) + self.k) - self._norm


def percentiles(values: dict[int, float], groups: dict[int, str]) -> dict[int, float]:
    """Mid-rank percentile (0-1) of each value within its group: the lowest value of a group of n gets 0.5/n."""
    by_group = defaultdict(list)
    for rid, v in values.items():
        by_group[groups.get(rid) or "other"].append((v, rid))
    out = {}
    for items in by_group.values():
        items.sort()
        n, i = len(items), 0
        while i < n:
            j = i
            while j + 1 < n and items[j + 1][0] == items[i][0]:
                j += 1
            p = ((i + j) / 2 + 0.5) / n
            for _, rid in items[i:j + 1]:
                out[rid] = p
            i = j + 1
    return out


def confidence(pct: dict[str, float], words: int) -> float | None:
    """Weighted mean of a row's signal percentiles; None when the row has no signal."""
    num = den = 0.0
    for signal, p in pct.items():
        w = WEIGHTS.get(signal, 0.0)
        if signal in NATURALNESS and words < SHORT:
            w *= SHORT_FACTOR
        num, den = num + w * p, den + w
    return num / den if den else None


class SignalFile:
    """JSONL results of one scorer: ``{"id", "hash", "value", ...}`` per row, last line per id wins."""

    def __init__(self, path: Path):
        self.path = Path(path).expanduser()
        self.records: dict[int, dict] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    self.records[int(r["id"])] = r

    def value(self, rid: int, text: str) -> float | None:
        r = self.records.get(rid)
        return r["value"] if r and r["hash"] == text_hash(text) else None

    def add(self, rid: int, text: str, value: float | None, **extra) -> None:
        self.records[rid] = {"id": rid, "hash": text_hash(text), "value": value, **extra}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            for r in self.records.values():
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        tmp.replace(self.path)


def scored_rows(store, which: str = "shipped"):
    """Yield ``(id, grp, en, et)``.

    shipped:      every row the pack ships, with the text exactly as shipped (``sdvet.build.shipped_rows``);
    owner-before: the rows whose latest decision is the owner's (reviewer "owner-feedback"), with the machine text
                  they replaced (the latest clean Claude candidate), when it differs: a sanity check, since these
                  lines needed an edit and should score worse than the shipped ones.
    """
    from sdvet.build import ENGINE, OK_PROBLEMS, normalise, shipped_rows
    from sdvet.extract import group_of

    groups = set(GROUPS)
    if which == "shipped":
        for r, text in shipped_rows(store, groups):
            yield r["id"], r["grp"] or group_of(r["asset"]), r["en"], text
        return
    if which != "owner-before":
        raise ValueError(which)
    for sid in sorted(owner_rows(store)):
        final = store.decision(sid)["text"]
        r = store.db.execute("SELECT id, asset, key, en, grp FROM strings WHERE id=?", (sid,)).fetchone()
        cands = [c for c in store.candidates(sid) if c["engine"] == ENGINE and not set(c["problems"]) - OK_PROBLEMS]
        if not cands:
            continue
        before = normalise(cands[-1]["text"], r["key"])
        if before != normalise(final or "", r["key"]):
            yield sid, r["grp"] or group_of(r["asset"]), r["en"], before


def owner_rows(store) -> set[int]:
    """The owner's proofread rows: rows whose shipped text is the owner's decision (``Store.decision``, where a
    person's review wins over later machine edits), from in-game notes or the review tool."""
    marks = ",".join("?" * len(OWNER))
    ids = [sid for (sid,) in store.db.execute(
        f"SELECT DISTINCT string_id FROM reviews WHERE action != 'flag' AND reviewer IN ({marks})", sorted(OWNER))]
    return {sid for sid in ids if (d := store.decision(sid)) is not None and d["reviewer"] in OWNER}


def store_scores(store, signal: str, values: dict[int, float]) -> None:
    """Write row-level (candidate 0) scores of one signal in a single transaction."""
    with store.db:
        store.db.executemany(
            "INSERT OR REPLACE INTO scores (string_id, candidate_id, signal, value) VALUES (?, 0, ?, ?)",
            [(rid, signal, float(v)) for rid, v in values.items() if v is not None])
