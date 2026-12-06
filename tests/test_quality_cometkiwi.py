"""tools/quality_cometkiwi.py: CometKiwi QE on English -> shipped Estonian, codes neutralised in both."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

from sdvet import quality
from sdvet.db import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("quality_cometkiwi", ROOT / "tools" / "quality_cometkiwi.py")
ck = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ck)


def test_pairs_are_neutralised_the_same_way_and_cached(tmp_path):
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/UI", "A", "Hello, @!$h", {}, grp="ui")
    rid = store.row_id("Strings/UI", "A")
    store.add_candidate(rid, "claude-opus-5-5", "multi", "Tere, @!$h", [])
    seen = []

    def predict(pairs):
        seen.extend(pairs)
        return [0.8 for _ in pairs]

    out = quality.SignalFile(tmp_path / "ck.jsonl")
    assert ck.run(store, predict, out) == {rid: 0.8}
    assert seen == [{"src": "Hello, Alex!", "mt": "Tere, Alex!"}]
    assert ck.run(store, predict, quality.SignalFile(tmp_path / "ck.jsonl")) == {rid: 0.8}
    assert len(seen) == 1


def test_progress_line_survives_a_clock_that_does_not_move(tmp_path, monkeypatch):
    # Windows' coarse clock can measure 0 s for a fast run (issue #40); the rows/s must not divide by it.
    monkeypatch.setattr(ck, "time", SimpleNamespace(time=lambda: 1000.0))
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/UI", "A", "Hello, @!$h", {}, grp="ui")
    store.add_candidate(store.row_id("Strings/UI", "A"), "claude-opus-5-5", "multi", "Tere, @!$h", [])
    lines = []
    ck.run(store, lambda pairs: [0.8 for _ in pairs], quality.SignalFile(tmp_path / "ck.jsonl"), log=lines.append)
    assert any("1/1 (" in line and "rows/s" in line for line in lines)
