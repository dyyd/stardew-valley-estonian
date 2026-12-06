"""tools/quality_queue.py: the signals become the row confidence the review queue sorts by, plus a report."""

import importlib.util
import sys
from pathlib import Path

import pytest

from sdvet import quality
from sdvet.db import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("quality_queue", ROOT / "tools" / "quality_queue.py")
qq = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(qq)

ROWS = [("A", "The farmer walked to town today.", "Talunik kõndis täna linna.", 0.9, 2.0),
        ("B", "The farmer walked to town today.", "Põllumees jalutas täna linnani ära.", 0.2, -1.0),
        ("C", "Yes", "Jah", 0.1, 0.5)]


def make_store(tmp_path):
    store = Store(tmp_path / "s.db")
    for key, en, et, bt, sl in ROWS:
        store.upsert_string("Strings/UI", key, en, {}, grp="ui")
        rid = store.row_id("Strings/UI", key)
        store.add_candidate(rid, "claude-opus-5-5", "multi", et, [])
        quality.store_scores(store, "backtrans_chrf", {rid: bt})
        quality.store_scores(store, "slor", {rid: sl})
    return store


def test_confidence_is_stored_and_orders_the_queue(tmp_path):
    store = make_store(tmp_path)
    conf = qq.compute(store)
    qq.store(store, conf)
    a, b, c = (store.row_id("Strings/UI", k) for k in "ABC")
    assert conf[a] > conf[b]
    assert store.row(a)["scores"]["confidence"] == pytest.approx(conf[a])
    assert [r["id"] for r in store.queue()][0] in (b, c)
    assert qq.compute(store) == conf


def test_report_lists_the_worst_rows_and_the_owner_check(tmp_path):
    store = make_store(tmp_path)
    b = store.row_id("Strings/UI", "B")
    store.add_review(b, "edit", "Talunik läks täna linna.", needed_edit=True, reviewer="owner-feedback")
    quality.store_scores(store, "backtrans_chrf", {b: 0.95})
    text = qq.report(store, qq.compute(store), tmp_path)
    assert "## backtrans_chrf" in text and "## slor" in text
    assert "Owner's proofread rows" in text
    assert f"| {store.row_id('Strings/UI', 'C')} |" in text
