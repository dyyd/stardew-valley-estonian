"""tools/quality_judge.py: G-Eval naturalness, expected value over the score-token probabilities."""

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
_spec = importlib.util.spec_from_file_location("quality_judge", ROOT / "tools" / "quality_judge.py")
judge = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(judge)


def test_expected_score_renormalises_over_the_digits():
    top = {"4": math.log(0.6), "5": math.log(0.2), " 4": math.log(0.1), "x": math.log(0.1)}
    assert judge.expected_score(top) == pytest.approx((4 * 0.7 + 5 * 0.2) / 0.9)
    assert judge.expected_score({"x": 0.0}) is None


def test_messages_hold_the_examples_and_the_neutralised_pair():
    msgs = judge.messages("Hello, @!", "Tere, @!")
    assert msgs[0]["role"] == "system"
    assert msgs[-1]["content"].endswith("Eesti: Tere, Alex!")
    assert sum(m["role"] == "assistant" for m in msgs) == len(judge.EXAMPLES)


def test_run_scores_and_caches(tmp_path):
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/UI", "A", "Hello there, friend.", {}, grp="ui")
    rid = store.row_id("Strings/UI", "A")
    store.add_candidate(rid, "claude-opus-5-5", "multi", "Tere, sõber.", [])
    calls = []

    def ask(msgs):
        calls.append(msgs)
        return {"5": 0.0}

    out = quality.SignalFile(tmp_path / "j.jsonl")
    assert judge.run(store, ask, out) == {rid: 5.0}
    assert judge.run(store, ask, quality.SignalFile(tmp_path / "j.jsonl")) == {rid: 5.0}
    assert len(calls) == 1


def test_progress_line_survives_a_clock_that_does_not_move(tmp_path, monkeypatch):
    # Windows' coarse clock can measure 0 s for a fast run (issue #40); the rows/s must not divide by it.
    monkeypatch.setattr(judge, "time", SimpleNamespace(time=lambda: 1000.0))
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/UI", "A", "Hello there, friend.", {}, grp="ui")
    store.add_candidate(store.row_id("Strings/UI", "A"), "claude-opus-5-5", "multi", "Tere, sõber.", [])
    lines = []
    judge.run(store, lambda msgs: {"5": 0.0}, quality.SignalFile(tmp_path / "j.jsonl"), log=lines.append)
    assert any("1/1 (" in line and "rows/s" in line for line in lines)
