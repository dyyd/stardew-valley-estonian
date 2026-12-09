"""Images tab of the review tool (sdvet.review.images, issue #73): status derivation, phase page parsing, cards,
the feedback API and decisions.json sync. Invented areas and texts only (never game text or art)."""

import json
import re
import threading
import urllib.error
import urllib.request

import pytest

from sdvet.db import Store
from sdvet.review import images as im
from sdvet.review.server import make_server

A = "Sheets/Signs"
INVENTORY = {"regions": [
    # one sign on two seasonal sheets (identical transcriptions: one card)
    {"id": "Maps/spring_village@10,10,20,8", "asset": "Maps/spring_village", "rect": [10, 10, 20, 8],
     "crops": {"en": "spring.en.png", "de-DE": "spring.de-DE.png"}},
    {"id": "Maps/fall_village@10,10,20,8", "asset": "Maps/fall_village", "rect": [10, 10, 20, 8],
     "crops": {"en": "fall.en.png"}},
    {"id": f"{A}@0,0,10,5", "asset": A, "rect": [0, 0, 10, 5], "crops": {"en": "a.en.png"}},
    {"id": f"{A}@40,0,10,5", "asset": A, "rect": [40, 0, 10, 5], "crops": {"en": "b.en.png"}},
    {"id": f"{A}@80,0,10,5", "asset": A, "rect": [80, 0, 10, 5], "crops": {"en": "c.en.png"}},
    {"id": f"{A}@0,40,10,5", "asset": A, "rect": [0, 40, 10, 5], "crops": {}},
    {"id": f"{A}@40,40,10,5", "asset": A, "rect": [40, 40, 10, 5], "crops": {}},
    {"id": f"{A}@80,40,10,5", "asset": A, "rect": [80, 40, 10, 5], "crops": {}},
]}
SIGN = {"kind": "text", "phase": "C", "what": "village sign: plank", "en": "PLANK", "et": "LAUD", "fit": "fits"}
TX = {
    "Maps/spring_village@10,10,20,8": SIGN, "Maps/fall_village@10,10,20,8": SIGN,
    f"{A}@0,0,10,5": {"kind": "text", "phase": "A", "what": "shipped label", "en": "GO", "et": "MINE"},
    f"{A}@40,0,10,5": {"kind": "text", "phase": "D", "what": "candidate label", "en": "STOP", "et": "SEIS",
                       "fit": "owner", "alternatives": ["PEATU"]},
    f"{A}@80,0,10,5": {"kind": "brand", "phase": "D", "what": "brand mark", "en": "ZED"},
    f"{A}@0,40,10,5": {"kind": "decorative", "phase": "D", "what": "flowers", "en": ""},
    f"{A}@40,40,10,5": {"kind": "text", "phase": "D", "what": "lonely label", "en": "HUSH", "et": "VAIT"},
    f"{A}@80,40,10,5": {"kind": "text", "phase": "D", "what": "deferred label", "en": "WAIT", "et": "OOTA"},
}
DECISIONS = {"_doc": "test", "decisions": {
    "Maps/fall_village@10,10,20,8": {"label": "Plank", "text": "LAUD", "action": "translate", "decided": "2026-01-02"},
    "brand mark": {"label": "brand mark", "text": "", "action": "keep", "decided": "2026-01-03"},
}}
E2_HTML = f"""<h2 id=g0>{A}</h2>
<div class='area' id='r-Maps/spring_village@10,10,20,8'><b>PLANK</b> <span class='badge st-fits'>fits</span>
 <span class=muted>Maps/spring_village@10,10,20,8 · proposed</span><div class=row>
 <figure><img src="g00a00.en.png" alt=""><figcaption>English<br>line heights 5 px</figcaption></figure>
 <figure><img src="g00a00.clean.png" alt=""><figcaption>clean base</figcaption></figure>
 <figure><img src="g00a00.c0.png" alt=""><figcaption><b>LAUD</b> — <span class=ok>fits</span><br>x</figcaption></figure>
 <figure><img src="g00a00.c1.png" alt=""><figcaption><b>PLANKUD</b> — <span class=warn>does not fit: 3 px outside</span>
 </figcaption></figure></div></div>
<div class='area' id='r-{A}@80,40,10,5'><b>WAIT</b> <span class='badge st-deferred'>deferred</span>
 <span class=muted>{A}@80,40,10,5</span><div class=row>
 <figure><img src="g00a01.c0.png" alt=""><figcaption><b>OOTA</b></figcaption></figure></div></div>"""
E2_REPORT = {"areas": [
    {"region": "Maps/spring_village@10,10,20,8", "status": "fits", "approved": "LAUD",
     "options": [{"text": "LAUD", "fits": True}, {"text": "PLANKUD", "fits": False}]},
    {"region": f"{A}@80,40,10,5", "status": "deferred", "options": [{"text": "OOTA"}]},
]}
D_HTML = f"""<h2>Waiting</h2><div class=area><b>STOP</b><div class=muted>{A}@40,0,10,5</div><div class=row>
<figure><img src="cand00.en.png" alt=""><figcaption>English</figcaption></figure>
<figure><img src="cand00.c0.png" alt=""><figcaption>SEIS <span class=warn>(no letter for S (red box))</span></figcaption></figure>
<figure><img src="cand00.de-DE.png" alt=""><figcaption>official de-DE</figcaption></figure></div></div>
<div class=area><b>go-label</b> → <b>MINE</b><div class=muted>{A} [0, 0, 10, 5]; shipped</div><div class=row>
<figure><img src="go-label.et.png" alt=""><figcaption>Estonian (shipped)</figcaption></figure></div></div>"""
TEXTURES = [{"file": "Text_go-label.png", "target": A, "action": "EditImage", "area": [1, 1, 8, 3]},
            {"file": "LanguageButton.png", "target": None, "action": "Load", "area": None}]


@pytest.fixture
def imgdir(tmp_path, monkeypatch):
    # what ships comes from the recipes (never textures.json): the fixture's recipes are TEXTURES
    monkeypatch.setattr(im, "recipe_patches", lambda: ([dict(t) for t in TEXTURES], "from the recipes"))
    monkeypatch.delenv(im.PAGES_ENV, raising=False)
    monkeypatch.setattr(im, "DEFAULT_PAGES", ())
    d = tmp_path / "images"
    (d / "crops").mkdir(parents=True)
    (d / "inventory.json").write_text(json.dumps(INVENTORY))
    (d / "transcriptions.json").write_text(json.dumps(TX))
    (d / "decisions.json").write_text(json.dumps(DECISIONS))
    (d / "crops" / "spring.en.png").write_bytes(b"\x89PNG fake")
    for page, html in (("E2", E2_HTML), ("D", D_HTML)):
        (d / "previews" / page).mkdir(parents=True)
        (d / "previews" / page / "index.html").write_text(html)
        (d / "previews" / page / "g00a00.c0.png").write_bytes(b"\x89PNG fake")
        for src in re.findall(r'src="([^"]+)"', html):  # every render the page names is on disk
            (d / "previews" / page / src).write_bytes(b"\x89PNG fake")
    (d / "previews" / "E2" / "report.json").write_text(json.dumps(E2_REPORT))
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "textures.json").write_text(json.dumps(TEXTURES))
    (pack / "Text_go-label.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "secret.png").write_bytes(b"no")
    return d, pack / "textures.json"


def imageset(imgdir):
    d, tex = imgdir
    return im.ImageSet(d, textures=tex, approved=d.parent / "fps.json", releases=d.parent / "releases")


def by_id(cards):
    return {c["id"]: c for c in cards}


# --- status ---------------------------------------------------------------------------------------------------


def dec(action, reviewer="owner-review", choice=None, text="X"):
    return {"action": action, "reviewer": reviewer, "choice": choice, "text": text, "created": "2026-01-01"}


@pytest.mark.parametrize("facts, status", [
    ({}, "todo"),
    ({"shipped": ["Text_a.png"], "decision": dec("defer")}, "in_pack"),  # what ships wins
    ({"kind": "done"}, "in_pack"),
    ({"kind": "brand"}, "keep"),
    ({"kind": "keep", "candidates": ["E2"]}, "keep"),
    ({"decision": dec("keep", reviewer="decisions.json")}, "keep"),
    ({"decision": dec("keep")}, "keep"),
    ({"decision": dec("defer")}, "deferred"),
    ({"e2": "deferred", "candidates": ["E2"]}, "deferred"),
    ({"e2": "deferred", "decision": dec("approve", reviewer="decisions.json")}, "deferred"),  # E2 is newer
    ({"e2": "deferred", "decision": dec("approve", choice={"file": "c0.png"})}, "approved"),  # the tool is newest
    ({"e2_approved": ["LAUD"], "candidates": ["E2"]}, "approved"),
    ({"decision": dec("approve", reviewer="decisions.json")}, "approved"),
    ({"decision": dec("approve", reviewer="decisions.json"), "not_fitting": True}, "wip"),
    ({"decision": dec("approve", reviewer="decisions.json"), "e2": "shorter"}, "wip"),
    ({"decision": dec("approve"), "e2": "owner"}, "wip"),
    ({"decision": dec("pending", reviewer="decisions.json")}, "wip"),
    ({"decision": dec("approve", choice={"file": "c0.png"}), "open_changes": True}, "wip"),
    ({"e2_approved": ["LAUD"], "open_changes": True}, "wip"),
    ({"candidates": ["D"]}, "wip"),
    ({"fit": "owner"}, "wip"),
])
def test_derive_status(facts, status):
    got, why = im.derive_status(facts)
    assert got == status
    assert why and all(isinstance(w, str) for w in why)


# --- pages and cards ------------------------------------------------------------------------------------------


def test_parse_page_reads_areas_figures_and_fit():
    m = im.parse_page(E2_HTML, "E2")
    a, b = m["areas"]
    assert a["anchor"] == "r-Maps/spring_village@10,10,20,8"
    assert a["regions"] == ["Maps/spring_village@10,10,20,8"]
    assert a["status"] == "fits"
    assert [(i["role"], i["label"], i["fits"]) for i in a["images"]] == [
        ("en", "English", None), ("clean", "clean base", None), ("candidate", "LAUD", True),
        ("candidate", "PLANKUD", False)]
    assert b["status"] == "deferred"
    d = im.parse_page(D_HTML, "D")["areas"]
    assert d[0]["anchor"] == "" and [i["role"] for i in d[0]["images"]] == ["en", "candidate", "official"]
    assert d[1]["boxes"] == [[A, 0, 0, 10, 5]] and d[1]["images"][0]["role"] == "shipped"


def test_manifest_json_wins_over_the_html(imgdir):
    d, _ = imgdir
    (d / "previews" / "D" / "manifest.json").write_text(json.dumps({"version": 1, "areas": [
        {"anchor": "x", "regions": [f"{A}@40,40,10,5"], "images": [
            {"file": "m.png", "role": "candidate", "label": "VAIT", "fits": True}]}]}))
    (d / "previews" / "D" / "m.png").write_bytes(b"\x89PNG fake")
    c = by_id(im.build_cards(imageset(imgdir).load()))[f"{A}@40,40,10,5"]
    assert c["status"] == "wip" and c["phases"] == ["D"]
    assert c["images"]["groups"][0]["images"][0]["src"] == "/img/page/D/m.png"


def test_cards_group_copies_and_derive_status_from_the_sources(imgdir):
    cards = by_id(im.build_cards(imageset(imgdir).load()))
    assert f"{A}@0,40,10,5" not in cards  # decorative
    assert len(cards) == 6
    sign = cards["Maps/spring_village@10,10,20,8"]
    assert sign["regions"] == ["Maps/spring_village@10,10,20,8", "Maps/fall_village@10,10,20,8"]
    assert [i["src"] for i in sign["images"]["en"]] == ["/img/crops/spring.en.png", "/img/crops/fall.en.png"]
    assert sign["status"] == "approved" and sign["why"] == ["E2 report: owner approved a render"]
    assert [i["label"] for i in sign["images"]["current"]] == ["approved on E2: LAUD"]
    assert "E2" in sign["phases"] and "C" in sign["phases"]
    shipped = cards[f"{A}@0,0,10,5"]
    assert shipped["status"] == "in_pack" and "Text_go-label.png" in shipped["why"][0]
    assert shipped["images"]["current"][0]["src"] == "/img/pack/Text_go-label.png"
    assert shipped["images"]["current"][0]["scale"] == 4
    assert any(i["role"] == "shipped" for g in shipped["images"]["groups"] for i in g["images"])  # by its box
    assert cards[f"{A}@40,0,10,5"]["status"] == "wip"  # candidates on D
    assert cards[f"{A}@80,0,10,5"]["status"] == "keep"
    assert cards[f"{A}@40,40,10,5"]["status"] == "todo"
    assert cards[f"{A}@80,40,10,5"]["status"] == "deferred"
    assert im.counts(list(cards.values())) == {"in_pack": 1, "approved": 1, "wip": 1, "deferred": 1, "keep": 1,
                                               "todo": 1}


def _png(w: int, h: int) -> bytes:
    """A PNG header with the given size (enough for png_size; the review tool never decodes the image)."""
    return b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + w.to_bytes(4, "big") + h.to_bytes(4, "big") + b"\x08\x06\x00\x00\x00"


def test_png_size_reads_the_header(tmp_path):
    (tmp_path / "a.png").write_bytes(_png(400, 655))
    (tmp_path / "b.png").write_bytes(b"\x89PNG fake")
    assert im.png_size(tmp_path / "a.png") == (400, 655)
    assert im.png_size(tmp_path / "b.png") is None and im.png_size(tmp_path / "nope.png") is None


def test_source_areas_go_original_clean_alternatives_with_the_active_one_marked(imgdir):
    d, _ = imgdir
    (d / "clean").mkdir()
    (d / "clean" / "Maps_fall_village@10,10,20,8.png").write_bytes(b"\x89PNG fake")  # tools/image_clean.py
    cards = by_id(im.build_cards(imageset(imgdir).load()))
    sign = cards["Maps/spring_village@10,10,20,8"]
    spring, fall = sign["areas"]
    assert (spring["label"], fall["label"]) == ("spring", "fall")
    assert spring["original"]["src"] == "/img/crops/spring.en.png" and spring["original"]["scale"] == 4
    # the clean base of the page that shows it, else the file tools/image_clean.py wrote
    assert [c["src"] for c in spring["clean"]] == ["/img/page/E2/g00a00.clean.png"]
    assert [(c["src"].split("/")[2], c["file"], c["scale"]) for c in fall["clean"]] == [
        ("clean", "Maps_fall_village@10,10,20,8.png", 4)]
    assert imageset(imgdir).roots()["clean"] == d / "clean"  # served under /img/clean/
    assert not sign["clean_missing"]
    assert [(a["label"], a["state"]) for a in spring["alternatives"]] == [("LAUD", "approved on E2"), ("PLANKUD", "")]
    assert [a["label"] for a in spring["active"]] == ["approved on E2"]
    assert fall["alternatives"] == [] and fall["active"] == []
    # in pack: the pack's patch is what is shown; the shipped page render is one of the alternatives
    shipped = cards[f"{A}@0,0,10,5"]
    (a,) = shipped["areas"]
    assert [(i["src"], i["state"]) for i in a["active"]] == [("/img/pack/Text_go-label.png", "in pack")]
    assert [(i["page"], i["state"]) for i in a["alternatives"]] == [("D", "shipped render")]
    assert shipped["clean_missing"] and a["clean"] == []
    assert cards[f"{A}@40,40,10,5"]["areas"][0]["original"] is None  # no crop


def test_in_pack_without_a_built_pack_shows_the_shipped_render(imgdir):
    _, tex = imgdir
    (tex.parent / "Text_go-label.png").unlink()  # the pack is not built on this machine
    (a,) = by_id(im.build_cards(imageset(imgdir).load()))[f"{A}@0,0,10,5"]["areas"]
    assert [(i["src"], i["state"]) for i in a["active"]] == [("/img/page/D/go-label.et.png", "in pack")]
    assert a["alternatives"][0]["state"] == "in pack"


def test_a_whole_sheet_load_shows_the_region_cut_from_the_packs_sheet(imgdir, monkeypatch):
    """Minigames/TitleButtons ships as one whole-sheet PNG (no area), so its cards had no Estonian image."""
    d, tex = imgdir
    inv = json.loads((d / "inventory.json").read_text())
    inv["regions"].append({"id": "Minigames/Buttons@20,30,10,6", "asset": "Minigames/Buttons", "rect": [20, 30, 10, 6],
                           "crops": {"en": "btn.en.png"}})
    (d / "inventory.json").write_text(json.dumps(inv))
    tx = json.loads((d / "transcriptions.json").read_text())
    tx["Minigames/Buttons@20,30,10,6"] = {"kind": "done", "what": "buttons", "en": "GO", "et": "MINE"}
    (d / "transcriptions.json").write_text(json.dumps(tx))
    (tex.parent / "Buttons.png").write_bytes(_png(100, 80))
    patches = [*TEXTURES, {"file": "Buttons.png", "target": "Minigames/Buttons", "action": "Load", "area": None}]
    monkeypatch.setattr(im, "recipe_patches", lambda: ([dict(t) for t in patches], "from the recipes"))
    card = by_id(im.build_cards(imageset(imgdir).load()))["Minigames/Buttons@20,30,10,6"]
    assert card["status"] == "in_pack"
    (act,) = card["areas"][0]["active"]
    assert act["src"] == "/img/pack/Buttons.png" and act["crop"] == [20, 30, 10, 6] and act["sheet"] == [100, 80]


def test_recipe_patches_include_the_whole_sheet_loads():
    from sdvet.update_check import WHOLE_SHEETS

    patches, _ = im.recipe_patches()
    if not patches:
        pytest.skip("tools need Pillow")
    loads = {p["target"]: p["file"] for p in patches if p["action"] == "Load"}
    assert loads == {s: s.split("/")[-1] + ".png" for s in WHOLE_SHEETS}
    assert loads["Minigames/TitleButtons"] == "TitleButtons.png"


@pytest.mark.parametrize("a, b, same", [
    ("Gold letter on coin icon (small)", "Gold letter on coin icon (MobileAtlas)", True),
    ("SquidFest sign, word 1", "SquidFest sign, word 2", True),
    ("day1-hint-a", "day1-hint-b", True),
    ("Movie poster", "Movie poster subtitle", False),
    ("Shop SALE tag", "Shop shelf tag", False),
])
def test_family_key(a, b, same):
    assert (im.family_key(a) == im.family_key(b)) is same


def test_families_join_variants_and_seasonal_copies():
    def card(cid, label, regions=None):
        return {"id": cid, "label": label, "title": label, "regions": regions or [cid]}

    cards = [card("S/a@0,0,1,1", "Coin letter (small)"), card("S/b@0,0,1,1", "Coin letter (large)"),
             card("Maps/fall_x@1,1,4,4", "sign", ["Maps/fall_x@1,1,4,4", "Maps/spring_x@1,1,4,4"]),
             card("Maps/winter_x@1,1,4,4", "sign (winter has snow)"), card("S/c@5,5,1,1", "lonely")]
    im.assign_families(cards)
    fam = {c["id"]: (c["family"], c["family_label"], c["family_size"]) for c in cards}
    assert fam["S/a@0,0,1,1"] == fam["S/b@0,0,1,1"] == ("S/a@0,0,1,1", "Coin letter", 2)
    assert fam["Maps/winter_x@1,1,4,4"][0] == "Maps/fall_x@1,1,4,4"
    assert fam["S/c@5,5,1,1"] == ("S/c@5,5,1,1", "lonely", 1)


def test_status_comes_from_the_recipes_and_a_stale_textures_json_is_only_noted(imgdir):
    d, tex = imgdir
    tex.write_text(json.dumps([]))  # made before the go-label recipe: the status must not depend on it
    data = im.ImageSet(d, textures=tex).load()
    assert "from the recipes" in data["notes"]
    assert any("stale" in n and "Text_go-label.png" in n for n in data["notes"])
    assert by_id(im.build_cards(data))[f"{A}@0,0,10,5"]["status"] == "in_pack"
    tex.unlink()  # a machine without textures.json derives the same
    assert by_id(im.build_cards(im.ImageSet(d, textures=tex).load()))[f"{A}@0,0,10,5"]["status"] == "in_pack"


def test_a_whole_sheet_load_ships_no_particular_area(imgdir, monkeypatch):
    d, tex = imgdir
    monkeypatch.setattr(im, "recipe_patches", lambda: ([{"file": "Sheet.png", "target": A, "action": "Load",
                                                         "area": None}], "from the recipes"))
    cards = by_id(im.build_cards(im.ImageSet(d, textures=tex).load()))
    assert cards[f"{A}@80,0,10,5"]["status"] == "keep"  # the brand mark on that sheet stays as drawn
    assert cards[f"{A}@0,0,10,5"]["status"] != "in_pack"


def test_pages_default_to_the_newest_copy_and_the_env(imgdir, tmp_path, monkeypatch):
    import os
    import time

    d, tex = imgdir
    export = tmp_path / "export" / "previews" / "E2"
    export.mkdir(parents=True)
    (export / "index.html").write_text("<div class=area id=x><b>new</b></div>")
    later = time.time() + 60
    os.utime(export / "index.html", (later, later))
    monkeypatch.setattr(im, "DEFAULT_PAGES", (tmp_path / "export" / "previews",))
    assert im.ImageSet(d, textures=tex).page_paths()["E2"] == export / "index.html"
    assert im.ImageSet(d, textures=tex).page_paths()["D"] == d / "previews" / "D" / "index.html"
    monkeypatch.setenv(im.PAGES_ENV, str(tmp_path / "export" / "previews"))
    assert set(im.ImageSet(d, textures=tex).page_paths()) == {"E2"}


def test_tool_lists_are_read_without_importing():
    lists = im.module_dicts(im.TOOLS / "image_areas_e.py", ("UNUSABLE", "NOTHING_FITS", "DECIDED_NOT_FITTING"))
    assert all(isinstance(v, dict) and v for v in lists.values())
    sup = im.module_dicts(im.TOOLS / "image_superseded.py", ("SUPERSEDED", "SUPERSEDED_PAGES"))
    assert sup["SUPERSEDED"] and "E2" not in sup["SUPERSEDED_PAGES"] and "clean" not in sup["SUPERSEDED_PAGES"]


def test_a_restarted_card_supersedes_the_options_of_the_older_pages(imgdir):
    data = imageset(imgdir).load()
    card = by_id(im.build_cards(data))[f"{A}@40,0,10,5"]
    assert card["status"] == "wip" and card["current_page"] == "D" and card["superseded"] == 0
    data["superseded"] = {"SUPERSEDED": {f"{A}@40,0,10,5": "restarted"}, "SUPERSEDED_PAGES": ("E", "D")}
    card = by_id(im.build_cards(data))[f"{A}@40,0,10,5"]
    # one concept: the D options are superseded like an older round's (shown only with "Include old rounds")
    alts = card["areas"][0]["alternatives"]
    assert alts and all(i["superseded"] for i in alts if i["page"] == "D") and card["superseded"] == len(alts)
    assert card["current_page"] is None  # D is not the card's current round any more
    assert "earlier renders superseded: restarted" in card["flags"]


# --- decisions.json -------------------------------------------------------------------------------------------


def test_import_decisions_is_idempotent_and_maps_labels(imgdir, tmp_path):
    d, _ = imgdir
    store = Store(tmp_path / "s.db")
    fb = im.Feedback(store.db)
    cards = im.build_cards(imageset(imgdir).load())
    assert im.import_decisions(fb, d / "decisions.json", cards) == 2
    assert im.import_decisions(fb, d / "decisions.json", cards) == 0
    rows = fb.by_area()
    assert rows["Maps/spring_village@10,10,20,8"][0]["action"] == "approve"
    assert rows[f"{A}@80,0,10,5"][0]["action"] == "keep"  # keyed by its label
    assert all(not r["open"] for rs in rows.values() for r in rs)  # imported decisions are not open feedback


# --- the server -----------------------------------------------------------------------------------------------


@pytest.fixture
def srv(imgdir, tmp_path):
    db = tmp_path / "strings.db"
    Store(db).db.close()
    box, ready = {}, threading.Event()

    def run():
        box["server"] = make_server(db, port=0, imageset=imageset(imgdir))
        ready.set()
        box["server"].serve_forever()

    threading.Thread(target=run, daemon=True).start()
    assert ready.wait(10)
    base = f"http://127.0.0.1:{box['server'].server_address[1]}"

    def call(path, body=None):
        req = urllib.request.Request(base + path, json.dumps(body).encode() if body is not None else None,
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                raw = r.read()
                return r.status, json.loads(raw) if r.headers["Content-Type"].startswith("application/json") else raw
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    yield call, imgdir[0], db
    box["server"].shutdown()
    box["server"].server_close()


def test_listing_page_and_images(srv):
    call, d, _ = srv
    st, page = call("/images")
    assert st == 200 and b"Eesti keel: images" in page
    st, res = call("/api/images")
    assert st == 200 and res["total"] == 6 and sum(res["counts"].values()) == 6
    assert res["pages"] == ["E2", "D"]
    st, res = call("/api/images?status=wip")
    assert [c["id"] for c in res["cards"]] == [f"{A}@40,0,10,5"]
    assert call("/api/images?q=peatu")[1]["cards"][0]["id"] == f"{A}@40,0,10,5"  # alternatives are searched
    assert call("/api/images?sheet=Maps/fall_village")[1]["cards"][0]["id"] == "Maps/spring_village@10,10,20,8"
    assert call("/api/images?phase=E2&limit=0")[1]["cards"] == []
    assert len(call("/api/images?phase=E2")[1]["cards"]) == 2
    assert call("/img/crops/spring.en.png") == (200, b"\x89PNG fake")
    assert call("/img/page/E2/g00a00.c0.png")[0] == 200
    assert call("/img/page/E2/index.html")[0] == 200  # the old page, for the card's link
    assert call("/img/pack/Text_go-label.png")[0] == 200
    for bad in ("/img/crops/../../secret.png", "/img/crops/..%2F..%2Fsecret.png", "/img/page/E2/../../../secret.png",
                "/img/page/Z/x.png", "/img/crops/x.txt", "/img/other/x.png", "/img/pack/textures.jsonx"):
        assert call(bad)[0] == 404, bad


def test_feedback_actions_thread_and_export(srv):
    call, d, db = srv
    stop = f"{A}@40,0,10,5"
    assert call("/api/images/feedback", {"area": stop, "action": "explode"})[0] == 400
    assert call("/api/images/feedback", {"area": "Nope@1,1,1,1", "action": "keep"})[0] == 404
    assert call("/api/images/feedback", {"area": stop, "action": "changes", "text": " "})[0] == 400
    assert call("/api/images/feedback", {"area": stop, "action": "approve"})[0] == 400  # nothing to approve
    assert call("/api/images/feedback", {"area": stop, "action": "approve", "choice": "c0"})[0] == 400

    st, res = call("/api/images/feedback", {"area": stop, "action": "changes", "text": "the S is too thin"})
    assert st == 200 and res["card"]["status"] == "wip" and res["card"]["open"] == 1
    assert res["decisions_written"] == 0
    call("/api/images/feedback", {"area": stop, "action": "comment", "text": "or use PEATU"})
    st, res = call("/api/images/feedback?open=1")
    (area,) = res["areas"]
    assert area["area"] == stop and [i["action"] for i in area["items"]] == ["changes", "comment"]
    assert area["pages"][0]["page"] == "D"

    choice = {"page": "D", "file": "cand00.c0.png", "label": "SEIS"}
    st, res = call("/api/images/feedback", {"area": stop, "action": "approve", "choice": choice})
    card = res["card"]
    assert card["status"] == "approved" and card["images"]["current"][0]["src"] == "/img/page/D/cand00.c0.png"
    (area_,) = card["areas"]
    assert [(a["file"], a["state"]) for a in area_["alternatives"]] == [("cand00.c0.png", "picked")]
    assert area_["active"][0]["src"] == "/img/page/D/cand00.c0.png"
    # the pick is a decision in the DB: a restarted tool shows it again
    fresh = by_id(im.Images(Store(db).db, im.ImageSet(d, textures=d.parent / "pack" / "textures.json"),
                            sync_decisions=False).cards())[stop]
    assert fresh["areas"][0]["alternatives"][0]["state"] == "picked"
    assert res["decisions_written"] == 1
    thread = card["feedback"]
    assert [f["action"] for f in thread] == ["changes", "comment", "approve"]
    assert thread[0]["resolution"] == "superseded by approve" and not thread[0]["open"]
    assert thread[1]["open"] and thread[2]["open"]  # comments stay open; the approval waits for an agent
    assert all(f["created"] for f in thread)

    written = json.loads((d / "decisions.json").read_text())["decisions"]
    assert written[stop]["text"] == "SEIS" and written[stop]["action"] == "translate"
    assert written[stop]["feedback_id"] == thread[2]["id"]
    assert written["brand mark"]["action"] == "keep"  # existing entries are kept
    assert list(d.glob("decisions.json.bak-*"))

    # keep English replaces the approval (also in decisions.json, under the same key)
    st, res = call("/api/images/feedback", {"area": stop, "action": "keep"})
    assert res["card"]["status"] == "keep"
    assert json.loads((d / "decisions.json").read_text())["decisions"][stop]["action"] == "keep"
    st, res = call("/api/images/feedback", {"area": stop, "action": "defer"})
    assert res["card"]["status"] == "deferred" and res["decisions_written"] == 0

    # agents: reply and resolve
    comment = thread[1]["id"]
    assert call("/api/images/reply", {"area": stop, "text": "drew a thicker S", "by": "agent-x"})[0] == 200
    assert call("/api/images/resolve", {"id": comment, "by": ""})[0] == 400
    assert call("/api/images/resolve", {"id": comment, "by": "agent-x", "note": "done"}) == (200, {"resolved": comment})
    assert call("/api/images/resolve", {"id": comment, "by": "agent-x"})[0] == 404  # already closed
    items = call("/api/images/feedback?open=1")[1]["areas"][0]["items"]
    assert [i["action"] for i in items] == ["defer"]  # replies are never open items
    assert call("/api/images/decisions")[1]["decisions"][stop]["action"] == "keep"


def test_cli_export_resolve_and_decisions(srv, imgdir, capsys):
    call, d, db = srv
    call("/api/images/feedback", {"area": f"{A}@40,40,10,5", "action": "changes", "text": "bigger"})
    tex = str(imgdir[1])
    im.main(["export", "--open", "--db", str(db), "--images", str(d), "--textures", tex])
    out = json.loads(capsys.readouterr().out)
    assert [a["area"] for a in out] == [f"{A}@40,40,10,5"]
    fid = out[0]["items"][0]["id"]
    im.main(["resolve", str(fid), "--by", "agent-y", "--db", str(db), "--images", str(d), "--textures", tex])
    assert json.loads(capsys.readouterr().out) == {"resolved": fid}
    im.main(["export", "--open", "--db", str(db), "--images", str(d), "--textures", tex])
    assert json.loads(capsys.readouterr().out) == []
    im.main(["status", "--db", str(db), "--images", str(d), "--textures", tex])
    assert sum(json.loads(capsys.readouterr().out).values()) == 6
    im.main(["decisions-json", "--db", str(db), "--images", str(d), "--textures", tex])
    assert json.loads(capsys.readouterr().out)["written"] == 0


def test_manifest_tool_round_trips_and_a_stale_manifest_is_ignored(imgdir):
    import importlib.util
    import os

    d, _ = imgdir
    spec = importlib.util.spec_from_file_location("image_manifest", im.TOOLS / "image_manifest.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert tool.write(d / "previews" / "E2") == 2
    page = d / "previews" / "E2" / "index.html"
    assert im.page_manifest("E2", page)["areas"] == im.parse_page(E2_HTML, "E2")["areas"]
    (d / "previews" / "E2" / "manifest.json").write_text(json.dumps({"areas": []}))
    st = page.stat()
    os.utime(page, (st.st_atime, st.st_mtime + 10))  # the page was rewritten after the manifest
    assert len(im.page_manifest("E2", page)["areas"]) == 2


# --- fingerprints and the last release (issue #81) ---------------------------------------------------------------

GO = f"{A}@1,1,8,3"  # the piece key of Text_go-label.png


def built_fps(pack, fingerprint="b" * 16):
    from sdvet import image_fingerprints as fp
    (pack / fp.BUILT).write_text(json.dumps({"version": 1, "areas": {GO: {
        "card": f"{A}@0,0,10,5", "file": "Text_go-label.png", "fingerprint": fingerprint, "recipe": "r",
        "engine": "e", "fonts": "f", "source": "s", "status": "changed", "causes": ["recipe change (tools/x.py)"]}}}))


def test_a_rebuild_that_differs_needs_review_and_approving_it_stores_the_fingerprint(imgdir, tmp_path):
    from sdvet import image_fingerprints as fp
    d, tex = imgdir
    built_fps(tex.parent)
    fp.save({GO: {"card": f"{A}@0,0,10,5", "fingerprint": "a" * 16}}, d.parent / "fps.json")
    store = Store(tmp_path / "s.db")
    images = im.Images(store.db, imageset(imgdir), sync_decisions=False)
    card = by_id(images.cards())[f"{A}@0,0,10,5"]
    assert card["status"] == "wip" and "rebuild differs" in card["why"][0] and "recipe change" in card["why"][0]
    assert card["fingerprints"][0]["status"] == "changed"
    st, res = images.save({"area": f"{A}@0,0,10,5", "action": "approve",
                           "choice": {"page": "pack", "file": "Text_go-label.png", "label": "rebuild"}})
    assert st == 200 and res["fingerprints_approved"] == [GO]
    assert fp.db_load(store.db)[GO]["fingerprint"] == "b" * 16  # the DB is the source of truth (issue #83)
    assert fp.load(d.parent / "fps.json")[GO]["fingerprint"] == "a" * 16  # the repo's file is never written
    assert res["card"]["status"] == "in_pack"


def test_picking_an_e2_render_stores_its_fingerprints(imgdir, tmp_path):
    from sdvet import image_fingerprints as fp
    d, _ = imgdir
    rep = json.loads((d / "previews" / "E2" / "report.json").read_text())
    rep["areas"][0]["options"][0].update(file="g00a00.c0.png", fingerprints={"Maps/spring_village@10,10,20,8": "c" * 16})
    (d / "previews" / "E2" / "report.json").write_text(json.dumps(rep))
    store = Store(tmp_path / "s.db")
    images = im.Images(store.db, imageset(imgdir), sync_decisions=False)
    st, res = images.save({"area": "Maps/spring_village@10,10,20,8", "action": "approve",
                           "choice": {"page": "E2", "file": "g00a00.c0.png", "label": "LAUD"}})
    assert st == 200 and res["fingerprints_approved"] == ["Maps/spring_village@10,10,20,8"]
    assert not (d.parent / "fps.json").exists()
    rec = fp.db_load(store.db)["Maps/spring_village@10,10,20,8"]
    assert rec["fingerprint"] == "c" * 16 and rec["card"] == "Maps/spring_village@10,10,20,8"


def test_since_last_release_shows_the_previous_image_next_to_the_new_one(imgdir):
    from sdvet import image_release as ir
    d, tex = imgdir
    built_fps(tex.parent)
    ir.write_manifest("0.1.0", {GO: {"card": f"{A}@0,0,10,5", "file": "Text_go-label.png", "fingerprint": "a" * 16,
                                     "source": "s", "recipe": "r"}}, d.parent / "releases")
    cards = im.build_cards(imageset(imgdir).load())
    rel = by_id(cards)[f"{A}@0,0,10,5"]["release"]
    assert rel["previous"] == "0.1.0" and rel["category"] == "changed"
    p = rel["pieces"][0]
    assert (p["before"], p["after"]) == ("a" * 16, "b" * 16)
    assert p["before_img"] is None and p["after_img"]["src"] == "/img/pack/Text_go-label.png"
    assert [c["id"] for c in im.filter_cards(cards, since="1")] == [f"{A}@0,0,10,5"]
    (d / "releases" / "0.1.0").mkdir(parents=True)
    (d / "releases" / "0.1.0" / "Text_go-label.png").write_bytes(b"\x89PNG old")
    rel = by_id(im.build_cards(imageset(imgdir).load()))[f"{A}@0,0,10,5"]["release"]
    assert rel["pieces"][0]["before_img"]["src"] == "/img/release/0.1.0/Text_go-label.png"


def _report_with(imgdir, **opts):
    """The fixture's E2 report with the files named and extra fields on its first area's options."""
    d, _ = imgdir
    rep = json.loads((d / "previews" / "E2" / "report.json").read_text())
    o0, o1 = rep["areas"][0]["options"]
    o0.update(file="g00a00.c0.png", **opts.get("c0", {}))
    o1.update(file="g00a00.c1.png", **opts.get("c1", {}))
    (d / "previews" / "E2" / "report.json").write_text(json.dumps(rep))
    return d


def test_a_blank_render_is_never_marked_approved_or_picked(imgdir, tmp_path):
    # the approved option's render drew no letters (it errored when the page was made, e.g. Mysterium after #82)
    _report_with(imgdir, c0={"error": "box holds frame pixels", "blank": True})
    sign = by_id(im.build_cards(imageset(imgdir).load()))["Maps/spring_village@10,10,20,8"]
    spring = sign["areas"][0]
    assert [(a["label"], a["state"], a["blank"]) for a in spring["alternatives"]] == [
        ("LAUD", "", True), ("PLANKUD", "", False)]
    assert spring["active"] == [] and sign["texts"]["approved"] is None
    assert "E2 report: owner approved a render" not in sign["why"]  # (the text decision in decisions.json stays)
    # it cannot be picked either
    images = im.Images(Store(tmp_path / "s.db").db, imageset(imgdir), sync_decisions=False)
    st, res = images.save({"area": "Maps/spring_village@10,10,20,8", "action": "approve",
                           "choice": {"page": "E2", "file": "g00a00.c0.png", "label": "LAUD"}})
    assert st == 400 and "blank" in res["error"]


def test_a_pick_of_a_render_that_later_came_out_blank_shows_nothing(imgdir, tmp_path):
    images = im.Images(Store(tmp_path / "s.db").db, imageset(imgdir), sync_decisions=False)
    _report_with(imgdir)
    st, _ = images.save({"area": "Maps/spring_village@10,10,20,8", "action": "approve",
                         "choice": {"page": "E2", "file": "g00a00.c1.png", "label": "PLANKUD"}})
    assert st == 200
    _report_with(imgdir, c1={"error": "broke", "blank": True})  # the page is made again and the render fails
    sign = by_id(images.cards())["Maps/spring_village@10,10,20,8"]
    assert sign["status"] == "wip" and any("blank" in w for w in sign["why"])
    assert sign["images"]["current"] == [] and not any(a["picked"] for a in sign["areas"][0]["alternatives"])


def test_options_their_recipe_replaced_are_superseded_and_a_pick_of_one_reopens_the_card(imgdir, tmp_path):
    # the fixture's area is approved on E2 (LAUD): the unpicked PLANKUD is superseded as a settled card's option
    _report_with(imgdir)
    spring = by_id(im.build_cards(imageset(imgdir).load()))["Maps/spring_village@10,10,20,8"]["areas"][0]
    assert [(a["label"], a["state"], a["superseded"]) for a in spring["alternatives"]] == [
        ("LAUD", "approved on E2", False), ("PLANKUD", "", True)]
    # the owner picked PLANKUD, then asked for a change: the recipe replaced it, the new option LAUD is shown again
    images = im.Images(Store(tmp_path / "s.db").db, imageset(imgdir), sync_decisions=False)
    assert images.save({"area": "Maps/spring_village@10,10,20,8", "action": "approve",
                        "choice": {"page": "E2", "file": "g00a00.c1.png", "label": "PLANKUD"}})[0] == 200
    d = _report_with(imgdir, c1={"superseded": "owner: try another"})
    rep = json.loads((d / "previews" / "E2" / "report.json").read_text())
    rep["areas"][0]["approved"] = ""  # (only the pick settles it now)
    (d / "previews" / "E2" / "report.json").write_text(json.dumps(rep))
    sign = by_id(images.cards())["Maps/spring_village@10,10,20,8"]
    assert [(a["label"], a["picked"], a["superseded"], a["replaced"]) for a in sign["areas"][0]["alternatives"]] == [
        ("LAUD", False, False, ""), ("PLANKUD", True, False, "owner: try another")]
    assert any("replaced" in w for w in sign["why"])
    # the approved text's option replaced by its recipe no longer counts as approved on E2
    _report_with(imgdir, c0={"superseded": "owner: new lettering"})
    sign = by_id(im.build_cards(imageset(imgdir).load()))["Maps/spring_village@10,10,20,8"]
    assert sign["texts"]["approved"] is None


def test_a_staged_rebuild_is_shown_and_approving_it_stores_its_fingerprint(imgdir, tmp_path):
    """make_textures left a differing rebuild in its staging folder (the pack is unchanged): the card shows it next
    to the approved pack image, and "Approve this rebuild" stores its fingerprint in the DB."""
    from sdvet import image_fingerprints as fp
    d, tex = imgdir
    built_fps(tex.parent, "a" * 16)  # the pack: the approved pixels
    staging = tex.parent.parent / ".pack.staging"
    staging.mkdir()
    (staging / "Text_go-label.png").write_bytes((tex.parent / "Text_go-label.png").read_bytes())
    (staging / fp.BUILT).write_text(json.dumps({"version": 1, "areas": {GO: {
        "card": f"{A}@0,0,10,5", "file": "Text_go-label.png", "fingerprint": "c" * 16, "recipe": "r2",
        "status": "changed", "causes": ["recipe change (tools/x.py)"]}}}))
    store = Store(tmp_path / "s.db")
    fp.db_store(store.db, {GO: {"card": f"{A}@0,0,10,5", "fingerprint": "a" * 16, "approved": "2026-01-01",
                                "by": "seed"}})
    images = im.Images(store.db, imageset(imgdir), sync_decisions=False)
    card = by_id(images.cards())[f"{A}@0,0,10,5"]
    x = card["fingerprints"][0]
    assert x["staged"] and x["status"] == "changed" and x["approved"] == "a" * 16 and x["fingerprint"] == "c" * 16
    assert x["img"]["src"] == "/img/staging/Text_go-label.png" and x["approved_img"]["src"] == "/img/pack/Text_go-label.png"
    assert card["status"] == "wip" and "rebuild differs" in card["why"][0]
    assert images.static("staging/Text_go-label.png") is not None
    st, res = images.save({"area": f"{A}@0,0,10,5", "action": "approve",
                           "choice": {"page": "staging", "file": "Text_go-label.png", "label": "rebuild"}})
    assert st == 200 and res["fingerprints_approved"] == [GO]
    rec = fp.db_load(store.db)[GO]
    assert rec["fingerprint"] == "c" * 16 and rec["recipe"] == "r2"
    x = res["card"]["fingerprints"][0]
    assert x["status"] == "approved" and x["pending_install"]  # until make_textures installs it


def test_a_pick_does_not_jump_to_a_replaced_twin_with_the_same_pixels():
    """Two E2 options can draw identical pixels (a replaced option and its newer copy): the picked file stays the
    pick, and a pick whose file is gone resolves to the option that is not replaced."""
    data = {"pages": {"E2": {"report": {"areas": [{"options": [
        {"file": "old.png", "fingerprints": {"k": "x"}, "superseded": "the owner asked for drips"},
        {"file": "new.png", "fingerprints": {"k": "x"}}]}]}}}}
    groups = [{"page": "E2", "anchor": "r-A", "regions": ["A"], "images": [
        {"file": "old.png", "role": "candidate", "label": "L"}, {"file": "new.png", "role": "candidate", "label": "L"}]}]
    pick = {"page": "E2", "file": "new.png", "label": "L", "region": "A", "fingerprints": {"k": "x"}}
    out, note = im.resolve_choice(pick, groups, data)
    assert note is None and out["file"] == "new.png" and "was" not in out
    out, _ = im.resolve_choice(dict(pick, file="renamed.png"), groups, data)
    assert out["file"] == "new.png" and out["was"] == "renamed.png"


def test_options_of_a_round_newer_than_the_pick_stay_pickable():
    """A card picked on an older page (E) that later got options on a newer one (E2: a new clean base) shows those
    options to pick; the older round's unpicked options stay hidden."""
    area = {"alternatives": [
        {"page": "E2", "file": "new.png", "after_pick": True},
        {"page": "E2", "file": "before.png"},  # already there when the owner picked on E: chosen against
        {"page": "E", "file": "picked.png", "state": "picked", "picked": True},
        {"page": "E", "file": "other.png"},
        {"page": "C", "file": "old.png"}]}
    im.mark_superseded([area], settled=True)
    sup = {i["file"]: i["superseded"] for i in area["alternatives"]}
    assert sup == {"new.png": False, "before.png": True, "picked.png": False, "other.png": True, "old.png": True}


def test_nav_counts_the_areas_that_wait_for_the_owner(srv):
    """The tab bar on every page (issue #112): WIP areas wait for the owner; a pick takes the area out."""
    call, _, _ = srv
    st, nav = call("/api/nav")
    assert st == 200 and nav["images"] == {"wip": 1, "deferred": 1, "total": 6}
    choice = {"page": "D", "file": "cand00.c0.png", "label": "SEIS"}
    assert call("/api/images/feedback", {"area": f"{A}@40,0,10,5", "action": "approve", "choice": choice})[0] == 200
    assert call("/api/nav")[1]["images"]["wip"] == 0
    st, page = call("/images")
    assert b'<nav id="nav" data-tab="images">' in page
