"""Calibration sample and report (sdvet.review.calibration, issue #12) over an invented database."""

import json
import shutil
import threading
import urllib.error
import urllib.request

import pytest

from sdvet.db import Store
from sdvet.review import calibration
from sdvet.review.api import REVIEWER, Review
from sdvet.review.server import make_server

ENGINE = "claude-opus-5-5"
GROUP_ASSETS = {"ui": "Strings/UI", "items": "Strings/Objects", "dialogue": "Characters/Dialogue/Zed",
                "events": "Data/Events/Glade", "mail": "Data/mail", "maps": "Strings/Locations", "other": "Strings/Misc"}
SIZES = {"ui": 90, "items": 70, "dialogue": 80, "events": 50, "mail": 8, "maps": 15, "other": 12}


def make_db(path):
    """Invented lines only: "Line <g> <n>" -> "Rida <g> <n>", every row with all signals."""
    store = Store(path)
    rows = [dict(asset=GROUP_ASSETS[g], key=f"k{n}", en=f"Line {g} {n}", sources={}, grp=g)
            for g, k in SIZES.items() for n in range(k)]
    rows.append(dict(asset="Strings/UI", key="copy", en="Line ui 0", sources={}, grp="ui"))  # identical to ui k0
    rows.append(dict(asset="Strings/UI", key="unscored", en="No score", sources={}, grp="ui"))
    rows.append(dict(asset="Strings/UI", key="unshipped", en="Not shipped", sources={}, grp="ui"))
    store.bulk_upsert(rows)
    cands, scores = [], []
    for i, r in enumerate(store.db.execute("SELECT id, en, key FROM strings ORDER BY id").fetchall()):
        sid = r["id"]
        if r["key"] == "unshipped":
            scores.append((sid, "confidence", 0.5))
            continue
        cands.append((sid, ENGINE, "eng", r["en"].replace("Line", "Rida")))
        if r["key"] == "unscored":
            continue
        x = (i * 37 % 100) / 100
        scores += [(sid, sig, v) for sig, v in {"confidence": x, "cometkiwi": 0.5 + x / 2, "backtrans_chrf": x,
                                                 "slor": 5 * x, "judge": 1 + 4 * x, "agreement": 1 - x}.items()]
    with store.db:  # one transaction: thousands of single commits are slow
        store.db.executemany("INSERT INTO candidates (string_id, engine, source, text) VALUES (?,?,?,?)", cands)
        store.db.executemany("INSERT INTO scores (string_id, signal, value) VALUES (?,?,?)", scores)
    proofread = store.row_id("Strings/UI", "k3")
    store.add_review(proofread, "edit", "Rida kolm", reviewer="owner-feedback")
    return store


@pytest.fixture
def store(tmp_path):
    return make_db(tmp_path / "strings.db")


def test_sample_is_stratified_seeded_and_stored(store, tmp_path):
    drawn = calibration.draw(store, size=140)
    assert len(drawn) == 140
    ids = [x["string_id"] for x in drawn]
    assert len(set(ids)) == 140
    groups = {x["grp"] for x in drawn}
    assert groups == set(SIZES)
    by = {g: sum(x["grp"] == g for x in drawn) for g in SIZES}
    assert by["mail"] == 8 and by["other"] == 12  # minimum per group (all of a small group)
    for g in ("ui", "dialogue"):  # every confidence bin of a big group is used
        assert {x["bin"] for x in drawn if x["grp"] == g} == set(range(calibration.BINS))
    names = {r["id"]: r["key"] for r in store.db.execute("SELECT id, key FROM strings")}
    assert not {"unscored", "unshipped"} & {names[i] for i in ids}
    assert not ({names[i] for i in ids if i in {store.row_id("Strings/UI", "k0"), store.row_id("Strings/UI", "copy")}}
                >= {"k0", "copy"})  # one copy of an identical line at most
    # same database, same seed -> same sample; another seed -> another sample
    shutil.copy(tmp_path / "strings.db", tmp_path / "other.db")
    assert [x["string_id"] for x in calibration.draw(Store(tmp_path / "other.db"), size=140)] == ids
    assert [x["string_id"] for x in calibration.draw(store, size=140, seed="x")] != ids
    # stored on first use; later changes to the table do not move it
    first = calibration.ensure(store, name="t", size=140)
    assert [x["string_id"] for x in first] == ids and [x["pos"] for x in first] == list(range(140))
    store.bulk_upsert([dict(asset="Strings/UI", key="late", en="A late line", sources={}, grp="ui")])
    store.set_score(ids[0], "confidence", 0.99)
    again = calibration.ensure(store, name="t", size=140)
    assert again == first
    assert again[0]["signals"]["confidence"] != 0.99  # signals as they were when drawn
    k3 = store.row_id("Strings/UI", "k3")
    assert all(x["proofread_before"] == (x["string_id"] == k3) for x in again)


def test_default_sample_size(store):
    sample = calibration.ensure(store)
    assert len(sample) == calibration.SIZE == 250
    assert {x["grp"] for x in sample} == set(SIZES)


def test_rating_saved_with_the_review(store):
    review = Review(store)
    sid = calibration.ensure(store)[0]["string_id"]
    before = store.db.execute("SELECT COUNT(*) FROM reviews WHERE string_id = ?", (sid,)).fetchone()[0]
    assert review.save({"id": sid, "action": "approve", "naturalness": 4}) == (200, {"ok": True, "warnings": []})
    status, _ = review.save({"id": sid, "action": "edit", "text": "Parem rida", "naturalness": 2})
    assert status == 200
    rows = store.db.execute("SELECT action, text, needed_edit, naturalness, reviewer FROM reviews WHERE string_id = ? "
                            "ORDER BY id", (sid,)).fetchall()
    assert len(rows) == before + 2  # history kept
    assert [tuple(r) for r in rows[-2:]] == [("accept", rows[-2]["text"], 0, 4, REVIEWER),
                                             ("edit", "Parem rida", 1, 2, REVIEWER)]
    assert calibration.ratings(store, [sid])[sid]["naturalness"] == 2
    assert review.row(sid)["rating"]["needed_edit"] == 1
    # bad ratings and flags with a rating store nothing
    for bad in ({"naturalness": 0}, {"naturalness": 6}, {"naturalness": "3"}, {"naturalness": True},
                {"naturalness": 3.5}):
        assert review.save({"id": sid, "action": "approve", **bad})[0] == 400
    assert review.save({"id": sid, "action": "flag", "naturalness": 3})[0] == 400
    assert review.save({"id": sid, "action": "edit", "text": "Rida {0}", "naturalness": 3})[0] == 422
    assert store.db.execute("SELECT COUNT(*) FROM reviews WHERE string_id = ?", (sid,)).fetchone()[0] == before + 2


def test_rate_mode_list_and_report_over_http(tmp_path):
    make_db(tmp_path / "strings.db").db.close()
    box, ready = {}, threading.Event()

    def run():
        box["server"] = make_server(tmp_path / "strings.db", port=0)
        ready.set()
        box["server"].serve_forever()

    threading.Thread(target=run, daemon=True).start()
    assert ready.wait(10)
    base = f"http://127.0.0.1:{box['server'].server_address[1]}"

    def call(path, body=None):
        req = urllib.request.Request(base + path, json.dumps(body).encode() if body else None,
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        _, page = call("/api/list?mode=rate&limit=500")
        assert page["total"] == 250 and len(page["rows"]) == 250
        assert [r["pos"] for r in page["rows"]] == list(range(250))
        assert all(r["rating"] is None for r in page["rows"])
        rows = page["rows"]
        # rate 40 lines: low-confidence ones (bin 0/1) edited and unnatural, the others approved and natural
        sample = {x["string_id"]: x for x in calibration.ensure(Store(tmp_path / "strings.db"))}
        for r in rows[:40]:
            low = sample[r["id"]]["signals"]["confidence"] < 0.4
            body = ({"action": "edit", "text": r["et"] + " parem", "naturalness": 2} if low
                    else {"action": "approve", "naturalness": 5})
            assert call("/api/review", {"id": r["id"], **body})[0] == 200
        _, page = call("/api/list?mode=rate&group=ui&limit=500")
        assert page["total"] == sum(x["grp"] == "ui" for x in sample.values())
        assert all(r["group"] == "ui" for r in page["rows"])
        _, rep = call("/api/calibration")
        assert rep["size"] == 250 and rep["rated"] == 40
        assert rep["naturalness"]["2"] + rep["naturalness"]["5"] == 40 == rep["edited"] + rep["naturalness"]["5"]
        assert sum(g["rated"] for g in rep["groups"]) == 40
        sig = {s["signal"]: s for s in rep["signals"]}
        assert sig["confidence"]["auc_edit"] == 1.0 and sig["confidence"]["spearman"] > 0.8
        assert sig["agreement"]["auc_edit"] == 0.0  # this invented signal runs the other way
        assert sig["confidence"]["by_edit"]["1"] < sig["confidence"]["by_edit"]["0"]
        assert sig["confidence"]["quartiles"][0]["edit_rate"] == 1.0
        assert sig["confidence"]["quartiles"][-1]["edit_rate"] == 0.0
        assert sum(q["n"] for q in sig["confidence"]["quartiles"]) == 40
        _, page = call("/api/list?mode=rate&limit=3")
        assert page["rows"][0]["rating"]["naturalness"] in (2, 5)
    finally:
        box["server"].shutdown()
        box["server"].server_close()


def test_statistics():
    assert calibration.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1)
    assert calibration.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1)
    assert calibration.spearman([1, 1, 1], [1, 2, 3]) is None
    assert calibration.spearman([1, 2], [1, 2]) is None
    assert calibration.auc_low_first([0.1, 0.2], [0.8, 0.9]) == 1.0
    assert calibration.auc_low_first([0.5], [0.5]) == 0.5
    assert calibration.auc_low_first([0.1, 0.9], [0.5]) == 0.5
    assert calibration.auc_low_first([], [0.5]) is None
    assert calibration._allocate({"a": 5, "b": 100, "c": 300}, 100) == {"a": 5, "b": 32, "c": 63}
    assert calibration._allocate({g: 100 for g in "abcdefg"}, 70) == {g: 10 for g in "abcdefg"}
    assert sum(calibration._allocate({"a": 3, "b": 10}, 50).values()) == 13
