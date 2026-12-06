from sdvet import glossary
from sdvet.db import Store


def seed(tmp_path):
    s = Store(tmp_path / "g.db")
    rows = [
        ("Strings/Objects", "Pebble_Name", "Glimmer Pebble", {"de": "Glitzerkiesel", "ru": "Блестящий камешек"}, "items"),
        ("Strings/Objects", "Pebble_Description", "A shiny pebble.", {}, "items"),
        ("Strings/Objects", "PebblePot", "Pot of pebbles", {}, "items"),
        ("Strings/Shirts", "Tunic_Name_Female", "Moss Tunic", {}, "items"),
        ("Strings/Furniture", "MossChair", "Moss Chair", {}, "items"),
        ("Data/hats", "7#f5", "Moss Cap", {}, "items"),
        ("Data/hats", "7#f1", "A cap made of moss.", {}, "items"),
        ("Data/Boots", "9#f6", "Moss Boots", {}, "items"),
        ("Data/Boots", "9#f1", "Mossy boots.", {}, "items"),
        ("Strings/Buildings", "Hutch_Name", "Moss Hutch", {}, "ui"),
        ("Strings/Buildings", "Hutch_Description", "A hutch.", {}, "ui"),
        ("Strings/1_6_Strings", "SkillName_0", "Mossing", {}, "ui"),
        ("Strings/StringsFromCSFiles", "Utility.cs.5680", "Greentime", {}, "ui"),
        ("Strings/StringsFromCSFiles", "Utility.cs.9999", "Something else", {}, "ui"),
        ("Strings/NPCNames", "Zed", "Zed", {}, "ui"),
        ("Strings/Furniture", "ZedPainting", "Zed", {}, "items"),  # exactly a character name: excluded
    ]
    for asset, key, en, src, grp in rows:
        s.upsert_string(asset, key, en=en, sources=src, grp=grp)
    return s


def test_build_picks_name_keys_only(tmp_path):
    s = seed(tmp_path)
    n = glossary.build(s)
    terms = {(r["asset"], r["key"]): r for r in glossary.terms(s)}
    assert set(terms) == {
        ("Strings/Objects", "Pebble_Name"), ("Strings/Shirts", "Tunic_Name_Female"),
        ("Strings/Furniture", "MossChair"), ("Data/hats", "7#f5"), ("Data/Boots", "9#f6"),
        ("Strings/Buildings", "Hutch_Name"), ("Strings/1_6_Strings", "SkillName_0"),
        ("Strings/StringsFromCSFiles", "Utility.cs.5680"),
    }
    assert n == len(terms)
    t = terms[("Strings/Objects", "Pebble_Name")]
    assert (t["term_en"], t["de"], t["ru"], t["status"]) == ("Glimmer Pebble", "Glitzerkiesel", "Блестящий камешек", "candidate")
    assert t["et_candidates"] == []


def test_build_collects_tartunlp_drafts_and_keeps_decisions(tmp_path):
    s = seed(tmp_path)
    rid = s.row_id("Strings/Objects", "Pebble_Name")
    s.add_candidate(rid, "tartunlp", "eng", "Sätendav kivike", [])
    s.add_candidate(rid, "tartunlp", "ger", "Sätendav kivike", [])
    s.add_candidate(rid, "tartunlp", "rus", "Läikiv veeris", [])
    s.add_candidate(rid, "othermt", "eng", "Muu", [])
    glossary.build(s)
    t = next(r for r in glossary.terms(s) if r["key"] == "Pebble_Name")
    assert t["et_candidates"] == [
        {"text": "Sätendav kivike", "sources": ["eng", "ger"]},
        {"text": "Läikiv veeris", "sources": ["rus"]},
    ]
    with s.db:
        s.db.execute("UPDATE glossary SET et_final='Läikiv kivike', status='approved' WHERE key='Pebble_Name'")
    glossary.build(s)  # rebuilding refreshes candidates but keeps the decision
    t = next(r for r in glossary.terms(s) if r["key"] == "Pebble_Name")
    assert (t["et_final"], t["status"]) == ("Läikiv kivike", "approved")
    assert len(glossary.terms(s)) == 8
