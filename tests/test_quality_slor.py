"""tools/quality_slor.py: SLOR of each shipped line under a causal LM, prefix tokens not scored."""

import importlib.util
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from sdvet import quality
from sdvet.db import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("quality_slor", ROOT / "tools" / "quality_slor.py")
slor = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(slor)


class FakeLM:
    """Characters are tokens; every next token has probability 1/2 except after "x" (1/8)."""
    n_vocab = 100

    def __init__(self):
        self.calls = []

    def tokenize(self, text, bos=False):
        return ([0] if bos else []) + [ord(c) % 100 for c in text]

    def next_logprobs(self, tokens):
        self.calls.append(tokens)
        return [math.log(1 / 8) if prev == ord("x") % 100 else math.log(1 / 2) for prev in tokens[:-1]]


def make_store(tmp_path):
    store = Store(tmp_path / "s.db")
    for key, en, et in [("A", "Hi, @!", "ab, @!"), ("B", "Box", "xb")]:
        store.upsert_string("Strings/UI", key, en, {}, grp="ui")
        store.add_candidate(store.row_id("Strings/UI", key), "claude-opus-5-5", "multi", et, [])
    return store


def test_line_logprobs_skip_the_prefix():
    lm = FakeLM()
    lps = slor.line_logprobs(lm, lm.tokenize("P", bos=True), lm.tokenize("xb"))
    assert lps == [pytest.approx(math.log(1 / 2)), pytest.approx(math.log(1 / 8))]


def test_run_scores_neutralised_text_and_reuses_cached_lm_sums(tmp_path):
    store = make_store(tmp_path)
    lm = FakeLM()
    out = quality.SignalFile(tmp_path / "slor.jsonl")
    values = slor.run(store, lm, out, prefix="P")
    a, b = store.row_id("Strings/UI", "A"), store.row_id("Strings/UI", "B")
    assert set(values) == {a, b}
    assert out.records[a]["neutral"] == "ab, Alex!"
    assert out.records[a]["tokens"] == len("ab, Alex!")
    assert len(lm.calls) == 2
    again = slor.run(store, lm, quality.SignalFile(tmp_path / "slor.jsonl"), prefix="P")
    assert again == pytest.approx(values)
    assert len(lm.calls) == 2


def test_too_long_lines_are_skipped(tmp_path):
    store = make_store(tmp_path)
    values = slor.run(store, FakeLM(), quality.SignalFile(tmp_path / "s.jsonl"), prefix="P", max_tokens=5)
    assert list(values) == [store.row_id("Strings/UI", "B")]


def test_progress_line_survives_a_clock_that_does_not_move(tmp_path, monkeypatch):
    # Windows' coarse clock can measure 0 s for a fast run (issue #40); the rows/s must not divide by it.
    monkeypatch.setattr(slor, "time", SimpleNamespace(time=lambda: 1000.0))
    lines = []
    slor.run(make_store(tmp_path), FakeLM(), quality.SignalFile(tmp_path / "s.jsonl"), prefix="P", log=lines.append)
    assert any("2/2 (" in line and "rows/s" in line for line in lines)
