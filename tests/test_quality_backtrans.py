"""tools/quality_backtrans.py: TartuNLP et->en back-translation, chrF against the English with codes neutralised."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

from sdvet import quality
from sdvet.db import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("quality_backtrans", ROOT / "tools" / "quality_backtrans.py")
bt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bt)

BACK = {'Tere, <x id="1"/>!<x id="2"/>': 'Hello, <x id="1"/>!<x id="2"/>',
        "Head aega.": "So long, my friend."}


def make_store(tmp_path):
    store = Store(tmp_path / "s.db")
    for key, en, et in [("A", "Hello, @!$h", "Tere, @!$h"), ("B", "Goodbye.", "Head aega.")]:
        store.upsert_string("Strings/UI", key, en, {}, grp="ui")
        store.add_candidate(store.row_id("Strings/UI", key), "claude-opus-5-5", "multi", et, [])
    return store


def test_back_translation_is_scored_with_codes_neutralised_and_cached(tmp_path):
    store = make_store(tmp_path)
    calls = []

    def translate(texts):
        calls.append(list(texts))
        return [BACK[t] for t in texts]

    out = quality.SignalFile(tmp_path / "bt.jsonl")
    values = bt.run(store, translate, out, batch=1, workers=2)
    calls.clear()
    assert bt.run(store, translate, out, batch=8) == values
    assert calls == []
    calls.append("first run")
    a, b = store.row_id("Strings/UI", "A"), store.row_id("Strings/UI", "B")
    assert values[a] == 1.0
    assert values[b] < 0.5
    assert out.records[a]["back"] == "Hello, Alex!"
    assert len(calls) == 1
    assert bt.run(store, translate, quality.SignalFile(tmp_path / "bt.jsonl")) == values
    assert len(calls) == 1


def test_robust_splits_a_failing_batch_and_retries_single_lines(monkeypatch):
    monkeypatch.setattr(bt.time, "sleep", lambda s: None)
    calls, flaky = [], {"c": 2}

    def translate(texts):
        calls.append(list(texts))
        if len(texts) > 2:
            raise RuntimeError("408")
        if "c" in texts and flaky["c"]:
            flaky["c"] -= 1
            raise RuntimeError("408")
        return [t.upper() for t in texts]

    assert bt.robust(translate)(["a", "b", "c", "d"]) == ["A", "B", "C", "D"]
    assert calls[0] == ["a", "b", "c", "d"] and ["a", "b"] in calls and calls.count(["c"]) == 2


def test_robust_gives_up_on_a_line_that_keeps_failing(monkeypatch):
    monkeypatch.setattr(bt.time, "sleep", lambda s: None)

    def translate(texts):
        raise RuntimeError("down")

    import pytest

    with pytest.raises(RuntimeError):
        bt.robust(translate, retries=2)(["a"])


def test_main_stores_the_signal(tmp_path, monkeypatch):
    store = make_store(tmp_path)
    store.db.close()
    monkeypatch.setattr(bt, "make_translator", lambda url: lambda texts: [BACK[t] for t in texts])
    bt.main(["--db", str(tmp_path / "s.db"), "--out", str(tmp_path / "bt.jsonl"), "--no-backup"])
    store = Store(tmp_path / "s.db")
    assert store.row(store.row_id("Strings/UI", "A"))["scores"]["backtrans_chrf"] == 1.0


def test_progress_line_survives_a_clock_that_does_not_move(tmp_path, monkeypatch):
    # Windows' coarse clock can measure 0 s for a fast run (issue #40); the rows/s must not divide by it.
    monkeypatch.setattr(bt, "time", SimpleNamespace(time=lambda: 1000.0))
    lines = []
    bt.run(make_store(tmp_path), lambda texts: [BACK[t] for t in texts], quality.SignalFile(tmp_path / "bt.jsonl"),
           log=lines.append)
    assert any("2/2 (" in line and "rows/s" in line for line in lines)
