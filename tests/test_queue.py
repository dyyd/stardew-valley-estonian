from sdvet.db import Store


def seed(tmp_path):
    s = Store(tmp_path / "q.db")
    rows = {
        # key: (grp, confidence, problems)
        "ui_ok": ("ui", 0.9, []),
        "ui_bad": ("ui", 0.3, []),
        "mail_bad": ("mail", 0.3, []),
        "dlg_broken": ("dialogue", 0.95, ["missing:1"]),
    }
    for key, (grp, conf, problems) in rows.items():
        s.upsert_string("A", key, en=key, sources={}, grp=grp)
        rid = s.row_id("A", key)
        s.add_candidate(rid, engine="tartunlp", source="eng", text="et " + key, problems=problems)
        s.set_score(rid, "confidence", conf)
    return s


def test_queue_puts_hard_check_failures_first_then_risk_times_visibility(tmp_path):
    s = seed(tmp_path)
    keys = [r["key"] for r in s.queue(limit=10)]
    # broken line first; low-confidence UI (seen constantly) before low-confidence mail.
    assert keys == ["dlg_broken", "ui_bad", "mail_bad", "ui_ok"]


def test_reviewed_rows_leave_the_queue(tmp_path):
    s = seed(tmp_path)
    rid = s.row_id("A", "ui_bad")
    s.add_review(rid, action="edit", text="parandatud", needed_edit=True, naturalness=4)
    assert "ui_bad" not in [r["key"] for r in s.queue(limit=10)]
    assert s.status(rid) == "reviewed"
    assert s.final_text(rid) == "parandatud"


def test_row_detail_has_sources_candidates_and_scores(tmp_path):
    s = Store(tmp_path / "d.db")
    s.upsert_string("Strings/UI", "k", en="Hi, @!", sources={"de": "Hallo, @!"}, grp="ui")
    rid = s.row_id("Strings/UI", "k")
    cid = s.add_candidate(rid, engine="tartunlp", source="ger", text="Tere, @!", problems=[])
    s.set_score(rid, "cometkiwi", 0.81, candidate_id=cid)
    d = s.row(rid)
    assert d["sources"] == {"de": "Hallo, @!"}
    assert d["candidates"][0]["scores"] == {"cometkiwi": 0.81}
    assert d["candidates"][0]["id"] == cid
