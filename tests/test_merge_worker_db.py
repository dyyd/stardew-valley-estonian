"""sdvet.merge / tools/merge_worker_db.py: take a GPU worker's new drafts into the master DB (made-up strings)."""

import gzip
import importlib.util
import shutil
from pathlib import Path

import pytest

from sdvet.db import Store
from sdvet.merge import merge

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("merge_worker_db", ROOT / "tools" / "merge_worker_db.py")
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

ENGINES = ("tartunlp", "translategemma")


def seed(path):
    s = Store(path)
    s.upsert_string("Strings/UI", "box", en="Blue box", sources={"de": "Blaue Kiste"}, grp="ui")
    s.upsert_string("Characters/Dialogue/Pam", "Mon", en="Hi, @.", sources={}, grp="dialogue")
    s.upsert_string("Data/mail", "m1", en="Dear @.", sources={}, grp="mail")
    box = s.row_id("Strings/UI", "box")
    s.add_candidate(box, "tartunlp", "eng", "Sinine kast", [])
    s.add_candidate(box, "claude-opus-5-5", "multi", "Sinine kast", [])
    for rid in (s.row_id("Characters/Dialogue/Pam", "Mon"), s.row_id("Data/mail", "m1")):
        s.add_candidate(rid, "claude-opus-5-5", "multi", "Tere, @.", [])
    return s


@pytest.fixture
def dbs(tmp_path):
    master = seed(tmp_path / "master.db")
    master.add_review(master.row_id("Strings/UI", "box"), "edit", "Sinine kastike", reviewer="owner-review")
    master.db.close()
    shutil.copy(tmp_path / "master.db", tmp_path / "worker.db")
    w = Store(tmp_path / "worker.db")
    mon, m1 = w.row_id("Characters/Dialogue/Pam", "Mon"), w.row_id("Data/mail", "m1")
    w.add_candidate(mon, "tartunlp", "eng", "Tere, @.", [])
    w.add_candidate(mon, "tartunlp", "rus", "Tervist, @.", [])
    gem = w.add_candidate(mon, "translategemma", "eng", "Tere, [Nimi].", ["missing:1", "codes_differ"])
    w.add_candidate(m1, "translategemma", "eng", "Kallis @.", [])
    w.add_candidate(m1, "tartunlp", "eng", "Kallis @.", [])
    w.set_score(mon, "slor", 1.5, candidate_id=gem)  # a per-draft score travels with its draft
    w.set_score(mon, "agreement", 0.1, candidate_id=gem)  # agreement is recomputed on the master
    w.set_score(mon, "cometkiwi", 0.9)  # a row-level score of the shipped text: stays on the worker
    w.add_review(mon, "edit", "Tööline", reviewer="owner-review")  # reviews never travel
    w.db.close()
    return tmp_path / "worker.db", tmp_path / "master.db"


def cands(store, asset, key):
    return {(c["engine"], c["source"]): c for c in store.candidates(store.row_id(asset, key))}


def test_merge_copies_new_drafts_and_rescores_agreement(dbs):
    worker, master = dbs
    r = merge(worker, master, ENGINES)
    assert r.added == {("tartunlp", "dialogue"): 2, ("translategemma", "dialogue"): 1,
                       ("translategemma", "mail"): 1, ("tartunlp", "mail"): 1}
    m = Store(master)
    mon = cands(m, "Characters/Dialogue/Pam", "Mon")
    assert set(mon) == {("claude-opus-5-5", "multi"), ("tartunlp", "eng"), ("tartunlp", "rus"),
                        ("translategemma", "eng")}
    assert mon["translategemma", "eng"]["problems"] == ["missing:1", "codes_differ"]
    sid = m.row_id("Characters/Dialogue/Pam", "Mon")
    row = m.row(sid)
    gem = next(c for c in row["candidates"] if c["engine"] == "translategemma")
    assert gem["scores"] == {"slor": 1.5}  # broken Gemma draft: copied, but outside the agreement
    assert 0 < row["scores"]["agreement"] < 1 and "cometkiwi" not in row["scores"]
    assert [x["reviewer"] for x in row["reviews"]] == []
    assert m.status(sid) == "pending"
    assert "agreement" in m.row(m.row_id("Data/mail", "m1"))["scores"]
    # the owner's review on the master is untouched
    assert m.final_text(m.row_id("Strings/UI", "box")) == "Sinine kastike"


def test_second_run_adds_nothing(dbs):
    worker, master = dbs
    merge(worker, master, ENGINES)
    before = Store(master).db.execute("SELECT * FROM scores ORDER BY 1, 2, 3").fetchall()
    r = merge(worker, master, ENGINES)
    assert r.added == {} and r.affected == set()
    assert sum(r.identical.values()) == 6  # box/tartunlp/eng was there before; 5 merged last time
    assert Store(master).db.execute("SELECT * FROM scores ORDER BY 1, 2, 3").fetchall() == before


def test_dry_run_writes_nothing(dbs):
    worker, master = dbs
    r = merge(worker, master, ENGINES, dry_run=True)
    assert sum(r.added.values()) == 5
    m = Store(master)
    assert m.db.execute("SELECT count(*) FROM candidates").fetchone()[0] == 4
    assert m.db.execute("SELECT count(*) FROM scores").fetchone()[0] == 0


def test_only_the_named_engines_are_taken(dbs):
    worker, master = dbs
    r = merge(worker, master, ["tartunlp"])
    assert set(e for e, _ in r.added) == {"tartunlp"}
    assert ("translategemma", "eng") not in cands(Store(master), "Data/mail", "m1")


def test_different_text_keeps_the_master_unless_replace(dbs):
    worker, master = dbs
    w = Store(worker)
    box = w.row_id("Strings/UI", "box")
    w.db.execute("UPDATE candidates SET text='Sinine karp' WHERE string_id=? AND engine='tartunlp'", (box,))
    w.db.commit()
    m = Store(master)
    old = cands(m, "Strings/UI", "box")["tartunlp", "eng"]
    m.set_score(box, "slor", 0.3, candidate_id=old["id"])
    r = merge(worker, master, ENGINES)
    assert r.kept == {("tartunlp", "ui"): 1}
    assert cands(Store(master), "Strings/UI", "box")["tartunlp", "eng"]["text"] == "Sinine kast"
    r = merge(worker, master, ENGINES, replace=True)
    assert r.replaced == {("tartunlp", "ui"): 1}
    m = Store(master)
    new = cands(m, "Strings/UI", "box")["tartunlp", "eng"]
    assert new["text"] == "Sinine karp"
    assert m.db.execute("SELECT count(*) FROM scores WHERE candidate_id=?", (old["id"],)).fetchone()[0] == 0
    assert m.final_text(box) == "Sinine kastike"


def test_rows_that_are_not_the_same_string_are_skipped(dbs):
    worker, master = dbs
    w = Store(worker)
    w.db.execute("UPDATE strings SET en='Dear friend @.' WHERE key='m1'")  # the worker's English differs
    w.db.execute("UPDATE strings SET key='Tue' WHERE key='Mon'")  # the id points at another line
    w.db.commit()
    r = merge(worker, master, ENGINES)
    assert r.added == {}
    assert r.mismatched == {("tartunlp", "dialogue"): 2, ("translategemma", "dialogue"): 1,
                            ("translategemma", "mail"): 1, ("tartunlp", "mail"): 1}
    assert len(r.mismatched_rows) == 2


def test_rows_missing_on_the_master_are_skipped(dbs):
    worker, master = dbs
    w = Store(worker)
    w.upsert_string("Strings/UI", "new", en="New", sources={}, grp="ui")
    w.add_candidate(w.row_id("Strings/UI", "new"), "tartunlp", "eng", "Uus", [])
    r = merge(worker, master, ENGINES)
    assert r.mismatched.get(("tartunlp", "ui")) == 1


def test_cli_reads_a_gzipped_worker_db_and_prints_a_summary(dbs, capsys):
    worker, master = dbs
    gz = worker.with_name("worker.db.gz")
    with open(worker, "rb") as src, gzip.open(gz, "wb") as dst:
        shutil.copyfileobj(src, dst)
    cli.main(["--from", str(gz), "--into", str(master), "--engines", "tartunlp,translategemma", "--dry-run"])
    out = capsys.readouterr().out
    assert "dry run" in out and "tartunlp" in out and "dialogue" in out
    assert Store(master).db.execute("SELECT count(*) FROM candidates").fetchone()[0] == 4
    cli.main(["--from", str(gz), "--into", str(master), "--engines", "tartunlp,translategemma"])
    assert Store(master).db.execute("SELECT count(*) FROM candidates").fetchone()[0] == 9
    assert gz.exists()


def test_cli_rejects_an_unknown_engine(dbs):
    worker, master = dbs
    with pytest.raises(SystemExit):
        cli.main(["--from", str(worker), "--into", str(master), "--engines", "claude-opus-5-5"])
