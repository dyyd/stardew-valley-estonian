"""The picks that ship (sdvet.pick_store, sdvet.review.images ``sync_picks`` / ``import_e2_approvals``): a pick of an E2
render is resolved to its recipe options for every source area of its card, kept while it is the newest decision and
exported to image-picks.json; the old E2 report's approvals become such picks. Invented sheets and texts only."""

import json

import pytest

from sdvet import image_fingerprints as fp
from sdvet import pick_store
from sdvet.db import Store
from sdvet.review import images as im
from test_pick_fingerprints import FALL_PICK, FORM, FORM_PICK, SEASON_PIECE, SEASON_REGION, SEASONS, SIGN_CARD
from test_pick_fingerprints import world  # noqa: F401 (the fixture)

pytest.importorskip("PIL.Image")


@pytest.fixture
def images(world, tmp_path, monkeypatch):  # noqa: F811
    imageset, content, _ = world
    monkeypatch.setattr(im, "recipe_problems", lambda sources: "")  # invented regions have no recipes in git
    return im.Images(Store(tmp_path / "s.db").db, imageset, sync_decisions=False, content=content)


def season_sources(text="SILT", option=0, recipe=0):
    return [{"region": SEASON_REGION.format(s), "recipe": recipe, "option": option, "text": text} for s in SEASONS]


def report(images):
    return images.set.images / "previews" / "E2" / "report.json"


def test_a_pick_of_an_e2_render_ships_every_season_and_follows_the_newest_decision(images, tmp_path):
    st, res = images.save({"area": SIGN_CARD, "action": "approve", "choice": FALL_PICK})
    assert st == 200 and res["picks"]["stored"][0]["card"] == SIGN_CARD
    rows = pick_store.db_load(images.fb.db)
    assert sorted(rows) == [SIGN_CARD]
    assert sorted(rows[SIGN_CARD]["sources"], key=lambda s: s["region"]) == sorted(season_sources(),
                                                                                  key=lambda s: s["region"])
    assert rows[SIGN_CARD]["by"] == im.REVIEWER
    # the export: canonical, valid, no feedback id, read back as the build reads it
    path = tmp_path / pick_store.FILE
    assert pick_store.export_json(images.fb.db, path) is True
    assert pick_store.validate(path) == []
    assert set(pick_store.load(path)[SIGN_CARD]) == {"picked", "by", "sources"}
    assert pick_store.export_json(images.fb.db, path) is False
    # a later run keeps the row; a newer decision that is not such a pick drops it
    assert images.sync_picks()["kept"] == [SIGN_CARD]
    images.save({"area": SIGN_CARD, "action": "keep"})
    assert pick_store.db_load(images.fb.db) == {}


def test_picks_that_cannot_ship_are_left_out_with_the_reason(images, monkeypatch):
    images.save({"area": FORM, "action": "approve", "choice": FORM_PICK})
    out = images.sync_picks(dry_run=True)
    assert out["stored"] == [] and "only E2 renders" in out["skipped"][FORM]
    images.save({"area": SIGN_CARD, "action": "approve", "choice": FALL_PICK})
    images.save({"area": SIGN_CARD, "action": "changes", "text": "bigger letters"})
    assert images.sync_picks()["skipped"][SIGN_CARD] == "an open change request"
    assert pick_store.db_load(images.fb.db) == {}
    monkeypatch.setattr(im, "recipe_problems", lambda sources: "its recipe has no clean base")
    images.fb.resolve(images.fb.all()[-1]["id"], by="agent")
    assert images.sync_picks()["skipped"][SIGN_CARD] == "its recipe has no clean base"


def test_the_old_e2_reports_approvals_become_picks(images):
    rep = json.loads(report(images).read_text())
    for a in rep["areas"]:
        a["approved"] = "SILT"
    report(images).write_text(json.dumps(rep))
    card = next(c for c in images.cards() if c["id"] == SIGN_CARD)
    assert card["status"] == "approved" and card["why"] == ["E2 report: owner approved a render"]
    dry = images.import_e2_approvals(dry_run=True)
    assert [p["card"] for p in dry["picked"]] == [SIGN_CARD] and dry["ambiguous"] == {}
    assert images.fb.all() == []
    out = images.import_e2_approvals()
    d = im.latest_decision(images.fb.by_area()[SIGN_CARD])
    assert d["reviewer"] == im.E2_IMPORT and d["choice"]["page"] == "E2" and d["choice"]["label"] == "SILT"
    assert pick_store.db_load(images.fb.db)[SIGN_CARD]["by"] == im.E2_IMPORT
    assert {SEASON_PIECE.format(s) for s in ("spring", "summer", "fall")} <= set(fp.db_load(images.fb.db))
    assert images.import_e2_approvals(dry_run=True)["picked"] == [] and out["ambiguous"] == {}


def test_a_second_text_on_the_same_region_ships_its_approved_option(images):
    """A region lettered by two recipes (a sign and its label) is one card: a pick of one ships the other's option
    that the E2 report approved; without one the card does not ship."""
    rep = json.loads(report(images).read_text())
    label = [{"region": SEASON_REGION.format(s), "status": "fits",
              "options": [{"text": "SILDIKE", "fits": True, "file": f"g01a{k:02d}.c0.png",
                           "fingerprints": {f"Maps/{s}_x@6,9,3,1": "00000000000000aa"}}]}
             for k, s in enumerate(SEASONS)]
    report(images).write_text(json.dumps({"areas": rep["areas"] + label}))
    images.save({"area": SIGN_CARD, "action": "approve", "choice": FALL_PICK})
    assert "second text (recipe 1)" in images.sync_picks(dry_run=True)["skipped"][SIGN_CARD]
    for a in label:
        a["approved"] = "SILDIKE"
    report(images).write_text(json.dumps({"areas": rep["areas"] + label}))
    images.save({"area": SIGN_CARD, "action": "approve", "choice": FALL_PICK})
    srcs = pick_store.db_load(images.fb.db)[SIGN_CARD]["sources"]
    assert sorted((s["recipe"], s["text"]) for s in srcs) == [(0, "SILT")] * 4 + [(1, "SILDIKE")] * 4
    assert fp.db_load(images.fb.db)["Maps/fall_x@6,9,3,1"]["fingerprint"] == "00000000000000aa"


@pytest.mark.parametrize("bad", [
    {"version": 1, "cards": {"Maps/x@1,1,1,1": {"sources": []}}},
    {"version": 1, "cards": {"Maps/x@1,1,1,1": {"sources": [{"region": "Maps/x@1,1,1,1", "recipe": 0, "option": -1,
                                                              "text": "A"}]}}},
    {"version": 1, "cards": {"Maps/x@1,1,1,1": {"sources": [{"region": "Maps/x@1,1,1,1", "recipe": 0, "option": 0,
                                                              "text": "A", "en": "B"}]}}},
    {"version": 2, "cards": {}},
])
def test_the_picks_file_is_validated(tmp_path, bad):
    p = tmp_path / pick_store.FILE
    p.write_text(json.dumps(bad))
    assert pick_store.validate(p)
