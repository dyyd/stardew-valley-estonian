"""The proofreading tool (sdvet.review): API over a small invented database, checked saves, shipped text."""

import importlib.util
import json
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

import pytest

from sdvet.build import shipped_rows, shipped_text
from sdvet.db import IMAGE_GROUP, Store
from sdvet.review.api import FALLBACK_FORBIDDEN, REVIEWER, Review, chips, label
from sdvet.review.server import make_server

ENGINE = "claude-opus-5-5"
ROOT = Path(__file__).resolve().parents[1]
GROUPS = {"ui", "items", "dialogue", "events", "mail", "maps", "other"}

# Invented lines only (never game text).
ROWS = [
    # asset, key, en, sources, speaker, grp, max_len, Estonian candidate, candidate problems
    ("Strings/UI", "Btn_Go", "Go on", {"de": "Weiter"}, None, "ui", 6, "Edasi", []),
    ("Strings/UI", "Coins", "{0} coins", {}, None, "ui", None, "{0} münti", []),
    ("Strings/UI", "Broken", "Broken thing", {}, None, "ui", None, "Katkine asi", ["missing:1"]),
    ("Strings/Objects", "Pebble_Name", "Pebble", {"de": "Kiesel", "ru": "Галька"}, None, "items", None, "Kivike", []),
    ("Characters/Dialogue/Zed", "Mon", "Hello, @. Nice day.$h", {"de": "Hallo, @.$h"}, "Zed", "dialogue", None,
     "Tere, @. Ilus päev.$h", []),
    ("Characters/Dialogue/Zed", "Tue", "See you, @.", {}, "Zed", "dialogue", None, "Näeme, @.", []),
    ("Characters/Dialogue/Yara", "Mon", "Morning!", {}, "Yara", "dialogue", None, "Tere hommikust!", []),
    ("Data/Events/Glade", "77/f Zed 100#q0", "Look at the pond.", {}, "Zed", "events", None, "Vaata tiiki.", []),
    ("Data/Events/Glade", "77/f Zed 100#q1", "It is blue, @.", {}, "Yara", "events", None, "See on sinine, @.", []),
    ("Data/Events/Glade", "77/f Zed 100#q2", "Let us go.", {}, "Zed", "events", None, "Lähme.", []),
    ("Data/mail", "note1", "Dear @,^come to %farm soon.[#]A note", {}, None, "mail", None,
     "Kallis @,^tule varsti %farm.[#]Kiri", []),
]


@pytest.fixture
def db(tmp_path):
    store = Store(tmp_path / "strings.db")
    store.bulk_upsert([dict(asset=a, key=k, en=en, sources=src, speaker=sp, grp=g, max_len=ml)
                       for a, k, en, src, sp, g, ml, *_ in ROWS])
    ids = {}
    for a, k, en, *_, et, probs in ROWS:
        ids[(a, k)] = sid = store.row_id(a, k)
        cid = store.add_candidate(sid, ENGINE, "eng", et, probs)
        if k == "Mon" and a.endswith("Zed"):
            store.set_score(sid, "cometkiwi", 0.41, cid)
            store.set_score(sid, "judge", 2.0)
    tue = ids[("Characters/Dialogue/Zed", "Tue")]
    store.add_candidate(tue, "grok-review", "multi", "Kohtumiseni, @.", ["grok-flag:minor"])
    store.set_score(tue, "slor", 0.2)
    store.add_review(ids[("Characters/Dialogue/Yara", "Mon")], "edit", "Hommikust!", reviewer="owner-feedback")
    store.db.close()
    return tmp_path / "strings.db", ids


@pytest.fixture
def srv(db):
    path, ids = db
    box, ready = {}, threading.Event()

    def run():  # the SQLite connection belongs to the thread that serves
        box["server"] = make_server(path, port=0, content=None)
        ready.set()
        box["server"].serve_forever()

    threading.Thread(target=run, daemon=True).start()
    assert ready.wait(10)
    server = box["server"]
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def get(p):
        try:
            with urllib.request.urlopen(base + p) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def post(body):
        req = urllib.request.Request(base + "/api/review", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    get.base = base  # for the pages and nav.js (not JSON)
    yield get, post, ids, path
    server.shutdown()
    server.server_close()


# --- shipped text ----------------------------------------------------------------------------------------------


def test_shipped_text_is_what_the_build_ships(db):
    path, _ = db
    store = Store(path)
    shipped = {r["id"]: text for r, text in shipped_rows(store, GROUPS)}
    for r in store.db.execute("SELECT id, asset, key, en FROM strings"):
        text, reason = shipped_text(store, r)
        assert shipped.get(r["id"]) == text
        assert (text is None) == (reason not in ("reviewed", "candidate"))
    broken = store.row_id("Strings/UI", "Broken")
    assert shipped_text(store, store.row(broken)) == (None, "candidate has problems")


def test_owner_corrections_win_over_machine_text(db):
    path, ids = db
    store = Store(path)
    tue, go = ids[("Characters/Dialogue/Zed", "Tue")], ids[("Strings/UI", "Btn_Go")]
    # a machine-applied Grok fix, then the owner's correction: the owner's text ships
    store.add_review(tue, "edit", "Kohtumiseni, @.", reviewer="grok-review-auto")
    store.add_review(tue, "edit", "Head aega, @.", reviewer=REVIEWER)
    store.add_review(go, "edit", "Mine", reviewer="owner-feedback")
    store.add_candidate(go, ENGINE, "eng", "Edasi!", [])  # a newer clean machine candidate does not replace it
    shipped = {r["id"]: text for r, text in shipped_rows(store, GROUPS)}
    assert shipped[tue] == "Head aega, @."
    assert shipped[go] == "Mine"
    assert shipped_text(store, store.row(tue)) == ("Head aega, @.", "reviewed")


# --- API -------------------------------------------------------------------------------------------------------


def test_meta_and_tree(srv):
    get, *_ = srv
    s, meta = get("/api/meta")
    assert s == 200 and meta["speakers"] == ["Yara", "Zed"] and "cometkiwi" in meta["signals"]
    assert meta["fonts"] is None and "šž" in meta["fonts_note"]
    s, tree = get("/api/tree")
    assert tree["total"] == len(ROWS) and tree["done"] == 1  # Yara's owner-feedback edit
    assert [g["group"] for g in tree["groups"]] == ["ui", "items", "dialogue", "events", "mail"]
    dlg = next(g for g in tree["groups"] if g["group"] == "dialogue")
    assert {a["asset"]: (a["done"], a["total"]) for a in dlg["assets"]} == {
        "Characters/Dialogue/Yara": (1, 1), "Characters/Dialogue/Zed": (0, 2)}
    assert {s["speaker"]: (s["done"], s["total"]) for s in tree["speakers"]} == {"Yara": (1, 2), "Zed": (0, 4)}


def test_browse_in_game_order_with_paging(srv):
    get, *_ = srv
    s, page = get("/api/list?limit=4")
    assert s == 200 and page["total"] == len(ROWS)
    assert [r["key"] for r in page["rows"]] == ["Btn_Go", "Coins", "Broken", "Pebble_Name"]
    _, page2 = get("/api/list?limit=4&offset=4")
    assert [r["asset"] for r in page2["rows"]] == ["Characters/Dialogue/Yara"] + ["Characters/Dialogue/Zed"] * 2 + \
        ["Data/Events/Glade"]
    _, ev = get("/api/list?asset=Data/Events/Glade")
    assert [r["key"][-2:] for r in ev["rows"]] == ["q0", "q1", "q2"]
    first = page["rows"][0]
    assert first["et"] == "Edasi" and first["ship"] == "candidate" and not first["done"]
    assert page["rows"][2]["et"] is None and page["rows"][2]["ship"] == "candidate has problems"


def test_filters(srv):
    get, _, ids, _ = srv

    def keys(q):
        return [(r["asset"], r["key"]) for r in get("/api/list?" + q)[1]["rows"]]

    assert len(keys("group=ui")) == 3
    assert {a for a, _ in keys("speaker=Zed")} == {"Characters/Dialogue/Zed", "Data/Events/Glade"}
    assert ("Characters/Dialogue/Yara", "Mon") not in keys("unreviewed=1")
    assert len(keys("unreviewed=1")) == len(ROWS) - 1
    assert keys("grok=1") == [("Characters/Dialogue/Zed", "Tue")]
    assert keys("low=cometkiwi:0.5") == [("Characters/Dialogue/Zed", "Mon")]
    assert keys("low=cometkiwi:0.3") == []
    assert keys("group=dialogue&speaker=Zed&grok=1") == [("Characters/Dialogue/Zed", "Tue")]


def test_search(srv):
    get, _, ids, _ = srv

    def keys(q):
        return [r["key"] for r in get("/api/list?q=" + urllib.request.quote(q))[1]["rows"]]

    assert keys("pond") == ["77/f Zed 100#q0"]               # English
    assert keys("tiiki") == ["77/f Zed 100#q0"]              # Estonian candidate
    assert keys("Hommikust!") == ["Mon"]                     # Estonian review text
    assert keys("Pebble_") == ["Pebble_Name"]                # key
    assert keys(f"#{ids[('Strings/UI', 'Coins')]}") == ["Coins"]  # row id
    assert keys("Strings/UI:Broken") == ["Broken"]           # asset:key


def test_queue_mode(srv):
    get, *_ = srv
    _, q = get("/api/list?mode=queue")
    assert q["total"] == len(ROWS) - 1  # the reviewed row is not queued
    assert q["rows"][0]["key"] == "Broken" and q["rows"][0]["priority"] >= 10
    _, qd = get("/api/list?mode=queue&group=dialogue")
    assert {r["key"] for r in qd["rows"]} == {"Mon", "Tue"}


def test_row_detail(srv):
    get, _, ids, _ = srv
    s, d = get(f"/api/row/{ids[('Characters/Dialogue/Zed', 'Tue')]}")
    assert s == 200
    assert d["et"] == "Näeme, @." and d["ship"] == "candidate" and d["speaker"] == "Zed"
    assert d["grok"] == [{"text": "Kohtumiseni, @.", "chips": ["Kohtumiseni, ", {"code": "@", "label": "player name",
                                                                                  "kind": "insert"}, "."],
                          "severity": "minor", "problems": []}]
    assert d["scores"] == {"slor": 0.2}
    assert [c["key"] for c in d["context"]] == ["Mon", "Tue"]
    _, mon = get(f"/api/row/{ids[('Characters/Dialogue/Zed', 'Mon')]}")
    assert mon["scores"] == {"cometkiwi": 0.41, "judge": 2.0} and mon["sources"]["de"] == "Hallo, @.$h"
    _, ev = get(f"/api/row/{ids[('Data/Events/Glade', '77/f Zed 100#q1')]}")
    assert [c["en"] for c in ev["context"]] == ["Look at the pond.", "It is blue, @.", "Let us go."]
    assert ev["speaker"] == "Yara"
    _, go = get(f"/api/row/{ids[('Strings/UI', 'Btn_Go')]}")
    assert go["max_len"] == 6 and go["errors"] == [] and go["warnings"] == []
    assert get("/api/row/99999")[0] == 404
    assert get("/api/nope")[0] == 404


def test_save_actions_store_owner_reviews(srv):
    get, post, ids, path = srv
    go, coins, tue = ids[("Strings/UI", "Btn_Go")], ids[("Strings/UI", "Coins")], ids[("Characters/Dialogue/Zed", "Tue")]
    pebble = ids[("Strings/Objects", "Pebble_Name")]
    assert post({"id": go, "action": "approve"}) == (200, {"ok": True, "warnings": []})
    assert post({"id": coins, "action": "edit", "text": "{0} kuldmünti"})[0] == 200
    assert post({"id": tue, "action": "grok"})[0] == 200
    assert post({"id": pebble, "action": "flag", "note": "too cute?"}) == (200, {"ok": True})
    store = Store(path)
    rev = {r["string_id"]: (r["action"], r["text"], r["reviewer"]) for r in store.db.execute(
        "SELECT string_id, action, text, reviewer FROM reviews")}
    assert rev[go] == ("accept", "Edasi", REVIEWER)
    assert rev[coins] == ("edit", "{0} kuldmünti", REVIEWER)
    assert rev[tue] == ("pick", "Kohtumiseni, @.", REVIEWER)
    assert rev[pebble] == ("flag", "too cute?", REVIEWER)
    shipped = {r["id"]: text for r, text in shipped_rows(store, GROUPS)}
    assert shipped[coins] == "{0} kuldmünti" and shipped[tue] == "Kohtumiseni, @."
    assert shipped[pebble] == "Kivike"  # a flag does not change the text
    _, tree = get("/api/tree")
    assert tree["done"] == 4  # Yara + three saves; the flag is not proofreading
    _, row = get(f"/api/row/{pebble}")
    assert row["reviews"][-1]["action"] == "flag"


def test_flags_and_machine_edits_follow_the_person_rule(srv):
    """#19: a person's newest review decides proofread/flagged; machine reviews don't count, flags don't block."""
    get, post, ids, path = srv
    go, pebble = ids[("Strings/UI", "Btn_Go")], ids[("Strings/Objects", "Pebble_Name")]
    yara = ids[("Characters/Dialogue/Yara", "Mon")]
    store = Store(path)
    store.add_review(yara, "edit", "Tere!", reviewer="import-todo")  # a later machine edit: still proofread
    store.add_review(go, "edit", "Mine", reviewer="grok-review-auto")  # a machine edit alone: not proofread
    store.add_review(go, "flag", "kahtlane", reviewer="grok-review-auto")  # a machine flag: not flagged
    store.db.close()
    assert post({"id": pebble, "action": "edit", "text": "Kivi"})[0] == 200
    assert post({"id": pebble, "action": "flag", "note": "really?"})[0] == 200

    def rows(q):
        return {r["id"]: r for r in get("/api/list?" + q)[1]["rows"]}

    flagged = rows("flagged=1")
    assert list(flagged) == [pebble] and flagged[pebble]["flagged"] and not flagged[pebble]["done"]
    assert flagged[pebble]["et"] == "Kivi" and flagged[pebble]["ship"] == "reviewed"  # the flag doesn't block it
    assert pebble in rows("unreviewed=1") and go in rows("unreviewed=1") and yara not in rows("unreviewed=1")
    everything = rows("limit=50")
    assert everything[yara]["done"] and everything[yara]["et"] == "Hommikust!"
    assert not everything[go]["flagged"] and everything[go]["et"] == "Mine"
    assert get("/api/tree")[1]["done"] == 1  # only Yara
    assert post({"id": pebble, "action": "approve"})[0] == 200  # a person's newer approval clears the flag
    assert rows("flagged=1") == {} and rows("limit=50")[pebble]["done"]


def test_history_lists_drafts_and_every_review(srv):
    """#32: every version of a row (engine drafts, then each review row with who/action/when), the shipped one
    marked, people beating machines as in Store.decision."""
    get, post, ids, path = srv
    tue = ids[("Characters/Dialogue/Zed", "Tue")]
    store = Store(path)
    store.add_candidate(tue, "tartunlp", "eng", "Kohtume, @.", [])
    store.add_review(tue, "edit", "Kohtumiseni, @.", reviewer="grok-review-auto")
    store.db.close()
    _, row = get(f"/api/row/{tue}")
    hist = row["history"]
    assert [(h["kind"], h["who"], h["action"]) for h in hist] == [
        ("draft", ENGINE, "draft"), ("draft", "grok-review", "draft"), ("draft", "tartunlp", "draft"),
        ("review", "grok-review-auto", "edit")]
    assert [h["shipped"] for h in hist] == [False, False, False, True]
    assert not any(h["person"] for h in hist) and all(h["created"] for h in hist)
    assert row["grok_auto"] and row["et"] == "Kohtumiseni, @."
    # the owner's edit, then a later machine edit and a flag: the owner's text still ships and is marked
    assert post({"id": tue, "action": "edit", "text": "Head aega, @."})[0] == 200
    store = Store(path)
    store.add_review(tue, "edit", "Nägemist, @.", reviewer="real-spelling-punct")
    store.db.close()
    assert post({"id": tue, "action": "flag", "note": "kontrolli"})[0] == 200
    _, row = get(f"/api/row/{tue}")
    tail = [(h["who"], h["action"], h["text"], h["person"], h["shipped"]) for h in row["history"][3:]]
    assert tail == [("grok-review-auto", "edit", "Kohtumiseni, @.", False, False),
                    (REVIEWER, "edit", "Head aega, @.", True, True),
                    ("real-spelling-punct", "edit", "Nägemist, @.", False, False),
                    (REVIEWER, "flag", "kontrolli", True, False)]
    assert row["et"] == "Head aega, @." and not row["grok_auto"]
    # a row with no review ships its main-engine draft, which is marked
    _, go = get(f"/api/row/{ids[('Strings/UI', 'Btn_Go')]}")
    assert [(h["who"], h["shipped"]) for h in go["history"]] == [(ENGINE, True)]


def test_grok_auto_filter_and_pill(srv):
    get, post, ids, path = srv
    tue, go = ids[("Characters/Dialogue/Zed", "Tue")], ids[("Strings/UI", "Btn_Go")]
    store = Store(path)
    store.add_review(tue, "edit", "Kohtumiseni, @.", reviewer="grok-review-auto")
    store.add_review(go, "edit", "Mine", reviewer="grok-review-auto")
    store.add_review(go, "edit", "Edasi", reviewer="owner-feedback")  # a person's text beats the Grok edit
    store.db.close()
    rows = get("/api/list?grok_auto=1")[1]["rows"]
    assert [r["id"] for r in rows] == [tue] and rows[0]["grok_auto"]
    assert not {r["id"]: r for r in get("/api/list?limit=50")[1]["rows"]}[go]["grok_auto"]


def test_revert_saves_an_earlier_version_as_an_owner_edit(srv):
    get, post, ids, path = srv
    tue = ids[("Characters/Dialogue/Zed", "Tue")]
    store = Store(path)
    store.add_review(tue, "edit", "Kohtumiseni, @.", reviewer="grok-review-auto")
    store.db.close()
    hist = get(f"/api/row/{tue}")[1]["history"]
    claude = next(h for h in hist if h["who"] == ENGINE)
    assert post({"id": tue, "action": "revert", "candidate_id": claude["id"]}) == (200, {"ok": True, "warnings": []})
    _, row = get(f"/api/row/{tue}")
    assert row["et"] == "Näeme, @." and not row["grok_auto"]
    last = row["history"][-1]
    assert (last["who"], last["action"], last["text"], last["shipped"]) == (REVIEWER, "edit", "Näeme, @.", True)
    assert len(row["history"]) == len(hist) + 1  # nothing deleted
    # back to the Grok edit by its review id: again a new owner edit
    grok = next(h for h in hist if h["who"] == "grok-review-auto")
    assert post({"id": tue, "action": "revert", "review_id": grok["id"]})[0] == 200
    store = Store(path)
    assert [tuple(r) for r in store.db.execute(
        "SELECT action, text, reviewer, needed_edit FROM reviews WHERE string_id=? ORDER BY id", (tue,))] == [
        ("edit", "Kohtumiseni, @.", "grok-review-auto", None), ("edit", "Näeme, @.", REVIEWER, 1),
        ("edit", "Kohtumiseni, @.", REVIEWER, 1)]
    assert shipped_text(store, store.row(tue)) == ("Kohtumiseni, @.", "reviewed")


def test_revert_checks_and_bad_requests(srv):
    get, post, ids, path = srv
    tue, go = ids[("Characters/Dialogue/Zed", "Tue")], ids[("Strings/UI", "Btn_Go")]
    store = Store(path)
    bad = store.add_candidate(tue, "tartunlp", "eng", "Näeme.", [])  # lost the player name
    store.add_review(tue, "flag", "hmm", reviewer=REVIEWER)
    flag = store.db.execute("SELECT MAX(id) FROM reviews").fetchone()[0]
    other = store.db.execute("SELECT id FROM candidates WHERE string_id=?", (go,)).fetchone()[0]
    store.db.close()
    s, body = post({"id": tue, "action": "revert", "candidate_id": bad})
    assert s == 422 and any("player name" in e for e in body["errors"])
    assert post({"id": tue, "action": "revert", "review_id": flag})[0] == 422
    assert post({"id": tue, "action": "revert", "candidate_id": other})[0] == 404  # another row's draft
    assert post({"id": tue, "action": "revert", "review_id": "x"})[0] == 400
    assert post({"id": tue, "action": "revert"})[0] == 400
    assert Store(path).db.execute("SELECT COUNT(*) FROM reviews WHERE string_id=?", (tue,)).fetchone()[0] == 1


@pytest.mark.parametrize("text,error", [
    ("Tere, @. Ilus.", "portrait"),            # $h dropped
    ("Tere, @. @. Ilus päev.$h", "more often than in English"),
    ("Tere, @ile. Ilus päev.$h", "case ending glued to player name ('@')"),  # "@ile" is not the code any more
    ("Tere. Ilus päev.$h", "player name ('@') is missing"),
    ("Tere, @. Ilus šokolaad.$h", "font cannot draw"),
    ("Tere, @. Ilus päev…$h", "font cannot draw"),
    ("Tere, @. Ilus päev.$h", "font cannot draw"),
])
def test_save_rejects_failed_checks(srv, text, error):
    _, post, ids, path = srv
    mon = ids[("Characters/Dialogue/Zed", "Mon")]
    s, body = post({"id": mon, "action": "edit", "text": text})
    assert s == 422 and any(error in e for e in body["errors"]), body
    assert Store(path).db.execute("SELECT COUNT(*) FROM reviews WHERE string_id=?", (mon,)).fetchone()[0] == 0


def test_save_rejects_a_glued_case_ending(srv):
    _, post, ids, _ = srv
    s, body = post({"id": ids[("Strings/UI", "Coins")], "action": "edit", "text": "{0}st münti"})
    assert s == 422 and body["errors"] == ["case ending glued to value 1 ('{0}')"]
    s, body = post({"id": ids[("Strings/UI", "Coins")], "action": "edit", "text": "{0} münti %farm"})
    assert body["errors"] == ["farm name ('%farm') is not in the English line"]


def test_save_dry_check_and_bad_requests(srv):
    _, post, ids, path = srv
    go = ids[("Strings/UI", "Btn_Go")]
    s, body = post({"id": go, "action": "edit", "text": "Liiga pikk silt", "dry": True})
    assert s == 200 and body["ok"] and body["warnings"] == ["15 characters (sh/zh spelling), limit 6"]
    s, body = post({"id": go, "action": "edit", "text": "Edasi {0}", "dry": True})
    assert not body["ok"] and body["errors"]
    assert post({"id": ids[("Strings/UI", "Broken")], "action": "approve"})[0] == 422  # nothing shipped to approve
    assert post({"id": go, "action": "grok"})[0] == 422
    assert post({"id": go, "action": "edit", "text": "  "})[0] == 422
    assert post({"id": go, "action": "delete"})[0] == 400
    assert post({"action": "approve"})[0] == 400
    assert post({"id": 99999, "action": "approve"})[0] == 404
    assert Store(path).db.execute("SELECT COUNT(*) FROM reviews WHERE reviewer=?", (REVIEWER,)).fetchone()[0] == 0


# --- helpers ---------------------------------------------------------------------------------------------------


def test_chips_and_labels():
    assert chips("Dear @,^see %farm.") == ["Dear ", {"code": "@", "label": "player name", "kind": "insert"}, ",",
                                           {"code": "^", "label": "split", "kind": "structural"}, "see ",
                                           {"code": "%farm", "label": "farm name", "kind": "insert"}, "."]
    assert label("{0}") == "value 1" and label("[ItemName (O)1]") == "item" and label("#$b#") == "new box"
    assert label("$h") == "portrait" and label("{Crop:Text}") == "crop"
    # every code kind in the real lines gets a readable label, never the raw code
    assert {c: label(c) for c in ("#", "$c .5", "$d bus", "$p 12", "$q -1 null", "$query X any", "$r -1 0 yes",
                                  "%noun", "%adj", "%noturn", "%fork", "%revealtaste:Zed:12", "%secretsanta",
                                  "{FishType:Text}", "[textcolor black]", "[letterbg Some\\Path 0]")} == {
        "#": "segment break", "$c .5": "random chance", "$d bus": "if world state", "$p 12": "if earlier answer",
        "$q -1 null": "question", "$query X any": "question", "$r -1 0 yes": "answer", "%noun": "random noun",
        "%adj": "random adjective", "%noturn": "doesn't turn", "%fork": "branch point",
        "%revealtaste:Zed:12": "reveals gift taste", "%secretsanta": "secret friend", "{FishType:Text}": "fish type",
        "[textcolor black]": "text colour", "[letterbg Some\\Path 0]": "letter background"}
    assert chips(None) == []


def test_real_fonts_used_when_available(tmp_path, db):
    path, _ = db
    fonts = tmp_path / "content" / "Fonts"
    fonts.mkdir(parents=True)
    chars = [chr(c) for c in range(32, 127)] + list("õäöüÕÄÖÜš…")
    for f in ("SpriteFont1", "SmallFont", "tinyFont"):
        (fonts / f"{f}.json").write_text(json.dumps({"Characters": chars}), encoding="utf-8")
    review = Review(Store(path), tmp_path / "content")
    assert review.meta()["fonts_note"] is None
    assert review.bad_chars("Hi", "šokolaad…") == []      # these fonts have them
    assert review.bad_chars("Hi", "žanr") == ["ž"]
    fallback = Review(Store(path), tmp_path / "nowhere")
    assert fallback.bad_chars("Hi", "žanr…") == ["ž", "…"] and "…" in FALLBACK_FORBIDDEN


def test_full_mode_accepts_the_glyph_bundle_characters(tmp_path, db):
    path, _ = db
    fonts = tmp_path / "content" / "Fonts"
    fonts.mkdir(parents=True)
    for f in ("SpriteFont1", "SmallFont", "tinyFont"):
        (fonts / f"{f}.json").write_text(json.dumps({"Characters": [chr(c) for c in range(32, 127)]}), "utf-8")
    full = Review(Store(path), tmp_path / "content", full_mode=True)
    assert full.bad_chars("Hi", "Šokk – žanr „x“…") == [] and full.meta()["full_mode"] is True
    assert full.bad_chars("Hi", "a—b ’c’") == ["—", "’"]  # not drawn by the glyph bundle either
    assert Review(Store(path), tmp_path / "nowhere", full_mode=True).bad_chars("Hi", "žanr… a—b") == ["—"]
    assert Review(Store(path), tmp_path / "content").bad_chars("Hi", "žanr") == ["ž"]
    # length is counted on the fallback spelling: "Šokk" is 4 characters, "Shokk" 5
    assert full.problems("Shock", "Šokk", 4)[1] == ["5 characters (sh/zh spelling), limit 4"]


def test_owner_review_counts_as_proofread(db):
    path, ids = db
    spec = importlib.util.spec_from_file_location("progress", ROOT / "tools" / "progress.py")
    progress = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(progress)
    assert REVIEWER in progress.PEOPLE
    store = Store(path)
    store.add_review(ids[("Strings/UI", "Btn_Go")], "accept", "Edasi", reviewer=REVIEWER)
    store.db.close()
    assert progress.text_counts(path, path.parent / "batches")["proofread"] == 2
    assert Counter(progress.person_decisions(Store(path).db).values())[("accept", REVIEWER)] == 1


# --- identical lines (issue #30) and the consistency filter (issue #31) ---------------------------------------

COPIES = [  # invented: one line in three places (different speakers and portraits), one of them translated apart
    ("Characters/Dialogue/Zed", "Wed", "Nice hat, @.$h", "Zed", "dialogue", None, "Ilus müts, @.$h"),
    ("Characters/Dialogue/Yara", "Wed", "Nice hat, @.$s", "Yara", "dialogue", None, "Ilus müts, @.$s"),
    ("Data/Events/Glade", "78/f Yara 50#q0", "Nice hat, @.$h", "Yara", "events", 12, "Tore kübar, @.$h"),
    ("Strings/UI", "Hat", "Nice hat, %farm.", None, "ui", None, "Ilus müts, %farm."),  # another insert: no copy
]


@pytest.fixture
def copies_db(tmp_path):
    store = Store(tmp_path / "copies.db")
    store.bulk_upsert([dict(asset=a, key=k, en=en, sources={}, speaker=sp, grp=g, max_len=ml)
                       for a, k, en, sp, g, ml, _ in COPIES])
    ids = []
    for a, k, *_, et in COPIES:
        ids.append(store.row_id(a, k))
        store.add_candidate(ids[-1], ENGINE, "eng", et, [])
    return store, ids


def test_grouped_list_shows_identical_lines_once(copies_db):
    store, (zed, yara, ev, ui) = copies_db
    rv = Review(store)
    flat = rv.list()
    assert flat["total"] == 4 and all("copies" not in r for r in flat["rows"])  # the old listing is unchanged
    grouped = rv.list(grouped=True)
    assert grouped["total"] == 2
    by_id = {r["id"]: r for r in grouped["rows"]}
    first = yara  # the first copy in game order (dialogue before events, Yara before Zed)
    assert by_id[first]["copies"] == 3 and by_id[first]["differ"] is True
    assert by_id[ui]["copies"] == 1 and by_id[ui]["differ"] is False
    assert rv.list(grouped=True, speaker="Yara")["total"] == 1  # filters pick the rows, then copies collapse
    copies = rv.row(zed)["copies"]
    assert [c["id"] for c in copies] == sorted([zed, yara, ev]) and {c["speaker"] for c in copies} == {"Zed", "Yara"}
    norms = {c["id"]: c["norm"] for c in copies}
    assert norms[zed] == norms[yara] != norms[ev]  # $h vs $s is the same Estonian by placeholder id
    assert rv.row(ui)["copies"] == []


def test_save_applies_to_every_copy_with_per_copy_checks(copies_db):
    store, (zed, yara, ev, ui) = copies_db
    rv = Review(store)
    status, body = rv.save({"id": zed, "action": "approve", "apply_to_group": True, "dry": True})
    assert status == 200 and body["ok"] and [c["id"] for c in body["copies"]] == [zed, yara, ev]
    assert body["warnings"] == [f"copy #{ev} Data/Events/Glade:78/f Yara 50#q0: 15 characters (sh/zh spelling), limit 12"]
    assert store.db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0  # dry stores nothing
    status, body = rv.save({"id": zed, "action": "approve", "apply_to_group": True})
    assert status == 200 and body["saved"] == [zed, yara, ev]
    rev = {r["string_id"]: (r["action"], r["text"], r["reviewer"], r["needed_edit"]) for r in store.db.execute(
        "SELECT * FROM reviews")}
    assert rev == {zed: ("accept", "Ilus müts, @.$h", REVIEWER, 0),
                   yara: ("accept", "Ilus müts, @.$s", REVIEWER, 0),  # its own portrait kept
                   ev: ("edit", "Ilus müts, @.$h", REVIEWER, 1)}  # it shipped other Estonian
    assert rv.list(grouped=True)["rows"][0]["differ"] is False
    assert rv.tree()["done"] == 3  # progress stays per row


def test_per_copy_override_and_bad_ids(copies_db):
    store, (zed, yara, ev, ui) = copies_db
    rv = Review(store)
    assert rv.save({"id": zed, "action": "edit", "text": "Kena müts, @.$h", "ids": [zed, ev]})[0] == 200
    texts = {r[0]: r[1] for r in store.db.execute("SELECT string_id, text FROM reviews")}
    assert texts == {zed: "Kena müts, @.$h", ev: "Kena müts, @.$h"}  # Yara's copy left alone
    status, body = rv.save({"id": zed, "action": "flag", "note": "?", "ids": [yara, ui]})
    assert status == 422 and str(ui) in body["error"]
    assert rv.save({"id": zed, "action": "flag", "note": "hm", "ids": [yara]}) == (200, {"ok": True,
                                                                                        "saved": [zed, yara]})
    assert rv.save({"id": zed, "action": "edit", "text": "Kena müts.$h", "apply_to_group": True})[1]["errors"] == [
        "player name ('@') is missing", f"copy #{yara} Characters/Dialogue/Yara:Wed: player name ('@') is missing",
        f"copy #{ev} Data/Events/Glade:78/f Yara 50#q0: player name ('@') is missing"]


def test_inconsistent_filter_and_row_findings(copies_db):
    store, (zed, yara, ev, ui) = copies_db
    rv = Review(store)
    assert rv.row(zed)["consistency"] is None  # no check run yet
    ids = {r["id"] for r in rv.list(inconsistent=1, limit=50)["rows"]}
    assert ids == {zed, yara, ev}
    assert "identical 1" in rv.consistency()[0]
    assert rv.row(zed)["consistency"][0].startswith("3 copies of the same English line")
    rv.save({"id": ev, "action": "approve", "apply_to_group": True})
    assert rv.list(inconsistent=1)["total"] == 0  # re-run after the save


def test_grouped_api(copies_db, tmp_path):
    store, (zed, yara, ev, ui) = copies_db
    store.db.close()
    box, ready = {}, threading.Event()

    def run():
        box["server"] = make_server(tmp_path / "copies.db", port=0)
        ready.set()
        box["server"].serve_forever()

    threading.Thread(target=run, daemon=True).start()
    assert ready.wait(10)
    base = f"http://127.0.0.1:{box['server'].server_address[1]}"
    try:
        get = lambda p: json.loads(urllib.request.urlopen(base + p).read())  # noqa: E731
        assert get("/api/list?grouped=1")["total"] == 2 and get("/api/list?grouped=0")["total"] == 4
        assert [r["id"] for r in get(f"/api/group/{yara}")["rows"]] == [zed, yara, ev]
        assert get("/api/list?inconsistent=1")["total"] == 3
        assert get("/api/consistency")["rows"] == 3
        req = urllib.request.Request(base + "/api/review", json.dumps(
            {"id": zed, "action": "approve", "apply_to_group": True}).encode(), {"Content-Type": "application/json"})
        assert json.loads(urllib.request.urlopen(req).read())["saved"] == [zed, yara, ev]
    finally:
        box["server"].shutdown()
        box["server"].server_close()


# --- the tab bar (issue #112) -----------------------------------------------------------------------------------

PAGES = {"/": "text", "/images": "images", "/consistency": "consistency"}


def test_every_page_shows_the_tab_bar_with_every_tab(srv):
    get, *_ = srv
    for page, tab in PAGES.items():
        with urllib.request.urlopen(get.base + page) as r:
            html = r.read().decode()
        assert f'<nav id="nav" data-tab="{tab}">' in html and '<script src="nav.js"></script>' in html
        assert "location.href=" not in html  # tabs are real links (middle-click, no dead buttons)
        # the tool also runs under a path prefix (/p/stardew/ of the shared review site): relative URLs only
        assert not re.search(r'(?:href|src)="/|fetch\("/', html), page
    with urllib.request.urlopen(get.base + "/nav.js") as r:
        js = r.read().decode()
        assert r.headers["Content-Type"].startswith("text/javascript")
    for page in PAGES:  # every tab is in the bar, so every page links every other page
        assert f'href: "{page[1:] or "./"}"' in js
    assert 'fetch("/' not in js
    for page in ("/images", "/consistency"):  # a trailing slash would break the relative URLs
        with urllib.request.urlopen(get.base + page + "/") as r:
            assert r.url == get.base + page


def test_nav_counts_open_work_per_tab(srv):
    get, post, ids, _ = srv
    s, nav = get("/api/nav")
    assert s == 200 and nav["text"] == {"todo": len(ROWS) - 1, "total": len(ROWS)}  # Yara's line is proofread
    assert nav["images"] is None  # no image folder
    assert nav["consistency"] == {"open": None}  # the check has not run: the bar never waits for it
    get("/api/consistency/groups")
    assert get("/api/nav")[1]["consistency"]["open"] == 0  # no inconsistent group in these rows
    assert post({"id": ids[("Strings/UI", "Btn_Go")], "action": "approve"})[0] == 200
    s, nav = get("/api/nav")
    assert nav["text"]["todo"] == len(ROWS) - 2
    assert nav["consistency"]["open"] is None  # a save made the cached check stale


def test_tree_counts_text_lines_apart_from_the_read_only_image_rows(db):
    path, _ = db
    store = Store(path)
    store.upsert_string("Maps/Village", "Maps/Village@1,1,4,4", "SIGN", {}, grp=IMAGE_GROUP)
    t = Review(store).tree()
    assert t["total"] == len(ROWS) + 1 and t["text_total"] == len(ROWS)
    assert t["done"] == t["text_done"] == 1


def test_consistency_cached_never_runs_the_check(db):
    path, ids = db
    store = Store(path)
    review = Review(store)
    assert review.consistency_cached() is None
    rep = review.consistency_report()
    assert review.consistency_cached() is rep
    store.add_review(ids[("Strings/UI", "Coins")], "approve", "{0} münti", reviewer=REVIEWER)
    assert review.consistency_cached() is None


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
@pytest.mark.parametrize("page", ["review.html", "images.html", "consistency.html", "nav.js"])
def test_page_scripts_parse(tmp_path, page):
    """The pages' scripts are valid JavaScript (a syntax slip leaves a blank page)."""
    text = (ROOT / "src/sdvet/review" / page).read_text()
    scripts = [text] if page.endswith(".js") else re.findall(r"<script>(.*?)</script>", text, re.S)
    assert scripts
    for n, js in enumerate(scripts):
        f = tmp_path / f"{n}.js"
        f.write_text(js)
        res = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
