"""Image texts in the translations DB (sdvet.images_sync, issue #76): the read-only mirror of the image pipeline,
its sync, the review API refusing saves on it, the build never shipping it, the consistency check and the export.
Invented areas and texts (the Images-tab fixtures of test_review_images), except the last test, which checks the
committed export against the repo's own recipes."""

import json
import sys
from pathlib import Path

import pytest

from sdvet import build, consistency, dbdump, images_sync, translations
from sdvet.db import IMAGE_GROUP, IMAGE_REVIEWER, Store
from sdvet.review import images as im
from sdvet.review.api import Review
from test_review_images import A, imgdir, imageset  # noqa: F401 (the fixture)
from test_translations import build_pack, translated

ROOT = Path(__file__).resolve().parents[1]
SIGN = "Maps/spring_village@10,10,20,8"
GO, STOP, ZED, HUSH, WAIT = (f"{A}@{r}" for r in ("0,0,10,5", "40,0,10,5", "80,0,10,5", "40,40,10,5", "80,40,10,5"))


def recipes(**kw):
    return images_sync.Recipes(words={"Text_go-label.png": "MINE"}, approved={}, first={WAIT: ["OOTA VEEL"]}, **kw)


def synced(imgdir, db, rec=None, dry_run=False):  # noqa: F811
    store = Store(db)
    imgs = im.Images(store.db, imageset(imgdir), sync_decisions=False)
    res = images_sync.sync(store, imgs, dry_run, rec or recipes())
    return store, res


def rows(store):
    return {r["key"]: r for r in images_sync.image_rows(store)}


def test_sync_mirrors_every_card_and_is_idempotent(imgdir, tmp_path):  # noqa: F811
    store, res = synced(imgdir, tmp_path / "s.db")
    r = rows(store)
    assert set(r) == {SIGN, GO, STOP, ZED, HUSH, WAIT}
    assert {k: (v["status"], v["et"], v["source"]) for k, v in r.items()} == {
        GO: ("in_pack", "MINE", "recipe"),  # what the shipped recipe draws, not the transcription's proposal
        SIGN: ("approved", "LAUD", "e2-report"),  # no E2 recipe in the fixture: the E2 report's approved text
        STOP: ("wip", "SEIS", "proposal"),
        ZED: ("keep", None, None),
        HUSH: ("todo", "VAIT", "proposal"),
        WAIT: ("deferred", "OOTA VEEL", "e2-option"),
    }
    assert res.counts == {"approved": 1, "deferred": 1, "in_pack": 1, "keep": 1, "todo": 1, "wip": 1}
    assert r[SIGN]["en"] == "PLANK" and r[SIGN]["regions"] == [SIGN, "Maps/fall_village@10,10,20,8"]
    row = store.db.execute("SELECT * FROM strings WHERE key=?", (GO,)).fetchone()
    assert (row["asset"], row["grp"], row["status"]) == (A, IMAGE_GROUP, "reviewed")
    assert store.decision(row["id"])["reviewer"] == IMAGE_REVIEWER
    # a second run changes nothing; --check passes
    _, again = synced(imgdir, tmp_path / "s.db")
    assert not again.changed and again.counts == res.counts


def test_dry_run_writes_nothing_and_check_fails_on_a_difference(imgdir, tmp_path, capsys):  # noqa: F811
    db = tmp_path / "s.db"
    store, res = synced(imgdir, db, dry_run=True)
    assert len(res.added) == 6 and rows(store) == {}
    synced(imgdir, db)
    _, res = synced(imgdir, db, rec=images_sync.Recipes(words={"Text_go-label.png": "MINNA"}), dry_run=True)
    assert res.shipped_differs == [f"{A}:{GO}"] and rows(Store(db))[GO]["et"] == "MINE"


def test_cli_check(imgdir, tmp_path, monkeypatch, capsys):  # noqa: F811
    db = tmp_path / "s.db"
    Store(db).db.close()
    monkeypatch.setattr(images_sync, "load_recipes", lambda e2=True: recipes())
    args = ["--db", str(db), "--images", str(imgdir[0]), "--textures", str(imgdir[1])]
    with pytest.raises(SystemExit) as e:
        images_sync.main([*args, "--check"])
    assert e.value.code == 1 and "add: " in capsys.readouterr().out
    images_sync.main(args)
    images_sync.main([*args, "--check"])  # in step now: no exit
    assert '"rows": 6' in capsys.readouterr().out


def test_changes_keep_history_drop_strays_and_remove_gone_areas(imgdir, tmp_path):  # noqa: F811
    db = tmp_path / "s.db"
    store, _ = synced(imgdir, db)
    go = rows(store)[GO]["id"]
    store.add_review(go, "edit", "KÄSITSI", reviewer="owner-review")  # nothing else may write an image row
    store.add_candidate(go, build.ENGINE, "eng", "x", [])
    tx = json.loads((imgdir[0] / "transcriptions.json").read_text())
    del tx[HUSH]
    (imgdir[0] / "transcriptions.json").write_text(json.dumps(tx))
    store, res = synced(imgdir, db, rec=images_sync.Recipes(words={"Text_go-label.png": "MINGE"}))
    assert res.foreign == [f"{A}:{GO}"] and res.removed == [f"{A}:{HUSH}"] and res.shipped_differs == [f"{A}:{GO}"]
    r = rows(store)
    assert HUSH not in r and r[GO]["et"] == "MINGE"
    hist = [(x["reviewer"], x["text"]) for x in store.row(go)["reviews"]]
    assert hist == [(IMAGE_REVIEWER, "MINE"), (IMAGE_REVIEWER, "MINGE")] and store.candidates(go) == []


def test_sync_refuses_without_cards(tmp_path):
    store = Store(tmp_path / "s.db")
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(SystemExit, match="refusing"):
        images_sync.sync(store, im.Images(store.db, im.ImageSet(empty), sync_decisions=False), rec=recipes())


def test_text_of_a_card_by_status():
    rec = images_sync.Recipes(words={"Text_a.png": "ÜKS", "Text_b.png": "KAKS"}, approved={"r1": ["HEA / TEKST"]},
                              first={"r1": ["ESIMENE"]})
    card = lambda status, **kw: {"status": status, "regions": ["r1"], "patches": [], "kind": "text",  # noqa: E731
                                 "texts": {"proposal": "PAKKUMINE", "decided": None, "approved": None}, **kw}
    assert images_sync.area_text(card("in_pack", patches=["Text_a.png", "Text_b.png", "Text_a.png"]), rec) \
        == ("ÜKS | KAKS", "recipe")
    assert images_sync.area_text(card("in_pack", patches=["CopyOfVariant.png"]), rec) == (None, None)
    assert images_sync.area_text(card("in_pack", kind="done"), rec) == ("PAKKUMINE", "transcription")
    tool = {"action": "approve", "reviewer": "owner-review"}
    t = {"proposal": "P", "decided": "OMANIK", "approved": None}
    assert images_sync.area_text(card("approved", decision=tool, texts=t), rec) == ("OMANIK", "review-tool")
    imported = {"action": "approve", "reviewer": im.IMPORTED}
    assert images_sync.area_text(card("approved", decision=imported, texts=t), rec) == ("HEA / TEKST", "e2-recipe")
    assert images_sync.area_text(card("wip", decision=imported, texts=t), rec) == ("OMANIK", "decision")
    assert images_sync.area_text(card("wip"), rec) == ("ESIMENE", "e2-option")
    assert images_sync.area_text(card("wip", regions=["x"]), rec) == ("PAKKUMINE", "proposal")
    assert images_sync.area_text(card("wip", regions=["x"], texts={"proposal": "(use the wordless art)"}), rec) \
        == (None, None)
    assert images_sync.area_text(card("keep"), rec) == (None, None)


# --- read-only in the review tool -------------------------------------------------------------------------------


def test_review_api_lists_image_rows_locked_and_refuses_every_save(imgdir, tmp_path):  # noqa: F811
    db = tmp_path / "s.db"
    store = Store(db)
    store.upsert_string("Strings/UI", "plank", "PLANK", {})  # the same English as the sign: not a copy of it
    text_id = store.row_id("Strings/UI", "plank")
    store.add_candidate(text_id, build.ENGINE, "eng", "Laud", [])
    store, _ = synced(imgdir, db)
    review = Review(store)
    sign = rows(store)[SIGN]["id"]
    assert "image" in review.meta()["groups"]
    listed = review.list(group="image")
    assert listed["total"] == 6 and all(r["image"] for r in listed["rows"])
    assert {r["id"] for r in review.list(unreviewed=1)["rows"]} == {text_id}  # image rows are never "to review"
    assert all(r["id"] == text_id for r in review.list(mode="queue")["rows"])
    d = review.row(sign)
    assert d["et"] == "LAUD" and d["ship"] == "image" and d["copies"] == []
    assert d["image"]["status"] == "approved" and d["image"]["link"] == "/images#card=" + SIGN.replace("/", "%2F") \
        .replace("@", "%40").replace(",", "%2C")
    assert review.row(text_id)["image"] is None and review.copies(text_id) == [text_id]
    before = store.db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
    for body in ({"action": "approve"}, {"action": "edit", "text": "UUS"}, {"action": "flag", "note": "x"},
                 {"action": "grok"}, {"action": "revert", "review_id": 1}, {"action": "edit", "text": "UUS", "dry": 1}):
        status, out = review.save({"id": sign, **body})
        assert status == 403 and "Images tab" in out["error"], body
    assert review.save({"id": text_id, "action": "edit", "text": "Laud", "ids": [sign]})[0] in (403, 422)
    assert store.db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == before
    assert review.save({"id": text_id, "action": "edit", "text": "Plank"})[0] == 200  # game text still saves


def test_server_syncs_at_start_and_after_a_decision(imgdir, tmp_path, monkeypatch):  # noqa: F811
    from sdvet.review import server

    monkeypatch.setattr(images_sync, "load_recipes", lambda e2=True: recipes())
    db = tmp_path / "s.db"
    store = Store(db)
    imgs = im.Images(store.db, imageset(imgdir))
    first = server.start_image_sync(store, imgs)
    assert first["rows"] == 6 and rows(store)[HUSH]["status"] == "todo"
    status, out = imgs.save({"area": HUSH, "action": "keep"})
    assert status == 200 and out["synced"]["status_changed"] == 1
    assert rows(store)[HUSH]["status"] == "keep" and rows(store)[HUSH]["et"] is None


# --- never shipped, checked for consistency, exported once ----------------------------------------------------


def add_image_row(store, key, en, et, status="in_pack"):
    have = {(r["asset"], r["key"]): {"asset": r["asset"], "key": r["key"], "en": r["en"], "et": r["et"],
                                     "status": r["status"], "source": r["source"],
                                     "regions": json.dumps(r["regions"]), "why": "[]"}
            for r in images_sync.image_rows(store)}
    images_sync.sync_rows(store, {**have,
        ("Sheets/Signs", key): {"asset": "Sheets/Signs", "key": key, "en": en, "et": et, "status": status,
                                "source": "recipe", "regions": json.dumps([key]), "why": "[]"}})


def test_build_never_ships_image_rows_and_the_pack_is_byte_identical(tmp_path):
    content, store = translated(tmp_path)
    before = build_pack(tmp_path, tmp_path / "live.db", content, "before")
    add_image_row(store, "Sheets/Signs@0,0,9,9", "Apple", "ÕUN")  # the same English as a shipped line
    add_image_row(store, "Strings/UI@1,1,1,1", "Banana", "BANAAN")
    after = build_pack(tmp_path, tmp_path / "live.db", content, "after")
    assert before == after
    edits, skipped, _ = build.collect(store, content, {"ui", "items", "events", IMAGE_GROUP})
    assert skipped["image row (not text)"] == 2 and "Sheets/Signs" not in edits
    with pytest.raises(SystemExit, match="read-only"):
        build.main(["--groups", f"ui,{IMAGE_GROUP}", "--out", str(tmp_path / "x"), "--db", str(tmp_path / "live.db"),
                    "--content", str(content)])
    # the export: image rows only in images.json, without the English
    data = translations.collect(store)
    assert "Sheets/Signs" not in data and "Strings/UI@1,1,1,1" not in data["Strings/UI"]["untranslated"]
    images = translations.image_data(store)
    assert images == {"areas": {
        "Sheets/Signs@0,0,9,9": {"action": "translate", "status": "in_pack", "et": "ÕUN", "source": "recipe"},
        "Strings/UI@1,1,1,1": {"action": "translate", "status": "in_pack", "et": "BANAAN", "source": "recipe"}}}
    translations.write(tmp_path / "export", data, images)
    assert translations.validate(tmp_path / "export") == []
    assert "Banana" not in (tmp_path / "export" / "images.json").read_text()


def test_export_without_image_rows_keeps_images_json(tmp_path):
    _, store = translated(tmp_path)
    assert translations.image_data(store) is None
    assert translations.image_data(Store(tmp_path / "live.db", readonly=True)) is None


def test_consistency_flags_image_rows_and_ignores_sign_layout(tmp_path):
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/UI", "saloon", "The Star Saloon", {})
    store.add_review(store.row_id("Strings/UI", "saloon"), "edit", "Tähekõrts", reviewer="owner-review")
    store.upsert_string("Strings/UI", "motto", "Eat. Sleep.", {})
    store.add_review(store.row_id("Strings/UI", "motto"), "edit", "Söö. Maga.", reviewer="owner-review")
    add_image_row(store, "Sheets/Signs@0,0,9,9", "THE STAR SALOON", "TÄHE / KÕRTS")  # a compound over two lines
    add_image_row(store, "Sheets/Signs@9,0,9,9", "STAR SALOON", "BAAR")
    add_image_row(store, "Sheets/Signs@0,9,9,9", "Eat. Sleep.", "SÖÖ. / MAGA.")  # same line, sign layout
    add_image_row(store, "Sheets/Signs@9,9,9,9", "M", "E", "approved")  # letters abbreviate different words
    add_image_row(store, "Sheets/Signs@18,9,9,9", "M", "P", "wip")
    rep = consistency.check_store(store, decisions=[{"en": "Star Saloon", "et": "Tähekõrts"}], confusable=False,
                                  accepted=[])
    probs = rep.problems()
    bad = store.row_id("Sheets/Signs", "Sheets/Signs@9,0,9,9")
    assert [(f.kind, f.ids) for f in probs] == [("glossary", [bad])]
    assert rep.by_row()[bad][0].startswith("image row: ")
    assert "5 image rows checked, 1 in findings" in rep.summary()
    assert not consistency.check_store(store, decisions=[{"en": "Star Saloon", "et": "Tähekõrts"}],
                                       confusable=False, accepted=[], images=False).problems()


def test_dump_keeps_image_rows_without_their_english(tmp_path):
    store = Store(tmp_path / "s.db")
    add_image_row(store, "Sheets/Signs@0,0,9,9", "PLANK SIGN", "LAUASILT")
    store.db.close()
    m = dbdump.dump(tmp_path / "s.db", tmp_path / "dump")
    assert m["tables"]["image_texts"] == 1
    blob = "".join(p.read_text() for p in (tmp_path / "dump").rglob("*.jsonl"))
    assert "PLANK SIGN" not in blob and "LAUASILT" in blob


# --- the committed export against the recipes that ship (CI: no DB, no game files) -------------------------------


def test_committed_images_json_matches_the_shipped_recipes():
    """Every area images.json lists as in the pack with a recipe text has exactly the words that the shipped
    recipes overlapping it draw: a recipe changed without re-syncing and re-exporting fails here."""
    sys.path.insert(0, str(ROOT / "tools"))
    import image_areas  # noqa: PLC0415
    import image_picks  # noqa: PLC0415

    # (asset, box, words) of every shipped patch: the text areas and the owner's picked E2 renders
    shipped = [(a.asset, b, a.word) for a in image_areas.AREAS if not getattr(a, "owner", ()) and getattr(a, "word", "")
               for b in a.boxes()]
    shipped += [(p["target"], (x, y, x + w, y + h), images_sync.readable(p["text"]))
                for p in image_picks.pieces() for x, y, w, h in [p["area"]]]
    areas = json.loads((ROOT / "data" / "translations" / "images.json").read_text(encoding="utf-8"))["areas"]
    checked = 0
    for key, a in areas.items():
        regs = [im.parse_region(g) for g in [key, *(a.get("regions") or [])]]
        words = {w for asset, b, w in shipped if any(asset == ga and im.overlap(gr, b) for ga, gr in regs)}
        if a["status"] == "in_pack" and a.get("source") == "recipe":
            assert set(a["et"].split(" | ")) == words, key
            checked += 1
        elif words:
            assert a["status"] == "in_pack", f"{key}: a shipped recipe draws {sorted(words)} but it is {a['status']}"
    assert checked >= 20


def test_phrases_check_sees_image_rows():
    sys.path.insert(0, str(ROOT / "tools"))
    import phrases  # noqa: PLC0415

    ps = [{"id": "inn", "en": "Star Inn", "et": "Tähe kõrts", "images": [{"region": "S/b@1,1,1,1", "open": "later"}]}]
    rows_ = [{"key": "S/a@0,0,1,1", "regions": ["S/a@0,0,1,1"], "en": "STAR INN", "et": "TÄHE / KÕRTS",
              "status": "in_pack"},
             {"key": "S/b@1,1,1,1", "regions": ["S/b@1,1,1,1"], "en": "The Star Inn", "et": "BAAR", "status": "wip"},
             {"key": "S/c@2,2,1,1", "regions": [], "en": "STAR INN", "et": "PUB", "status": "approved"},
             {"key": "S/d@3,3,1,1", "regions": [], "en": "STAR INN", "et": None, "status": "keep"}]
    diffs = phrases.check_rows(ps, rows_)
    assert [(d.where, d.open) for d in diffs] == [("image row S/b@1,1,1,1 (wip)", "later"),
                                                  ("image row S/c@2,2,1,1 (approved)", "")]


def test_art_tokens_are_stored_as_shown_and_other_characters_are_rejected(imgdir, tmp_path, monkeypatch, capsys):  # noqa: F811
    assert images_sync.readable("ｊga on elu parem. / Elu on parem. Ｊ") == "Jojaga on elu parem. / Elu on parem. Joja."
    assert images_sync.bad_chars("Õun „hea“ – …") == [] and images_sync.bad_chars("ｊx Ж") == ["Ж", "ｊ"]
    rec = images_sync.Recipes(words={"Text_go-label.png": "ｊ MINE"})
    store, res = synced(imgdir, tmp_path / "s.db", rec=rec)
    assert rows(store)[GO]["et"] == "Joja MINE" and res.bad_chars == []
    monkeypatch.setattr(images_sync, "load_recipes", lambda e2=True: images_sync.Recipes(words={"Text_go-label.png": "MÏNЕ"}))
    args = ["--db", str(tmp_path / "s.db"), "--images", str(imgdir[0]), "--textures", str(imgdir[1])]
    images_sync.main(args)  # written (the mirror shows what the recipe draws) but reported
    assert "bad characters" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        images_sync.main([*args, "--check"])


def test_committed_image_texts_have_only_estonian_characters():
    areas = json.loads((ROOT / "data" / "translations" / "images.json").read_text(encoding="utf-8"))["areas"]
    assert {k: images_sync.bad_chars(a.get("et")) for k, a in areas.items() if images_sync.bad_chars(a.get("et"))} == {}


def test_hyphenated_line_breaks_are_one_word():
    assert consistency.image_loose("Kal- / maar") == consistency.image_loose("Kalmaar") == "kalmaar"
    assert consistency.image_joined("ZUZU / LINNA") == "ZUZULINNA"


def test_phrases_leave_a_region_listed_by_area_to_the_recipe_check():
    sys.path.insert(0, str(ROOT / "tools"))
    import phrases  # noqa: PLC0415

    ps = [{"id": "motto", "en": "Join in", "et": "Liitu", "images": [{"region": "S/p@0,0,9,9", "area": "e2-panel"}]}]
    row = {"key": "S/p@0,0,9,9", "regions": ["S/p@0,0,9,9"], "en": "Join in / work", "et": "töö", "status": "approved"}
    assert phrases.check_rows(ps, [row]) == []
    assert len(phrases.check_rows([{**ps[0], "images": []}], [row])) == 1


# --- source hashes: the same complete set on every machine ---------------------------------------------------------


def test_images_json_lists_every_region_and_update_check_tracks_them(tmp_path):
    from sdvet import update_check

    store = Store(tmp_path / "s.db")
    images_sync.sync_rows(store, {("Maps/fall_x", "Maps/fall_x@1,1,4,4"): {
        "asset": "Maps/fall_x", "key": "Maps/fall_x@1,1,4,4", "en": "SIGN", "et": "SILT", "status": "in_pack",
        "source": "recipe", "regions": json.dumps(["Maps/fall_x@1,1,4,4", "Maps/winter_x@1,1,4,5"]), "why": "[]"}})
    images = translations.image_data(store)
    assert images["areas"]["Maps/fall_x@1,1,4,4"]["regions"] == ["Maps/winter_x@1,1,4,5"]
    areas, sheets = update_check.tracked([{"action": "Load", "target": "Minigames/Whole", "area": None}], images)
    assert areas == {"Maps/fall_x@1,1,4,4", "Maps/winter_x@1,1,4,5"}
    assert {"Maps/fall_x", "Maps/winter_x", "Minigames/Whole"} <= sheets


def test_whole_sheet_loads_match_make_textures():
    import re

    from sdvet import update_check

    src = (ROOT / "tools" / "make_textures.py").read_text(encoding="utf-8")
    loads = set(re.findall(r'save\([^\n]*"(\w+/\w+)", "Load"\)', src))
    assert loads and loads == set(update_check.WHOLE_SHEETS)


def test_committed_source_hashes_cover_every_area():
    """The committed hashes have every region images.json lists and every area a shipped text recipe draws over
    (made from the recipes, not from a machine's generated textures.json)."""
    from sdvet import update_check

    hashes = json.loads((ROOT / "data" / "translations" / "source-hashes.json").read_text(encoding="utf-8"))
    images = json.loads((ROOT / "data" / "translations" / "images.json").read_text(encoding="utf-8"))
    want = {r for k, a in images["areas"].items() for r in [k, *a.get("regions", [])]}
    want |= {update_check.area_id(p["target"], p["area"]) for p in im.recipe_patches()[0] if p.get("id")}
    assert want - set(hashes["areas"]) == set()
    assert {update_check.parse_area(a)[0] for a in want} | set(update_check.WHOLE_SHEETS) <= set(hashes["images"])
