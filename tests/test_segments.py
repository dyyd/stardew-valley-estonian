"""Recurring segments (sdvet.segments): grouping inside rows, images and text, decided phrases, near duplicates, the
canonical text applied through the owner-edit path, and the review tool's Consistency tab. Invented lines only."""

import json

import pytest

from sdvet import consistency
from sdvet import segments as s
from sdvet.build import ENGINE
from sdvet.db import IMAGE_GROUP, IMAGE_REVIEWER, Store

# An invented tagline and its decided Estonian (the real ones live in data/phrases.json).
TAGLINE = {"id": "mega-tagline", "en": "Grow with us. Prosper.", "et": "Kasva. Õitse.", "decided": "owner test",
           "images": []}


def row(i, asset, key, en, grp="items"):
    return {"id": i, "asset": asset, "key": key, "en": en, "grp": grp}


def check(items, **kw):
    """items: (asset, key, grp, en, et)."""
    pairs = [(row(i, a, k, en, g), et) for i, (a, k, g, en, et) in enumerate(items, 1)]
    return s.check(pairs, **{"phrases": [], "glossary": [], "accepted": [], **kw})


def by_en(rep):
    return {g.en: g for g in rep.groups}


# --- splitting ---------------------------------------------------------------------------------------------------


def test_segments_pair_parts_and_sentences():
    en = "Hello there.#$b#Nice weather. Go fish!"
    et = "Tere.#$b#Ilus ilm. Mine kalale!"
    got = s.paired(en, et)
    assert ("Hello there.", "Tere.", "part") == (got[0][0], got[0][1], got[0][3])
    assert ("Nice weather. Go fish!", "Ilus ilm. Mine kalale!") == got[1][:2]
    assert [(g[0], g[1]) for g in got if g[3] == "sentence"] == [("Nice weather.", "Ilus ilm."),
                                                                 ("Go fish!", "Mine kalale!")]


def test_segments_are_never_guessed():
    # the Estonian lost a separator: parts are not paired
    assert all(g[1] is None for g in s.paired("A b c.#$b#D e f.", "A b c. D e f."))
    # different sentence counts: the part is paired, its sentences are not
    got = s.paired("One two. Three four.#Five six.", "Üks kaks, kolm neli.#Viis kuus.")
    assert got[0][1] == "Üks kaks, kolm neli." and all(g[1] is None for g in got if g[3] == "sentence")
    # gender switch ^ inside ${...}$ is no separator; a bare ^ is
    assert len(s.parts("Hi ${lad^lass}$, come.")[1]) == 0 and s.parts("Hi lad.^Hi lass.")[1] == ["^"]
    # an abbreviation does not end a sentence
    assert len(s.sentences("Ask Dr. Bloom. Now.", 0, 19)) == 2


def test_keys_ignore_case_punctuation_and_portraits_but_keep_inserts():
    assert s.en_key("Consumed on use!$h") == s.en_key("consumed on use.") == "consumed on use"
    assert s.en_key("Hello, @.") != s.en_key("Hello, %spouse.")
    assert s.vkey("KASVA / Õitse.") == s.vkey("Kasva õitse")
    assert s.same_form("stardewvalley", "stardewvalleyst") and not s.same_form("liituõitse", "liitumeiegaõitse")


# --- grouping ----------------------------------------------------------------------------------------------------


def test_the_same_tooltip_sentence_in_different_tooltips():
    rep = check([
        ("Strings/Objects", "A_Description", "items", "Warps you home. Vanishes after one use.",
         "Viib koju. Kaob pärast kasutamist."),
        ("Strings/Objects", "B_Description", "items", "Warps you to the beach. Vanishes after one use.",
         "Viib randa. Kaob pärast kasutamist."),
        ("Strings/Objects", "C_Description", "items", "Makes it rain. Vanishes after one use.",
         "Toob vihma. Kulub ühe korraga ära."),
    ])
    g = by_en(rep)["Vanishes after one use."]
    assert g.category == "items" and not g.explained
    assert [(v["text"], v["count"]) for v in g.variants()] == [("Kaob pärast kasutamist.", 2),
                                                              ("Kulub ühe korraga ära.", 1)]
    assert g in rep.problems()


def test_whole_identical_rows_are_left_to_the_identical_check():
    rep = check([("Strings/UI", "a", "ui", "Cancel this order", "Tühista tellimus"),
                 ("Strings/UI", "b", "ui", "Cancel this order", "Loobu tellimusest")])
    assert rep.groups == []


def test_speech_varies_by_context_and_is_only_listed():
    rep = check([
        ("Characters/Dialogue/Zed", "Mon", "dialogue", "Hi!#$b#That was really great!$h", "Tere!#$b#See oli vinge!$h"),
        ("Characters/Dialogue/Yara", "Tue", "dialogue", "Oh.#$e#That was really great!", "Oh.#$e#See oli suurepärane!"),
    ])
    (g,) = rep.groups
    assert g.category == "dialogue" and g not in rep.problems() and g in rep.dialogue()


def test_slogan_embedded_in_a_dialogue_line_against_the_decided_phrase():
    rep = check([
        ("Strings/1_6_Strings", "Terms", "ui", "Terms apply.^^--Grow with us. Prosper.--",
         "Tingimused kehtivad.^^--Kasva meiega. Õitse.--"),
        ("Characters/Dialogue/Zed", "Wed", "dialogue", "Welcome to MegaMart! Grow with us. Prosper.",
         "Tere tulemast MegaMarti! Kasva meiega. Õitse."),
    ], phrases=[TAGLINE])
    g = by_en(rep)["Grow with us. Prosper."]
    assert g.expected == "Kasva. Õitse." and g.expected_from == "phrases.json mega-tagline"
    levels = {m.id: m.level for m in g.members}
    assert levels == {1: "part", 2: "contains"}  # the slogan inside the longer dialogue line is found
    assert {m.id for m in g.deviants()} == {1, 2}
    assert g.category == "ui" and g in rep.problems()


def image_row(i, key, en, et, status="approved"):
    return (row(i, key.split("@")[0], key, en, IMAGE_GROUP), et), status


def test_image_against_text_and_images_against_each_other():
    text = [(row(1, "Strings/UI", "Join", "Grow with us. Prosper.", "ui"), "Kasva. Õitse."),
            (row(2, "Strings/UI", "Join2", "Grow with us. Prosper. Today!", "ui"), "Kasva meiega. Õitse. Täna!"),
            (row(3, "Strings/Notes", "N1", "Grow with us. Prosper.", "other"), "Kasva meiega. Õitse.")]
    imgs = [image_row(10, "Maps/town@1,2,3,4", "Grow with us. Prosper.", "Kasva. / Õitse."),
            image_row(11, "Maps/hall@1,2,3,4", "MegaMart / Grow with us. Prosper.", "Kasva meiega. / Õitse."),
            image_row(12, "Maps/box@1,2,3,4", "MegaMart / Grow with us. Prosper. / open", "lahti")]
    rep = s.check(text + [p for p, _ in imgs], phrases=[], glossary=[], accepted=[],
                  image_status={p[0]["id"]: st for p, st in imgs})
    g = by_en(rep)["Grow with us. Prosper."]
    assert {m.id: m.vkey for m in g.members if m.image} == {10: "kasvaõitse", 11: "kasvameiegaõitse", 12: None}
    assert {m.id: m.level for m in g.members if not m.image} == {1: "part", 2: "contains", 3: "part"}
    # the image that shows something else there (12) is listed, never a deviant
    assert {m.id for m in g.deviants()} == {1, 2, 3, 10, 11} and g.category == "image"
    # with an open change request on the differing image, the group waits for the image
    # decided: only the long form differs; with an open change request on the image the group waits for it
    decided = [{**TAGLINE, "en": "Grow with us. Prosper."}]
    rep = s.check(text[:1] + [p for p, _ in imgs], phrases=decided, glossary=[], accepted=[],
                  image_requests={"Maps/hall@1,2,3,4"})
    g = by_en(rep)["Grow with us. Prosper."]
    assert {m.id for m in g.deviants()} == {11, 12} and not g.explained  # 12 lacks the decided text: ask it too
    rep = s.check(text[:1] + [p for p, _ in imgs], phrases=decided, glossary=[], accepted=[],
                  image_requests={"Maps/hall@1,2,3,4", "Maps/box@1,2,3,4"})
    assert by_en(rep)["Grow with us. Prosper."].explained == "image change requested (Images tab)"


def test_a_decided_phrase_flags_an_image_with_other_english():
    phrase = {"id": "fish", "en": "Press to reel in", "also_en": ["Click to reel in"], "et": "Vajuta: keri sisse",
              "images": [{"region": "Sprites/mouse@1,1,1,1", "open": "change requested"}]}
    pairs = [(row(1, "Sprites/touch", "Sprites/touch@1,1,1,1", "Press to reel in / Let go to rest", IMAGE_GROUP),
              "Vajuta: / keri sisse / Lase lahti: / puhka"),
             (row(2, "Sprites/mouse", "Sprites/mouse@1,1,1,1", "Click to reel in / Let go to rest", IMAGE_GROUP),
              "Klõpsa: / keri sisse / Lase lahti: / puhka")]
    rep = s.check(pairs, phrases=[{**phrase, "images": []}], glossary=[], accepted=[])
    g = by_en(rep)["Click to reel in"]
    assert [m.id for m in g.deviants()] == [2] and not g.explained
    assert "Press to reel in" not in by_en(rep)  # the touch copy already has it
    # a known difference marked open in phrases.json is explained
    rep = s.check(pairs, phrases=[phrase], glossary=[], accepted=[])
    assert by_en(rep)["Click to reel in"].explained.startswith("open in data/phrases.json")
    # and the near-duplicate pass sees the two images
    near = s.check(pairs, phrases=[], glossary=[], accepted=[], near=True).near
    assert [(n.kind, {n.a.id, n.b.id}) for n in near] == [("image", {1, 2})]


def test_tooltips_that_differ_only_in_a_number_are_near_duplicates():
    rep = check([
        ("Strings/Objects", "S1", "items", "Waters the 4 tiles next to it every morning.",
         "Kastab igal hommikul 4 kõrvalolevat ruutu."),
        ("Strings/Objects", "S2", "items", "Waters the 8 tiles next to it every morning.",
         "Igal hommikul saavad vett 8 naaberruutu."),
        ("Strings/Objects", "S3", "items", "Waters the 24 tiles next to it every morning.",
         "Kastab igal hommikul 24 kõrvalolevat ruutu."),
    ], near=True)
    assert rep.groups == []  # different English: not one group
    pairs = sorted(tuple(sorted((n.a.key, n.b.key))) for n in rep.near if n.kind == "numbers")
    assert pairs == [("S1", "S2"), ("S2", "S3")]


def test_accepted_groups_and_phrase_candidates():
    items = [("Strings/Objects", f"K{i}", "items", f"Thing {i}. Smells of the sea.", et)
             for i, et in enumerate(["Asi. Lõhnab mere järele.", "Asi. Lõhnab mere järele.", "Asi. Mereõhuline."])]
    rep = check(items)
    g = by_en(rep)["Smells of the sea."]
    assert not g.explained
    ok = [{"segment": "Smells of the sea.", "rows": [m.place for m in g.members], "reason": "poetic"}]
    assert by_en(check(items, accepted=ok))["Smells of the sea."].explained.endswith("poetic")
    cand = {c["en"]: c for c in rep.candidates}
    assert cand["Smells of the sea."]["rows"] == 3 and not cand["Smells of the sea."]["consistent"]


# --- applying a canonical text through the owner-edit path -------------------------------------------------------


def make_store(tmp_path, rows, images=()):
    store = Store(tmp_path / "s.db")
    for asset, key, grp, en, et in rows:
        store.upsert_string(asset, key, en, {}, grp=grp)
        store.add_candidate(store.row_id(asset, key), ENGINE, "eng", et, [])
    for key, en, et in images:
        store.upsert_string(key.split("@")[0], key, en, {}, grp=IMAGE_GROUP)
        sid = store.row_id(key.split("@")[0], key)
        store.add_review(sid, "edit", et, reviewer=IMAGE_REVIEWER)
        store.db.execute("INSERT INTO image_texts (string_id, status, regions) VALUES (?, 'approved', ?)",
                         (sid, json.dumps([key])))
    store.db.commit()
    return store


TERMS = ("Strings/1_6_Strings", "Terms", "ui", "Terms apply.^^   --Grow with us. Prosper.--",
         "Tingimused kehtivad.^^   --Kasva meiega. Õitse.--")


def test_splice_keeps_the_rows_own_edge_punctuation():
    et = TERMS[4]
    span = (et.index("--"), len(et))
    assert s.splice(et, span, "Kasva. Õitse.") == "Tingimused kehtivad.^^   --Kasva. Õitse.--"
    assert s.splice("Ütle: {0} kasva!", (6, 16), "{0} kasvab.", "{0} grows!", "{0} grows!") == "Ütle: {0} kasvab!"


def test_apply_phrase_edits_text_as_owner_decision_and_asks_images(tmp_path):
    store = make_store(tmp_path, [TERMS], images=[("Maps/hall@1,2,3,4", "Grow with us. Prosper.",
                                                    "Kasva meiega. / Õitse."),
                                                   ("Maps/town@1,2,3,4", "Grow with us. Prosper.", "Kasva. / Õitse.")])
    rep = s.check_store(store, phrases=[TAGLINE], glossary=[], accepted=[])
    g = by_en(rep)["Grow with us. Prosper."]
    plan, errors, applied = s.apply_canonical(store, g, "Kasva. Õitse.", "owner-decision", why="Owner decision")
    assert not errors and len(applied["edited"]) == 1 and len(applied["image_requests"]) == 1
    sid = store.row_id("Strings/1_6_Strings", "Terms")
    d = store.decision(sid)
    assert d["reviewer"] == "owner-decision" and d["text"].endswith("--Kasva. Õitse.--")
    fb = store.db.execute("SELECT area, action, reviewer, text FROM image_feedback").fetchall()
    assert [(f["area"], f["action"], f["reviewer"]) for f in fb] == [("Maps/hall@1,2,3,4", "changes", "owner-decision")]
    assert "Kasva. Õitse." in fb[0]["text"]
    # recorded in the DB; a second run changes nothing and asks nothing again
    rep = s.check_store(store, phrases=[TAGLINE], glossary=[], accepted=[])
    g = by_en(rep)["Grow with us. Prosper."]
    assert g.explained == "image change requested (Images tab)"
    plan, _, applied = s.apply_canonical(store, g, "Kasva. Õitse.", "owner-decision")
    assert applied == {"edited": [], "image_requests": []} and [m.key for m in plan.pending] == ["Maps/hall@1,2,3,4"]
    assert [r["action"] for r in store.db.execute("SELECT action FROM consistency_decisions")] == ["canonical"]


def test_consistency_check_store_counts_segments_and_explains_requests(tmp_path):
    store = make_store(tmp_path, [
        ("Strings/Objects", "A_Description", "items", "Warps you home. Vanishes after one use.",
         "Viib koju. Kaob pärast kasutamist."),
        ("Strings/Objects", "B_Description", "items", "Warps you away. Vanishes after one use.",
         "Viib ära. Kulub ühe korraga ära."),
    ])
    rep = consistency.check_store(store, decisions=[], confusable=False, accepted=[], phrases=[])
    (f,) = [f for f in rep.problems() if f.kind == "segment"]
    assert f.note == "items" and f.gid == "seg:vanishes after one use" and rep.by_category() == {"items": 1}
    assert "segment 1" in rep.summary()
    # OK to differ in the review tool explains it
    s.record(store.db, by_en(rep.segments)["Vanishes after one use."], "accept", None, "owner-review", "fine")
    rep = consistency.check_store(store, decisions=[], confusable=False, accepted=[], phrases=[])
    assert not rep.problems()


def test_export_decisions_writes_the_data_files(tmp_path):
    store = make_store(tmp_path, [])
    g = s.Group("vanishes after one use", "Vanishes after one use.")
    g.members = [s.Member(1, "Strings/Objects", "A", "items", "", "", "", "", None, "sentence")]
    s.record(store.db, g, "accept", None, "owner-review", "context")
    s.record(store.db, s.Group("grow with us prosper", "Grow with us. Prosper."), "phrase", "Kasva. Õitse.",
             "owner-review")
    acc, phr = tmp_path / "accepted.json", tmp_path / "phrases.json"
    acc.write_text("[]")
    phr.write_text(json.dumps({"_doc": "test", "phrases": []}))
    assert s.export_decisions(store.db, acc, phr) == (1, 1)
    assert json.loads(acc.read_text()) == [{"segment": "Vanishes after one use.", "rows": ["Strings/Objects:A"],
                                            "reason": "context"}]
    assert json.loads(phr.read_text())["phrases"][0]["et"] == "Kasva. Õitse."
    assert s.export_decisions(store.db, acc, phr) == (0, 0)  # already there


# --- the review tool's Consistency tab ---------------------------------------------------------------------------


@pytest.fixture
def tab(tmp_path, monkeypatch):
    from sdvet.review.api import Review
    from sdvet.review.consistency_tab import ConsistencyTab

    store = make_store(tmp_path, [
        ("Strings/UI", "c1", "ui", "Cancel", "Loobu"),
        ("Strings/Locations", "c2", "ui", "Cancel", "Tühista"),
        ("Strings/Locations", "c3", "ui", "Cancel", "Tühista"),
        ("Strings/Objects", "A_Description", "items", "Warps you home. Vanishes after one use.",
         "Viib koju. Kaob pärast kasutamist."),
        ("Strings/Objects", "B_Description", "items", "Warps you away. Vanishes after one use.",
         "Viib ära. Kulub ühe korraga ära."),
    ])
    monkeypatch.setattr(s, "load_phrases", lambda path=s.PHRASES: [])
    monkeypatch.setattr(consistency, "load_accepted", lambda path=consistency.ACCEPTED: [])
    monkeypatch.setattr(consistency, "load_decisions", lambda path=consistency.DECISIONS: [])
    return ConsistencyTab(Review(store)), store


def test_tab_lists_groups_with_the_majority_preselected(tab):
    t, _ = tab
    d = t.groups()
    gs = {g["en"]: g for g in d["groups"]}
    assert gs["Cancel"]["kind"] == "identical" and gs["Cancel"]["majority"]["text"] == "Tühista"
    seg = gs["Vanishes after one use."]
    assert seg["kind"] == "segment" and seg["category"] == "items"
    assert {m["place"] for m in seg["members"]} == {"Strings/Objects:A_Description", "Strings/Objects:B_Description"}
    assert d["counts"]["ui"]["open"] == 1 and d["counts"]["items"]["open"] == 1


def test_tab_canonical_preview_then_apply_as_owner(tab):
    t, store = tab
    g = next(g for g in t.groups()["groups"] if g["en"] == "Vanishes after one use.")
    v = next(v for v in g["variants"] if v["text"] == "Kaob pärast kasutamist.")
    status, dry = t.decide({"gid": g["gid"], "action": "canonical", "text": v["text"], "source": v["source"],
                            "dry": True})
    assert status == 200 and dry["dry"] and [e["new"] for e in dry["edits"]] == ["Viib ära. Kaob pärast kasutamist."]
    assert store.db.execute("SELECT COUNT(*) FROM consistency_decisions").fetchone()[0] == 0
    status, done = t.decide({"gid": g["gid"], "action": "canonical", "text": v["text"], "source": v["source"]})
    assert status == 200 and done["applied"]["edited"]
    sid = store.row_id("Strings/Objects", "B_Description")
    assert store.decision(sid)["reviewer"] == "owner-review"
    assert all(x["en"] != "Vanishes after one use." for x in t.groups()["groups"])


def test_tab_whole_line_canonical_accept_and_errors(tab):
    t, store = tab
    gid = next(g["gid"] for g in t.groups()["groups"] if g["en"] == "Cancel")
    assert t.decide({"gid": gid, "action": "canonical", "text": "Tühista {0}"})[0] == 422  # a code not in English
    status, body = t.decide({"gid": gid, "action": "canonical", "text": "Tühista"})
    assert status == 200 and [e["place"] for e in body["edits"]] == ["Strings/UI:c1"]
    assert store.final_text(store.row_id("Strings/UI", "c1")) == "Tühista"
    g = next(g for g in t.groups()["groups"] if g["kind"] == "segment")
    assert t.decide({"gid": g["gid"], "action": "accept", "reason": "context"})[0] == 200
    assert t.groups()["groups"] == []
    assert len(t.groups(explained=True)["groups"]) == 1
    assert t.decide({"gid": "seg:nope", "action": "accept"})[0] == 404
    assert t.decide({"gid": g["gid"], "action": "bogus"})[0] == 400


RULE = {"id": "press-vajuta", "en_words": ["press", "hold"], "unless_en": ["click"], "et_wrong": ["klõps"],
        "et": "Vajuta"}


def test_press_rendered_as_click_breaks_the_word_rule():
    rep = check([("Strings/UI", "Gadget_Valid", "ui", "Press the button!", "Klõpsa nuppu!"),
                 ("Strings/UI", "Gadget_Ok", "ui", "Press the button now!", "Vajuta nuppu kohe!"),
                 ("Strings/UI", "Mouse", "ui", "Left-click and hold to aim.", "Klõpsa ja hoia sihtimiseks."),
                 ("Strings/UI", "Start", "ui", "Press Start", "Klõpsake alustamiseks")], rules=[RULE])
    g = next(g for g in rep.groups if g.key == "rule press-vajuta")
    assert {m.key for m in g.deviants()} == {"Gadget_Valid", "Start"}  # the mouse click is fine
    assert g.expected == "Vajuta" and g.category == "ui" and not g.explained
    assert {m.vkey for m in g.members} == {"klõpsa", "klõpsake"}
    assert s.rule_hits(RULE, "Hold to fish", "Hoia kala püüdmiseks") is None


def test_tab_open_count_for_the_tab_bar(tab):
    """``open_count`` (the tab bar's Consistency count, issue #112) never runs the check: None until it has run for
    the current DB, then the groups to decide; a decision takes the group out."""
    t, _ = tab
    assert t.open_count() is None
    groups = t.groups()["groups"]
    assert t.open_count() == len(groups) == 2
    g = next(g for g in groups if g["en"] == "Cancel")
    assert t.decide({"gid": g["gid"], "action": "accept", "reason": "both read fine"})[0] == 200
    assert t.open_count() is None  # the decision changed the DB: stale until the tab runs the check again
    t.groups()
    assert t.open_count() == 1
