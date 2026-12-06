import pytest

from sdvet.db import Store


def test_upsert_marks_changed_english_for_retranslation(tmp_path):
    store = Store(tmp_path / "t.db")
    store.upsert_string("Strings/UI", "Hello", en="Hello!", sources={"de": "Hallo!"})
    rid = store.row_id("Strings/UI", "Hello")
    store.add_candidate(rid, engine="tartunlp", source="eng", text="Tere!", problems=[])
    store.mark_done(rid)

    # Unchanged English: stays done, candidates kept.
    store.upsert_string("Strings/UI", "Hello", en="Hello!", sources={"de": "Hallo!"})
    assert store.status(rid) == "done"
    assert len(store.candidates(rid)) == 1

    # Game update changed the English: back to pending, old candidates dropped.
    store.upsert_string("Strings/UI", "Hello", en="Hello there!", sources={"de": "Hallo du!"})
    assert store.status(rid) == "pending"
    assert store.candidates(rid) == []


def test_candidates_keep_engine_source_and_problems(tmp_path):
    store = Store(tmp_path / "t.db")
    store.upsert_string("Characters/Dialogue/Abigail", "Mon", en="Hi, @.", sources={})
    rid = store.row_id("Characters/Dialogue/Abigail", "Mon")
    store.add_candidate(rid, engine="tartunlp", source="rus", text="Tere, @.", problems=["inflected:1"])
    (c,) = store.candidates(rid)
    assert (c["engine"], c["source"], c["problems"]) == ("tartunlp", "rus", ["inflected:1"])


def test_bulk_upsert_inserts_updates_and_keeps_unchanged_work(tmp_path):
    store = Store(tmp_path / "t.db")
    store.upsert_string("Strings/UI", "A", en="Apple", sources={})
    rid = store.row_id("Strings/UI", "A")
    store.add_candidate(rid, engine="tartunlp", source="eng", text="Õun", problems=[])
    store.upsert_string("Strings/UI", "B", en="Bee", sources={})
    rid_b = store.row_id("Strings/UI", "B")
    store.add_candidate(rid_b, engine="tartunlp", source="eng", text="Mesilane", problems=[])

    n = store.bulk_upsert([
        dict(asset="Strings/UI", key="A", en="Apple", sources={"de": "Apfel"}, grp="ui"),
        dict(asset="Strings/UI", key="B", en="Bees", sources={}, grp="ui"),
        dict(asset="Characters/Dialogue/Bob", key="Mon", en="Hi.", sources={}, speaker="Bob", grp="dialogue"),
    ])
    assert n == 3
    assert len(store.candidates(rid)) == 1  # unchanged English keeps its work
    assert store.row(rid)["sources"] == {"de": "Apfel"}
    assert store.row(rid)["grp"] == "ui"
    assert store.candidates(rid_b) == []  # changed English drops it
    assert store.row(store.row_id("Characters/Dialogue/Bob", "Mon"))["speaker"] == "Bob"


def test_review_records_reviewer_and_overrides_candidate(tmp_path):
    store = Store(tmp_path / "t.db")
    store.upsert_string("Strings/UI", "AGO_RandomSeed", en="Random Seed:", sources={})
    rid = store.row_id("Strings/UI", "AGO_RandomSeed")
    store.add_candidate(rid, engine="claude-opus-5-5", source="eng", text="Juhusarvu seeme:", problems=[])
    store.add_review(rid, "edit", "Juhuseeme:", needed_edit=True, reviewer="owner-feedback")
    assert store.final_text(rid) == "Juhuseeme:"
    assert store.row(rid)["reviews"][-1]["reviewer"] == "owner-feedback"


def test_old_database_gets_reviewer_column(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE reviews (id INTEGER PRIMARY KEY, string_id INTEGER NOT NULL, action TEXT NOT NULL,"
               " text TEXT, needed_edit INTEGER, naturalness INTEGER,"
               " created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
    db.commit()
    db.close()
    store = Store(path)
    assert "reviewer" in {r["name"] for r in store.db.execute("PRAGMA table_info(reviews)")}


def test_bulk_upsert_is_one_transaction(tmp_path):
    store = Store(tmp_path / "t.db")

    def gen():
        yield dict(asset="Strings/UI", key="A", en="Apple", sources={})
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        store.bulk_upsert(gen())
    assert store.db.execute("SELECT COUNT(*) FROM strings").fetchone()[0] == 0
