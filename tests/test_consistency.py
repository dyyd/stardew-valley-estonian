"""The consistency check (sdvet.consistency, issue #31), on invented lines and an invented glossary."""

import pytest

from sdvet import consistency as c
from sdvet.db import Store

ENGINE = "claude-opus-5-5"

# Invented glossary entries (the real ones live in data/glossary_decisions.json).
DECISIONS = [
    {"en": "Glimmer Stone", "et": "Helgikivi", "rejected": ["Säravkivi"]},
    {"en": "Moon Hut", "et": "Kuuonn", "rejected": ["Moon Hut"]},
    {"en": "Moon", "et": "Kuu", "rejected": []},
    {"en": "Bramble", "et": "Ohakas", "rejected": ["Põõsas"], "residual": "the verb 'to bramble' is different"},
    {"en": "Moonfall Inn", "et": "Moonfall Inn", "rejected": []},  # a name that stays English
]


def rows(*items):
    return [({"id": i, "asset": "Strings/Test", "key": f"k{i}", "en": en}, et) for i, (en, et) in enumerate(items, 1)]


def kinds(rep, explained=False):
    return sorted((f.kind, f.term, tuple(f.ids)) for f in rep.findings if f.explained == explained)


def test_stems_match_inflected_forms():
    assert c.has_form("Leidsid helgikivi!", "Helgikivi")
    assert c.has_form("Kuldse sõrmusega", "kuldne sõrmus")
    assert c.has_form("pähkli koor", "pähkel")
    assert not c.has_form("Leidsid kivi!", "Helgikivi")
    assert c.has_form("mul on lima", "Lima") and not c.has_form("mul on lima", "Lima puu")
    # word_start: the stem must start a word (rejected forms)
    assert c.has_form("kirjumunad", "muna") and not c.has_form("kirjumunad", "muna", word_start=True)
    # pood drops d: poes/poest/poele share 'poe', not 'poo'
    assert c.has_form("Pierre'i poodi", "Pierre'i pood")
    assert c.has_form("Pierre'i poes", "Pierre'i pood")
    assert c.has_form("Pierre'i poest", "Pierre'i pood")
    assert c.has_form("Pierre'i poele", "Pierre'i pood")
    assert not c.has_form("Pierre'i kuulutus", "Pierre'i pood")
    assert c.has_form("Tere tulemast Talvetähe peole!", "Talvetähe pidu")  # pidu -> peo (gradation)
    assert c.has_form("Jääpeo teade", "Jääpidu") and c.has_form("Jääpeole", "Jääpidu")
    assert not c.has_form("Talvetähe puu", "Talvetähe pidu")


PIERRE = [
    {"en": "Pierre's General Store", "et": "Pierre'i pood", "rejected": ["Pierre pood", "Pierre's General Store"]},
    {"en": "Pierre's shop", "et": "Pierre'i pood", "rejected": ["Pierre pood"]},
    {"en": "Pierre's store", "et": "Pierre'i pood", "rejected": ["Pierre pood"]},
]


def test_pierre_checks_the_shop_name_not_the_person():
    rep = c.check(rows(
        ("Pierre's waving.", "Pierre lehvitab."),  # 1 the person, not the shop
        ("color of Pierre's hat", "Pierre kübar"),  # 2 the person
        ("Read Pierre's Weekly Notice.", "Loe Pierre'i kuulutust."),  # 3 a title, not the shop
        ("Visit Pierre's General Store.", "Astu sisse Pierre'i poodi."),  # 4 inflected, ok
        ("sign by Pierre's shop", "silt Pierre'i poe juures"),  # 5 genitive, ok
        ("Pierre's store is open.", "Pierre'i poes on lahti."),  # 6 inessive, ok
        ("box from Pierre's shop", "kast Pierre'i poest"),  # 7 elative, ok
        ("Go to Pierre's General Store.", "Mine poodi."),  # 8 shop name missing
        ("Pierre's General Store", "Pierre's General Store"),  # 9 English name left in
    ), PIERRE)
    assert kinds(rep) == [
        ("glossary", "Pierre's General Store", (8,)),
        ("rejected", "Pierre's General Store", (9,)),
    ]


def test_real_glossary_pierre_is_the_shop_name():
    ens = {d["en"] for d in c.load_decisions()}
    assert "Pierre's" not in ens
    assert {"Pierre's General Store", "Pierre's shop", "Pierre's store"} <= ens


def test_glossary_rejected_and_ok_rows():
    rep = c.check(rows(
        ("A Glimmer Stone.", "Helgikivi."),  # 1 ok
        ("Two Glimmer Stones here.", "Siin on kaks helgikivi."),  # 2 ok: plural, inflected
        ("Find a Glimmer Stone.", "Leia säravkivi."),  # 3 rejected form
        ("The Glimmer Stone glows.", "Kivi helendab."),  # 4 decided form missing
        ("Glimmer stone, not säravkivi", "Helgikivi, mitte säravkivi"),  # 5 has the decided form: not reported
    ), DECISIONS)
    assert kinds(rep) == [("glossary", "Glimmer Stone", (4,)), ("rejected", "Glimmer Stone", (3,))]
    assert [f.note for f in rep.findings if f.kind == "rejected"] == ["Säravkivi"]


def test_longest_term_wins_and_rejected_only_where_the_english_has_the_term():
    rep = c.check(rows(
        ("Go to the Moon Hut.", "Mine Kuuonni."),  # 1 Moon Hut, not Moon
        ("Look at the moon.", "Vaata kuud."),  # 2 Moon ok
        ("A bush.", "Põõsas."),  # 3 'Põõsas' is rejected for Bramble only where the English says Bramble
    ), DECISIONS)
    assert kinds(rep) == []


def test_residual_notes_explain_findings():
    rep = c.check(rows(("Mind the Bramble.", "Ettevaatust, põõsas.")), DECISIONS)
    assert kinds(rep) == [] and kinds(rep, explained=True) == [("rejected", "Bramble", (1,))]
    assert rep.problems() == [] and rep.by_row() == {}
    assert "1 explained" in rep.summary()


def test_identical_lines_with_different_estonian():
    rep = c.check(rows(
        ("Thanks, @!$h", "Aitäh, @!$h"),
        ("Thanks, @!$s", "Aitäh, @!$s"),  # a different portrait: same line, same Estonian by placeholder id
        ("Thanks, @!$h", "Tänan, @!$h"),  # differs
        ("Thanks, %farm!", "Aitäh, %farm!"),  # a different runtime insert: another line
        ("Bye.", "Head aega."),
        ("Bye.", "Head aega."),
    ), [])
    assert kinds(rep) == [("identical", "Thanks, @!$h", (1, 2, 3))]
    f = rep.findings[0]
    assert "'Aitäh, ·!·' ×2" in f.expected and "'Tänan, ·!·' ×1" in f.expected


def test_group_key_and_transfer():
    assert c.group_key("Hi, @.$h") == c.group_key("Hi, @.$s") != c.group_key("Hi, %pet.$h")
    assert c.group_key("Hi.") != c.group_key("Hi!")
    assert c.transfer("Tere, @.$h", "Hi, @.$h", "Hi, @.$s") == "Tere, @.$s"
    assert c.transfer("Tere, @.$h", "Hi, @.$h", "Hi, @.$h") == "Tere, @.$h"
    assert c.transfer("Tere, @! #$b#Jah.", "Hi, @.#$b#Yes.", "Hi, @.#$b#Yes.") == "Tere, @! #$b#Jah."
    assert c.transfer("Tere%x", "Hi.", "Hi.") == "Tere%x"  # a code the English lacks is kept as it is


def test_leftover_english_names():
    rep = c.check(rows(
        ("Sell the Glimmer Stone.", "Müü Glimmer Stone'i."),  # 1 English name left in, inflected
        ("Meet at Moonfall Inn.", "Kohtume Moonfall Innis."),  # 2 a kept name that contains 'Moon': fine
        ("Moon Hut", "Moon Hut"),  # 3 the English is a rejected form here: reported once, as rejected
        ("Moon cake", "Kuukook"),  # 4
        ("A rock.", "Glimmer Stone."),  # 5 the English does not have the term: not looked at
        ("Moon and Moonfall Inn", "Moonfall Inn ja kuu"),  # 6
    ), DECISIONS)
    assert kinds(rep) == [("english", "Glimmer Stone", (1,)), ("rejected", "Moon Hut", (3,))]


def test_report_files(tmp_path):
    rep = c.check(rows(("Find a Glimmer Stone.", "Leia säravkivi."), ("Bye.", "Nägemist."), ("Bye.", "Tšau.")),
                  DECISIONS)
    tsv, txt = rep.write(tmp_path / "out")
    lines = tsv.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("kind\tterm") and len(lines) == 1 + 1 + 2
    assert "glossary 0, rejected 1, identical 1, english 0" in txt.read_text(encoding="utf-8")
    assert rep.by_row()[2] == rep.by_row()[3] and len(rep.by_row()) == 3


def test_check_store_reads_the_shipped_text_and_the_cli(tmp_path, capsys):
    store = Store(tmp_path / "s.db")
    store.bulk_upsert([dict(asset="Strings/UI", key=k, en=en, sources={}, grp="ui")
                       for k, en in [("a", "A Glimmer Stone"), ("b", "A Glimmer Stone"), ("c", "Skipped")]])
    for k, et in [("a", "Helgikivi"), ("b", "Säravkivi")]:
        store.add_candidate(store.row_id("Strings/UI", k), ENGINE, "eng", et, [])
    rep = c.check_store(store, ["ui"], DECISIONS)
    assert len(rep.rows) == 2  # "Skipped" has no candidate, so it does not ship
    assert kinds(rep) == [("identical", "A Glimmer Stone", (1, 2)), ("rejected", "Glimmer Stone", (2,))]
    store.db.close()
    dec = tmp_path / "dec.json"
    dec.write_text(__import__("json").dumps(DECISIONS), encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        c.main(["--db", str(tmp_path / "s.db"), "--decisions", str(dec), "--out", str(tmp_path / "r"), "--strict"])
    assert e.value.code == 1
    assert "rejected 1, identical 1" in capsys.readouterr().out
    assert (tmp_path / "r" / "consistency.tsv").exists()
    with pytest.raises(SystemExit, match="inside the repo"):
        c.main(["--db", str(tmp_path / "s.db"), "--out", str(c.ROOT / "tmp-report")])


def test_real_glossary_decisions_load():
    decisions = c.load_decisions()
    assert decisions and all({"en", "et"} <= set(d) for d in decisions)


def test_real_glossary_enforces_loits_for_enchant():
    """Owner decision 2026-12-06: the enchant family is loits/loitsima/loitsitud/Loitsija everywhere; lummus and
    nõiutud are rejected in that sense, lumm* keeps its normal sense in other rows."""
    rep = c.check(rows(
        ("Two enchantments for the axe.", "Kaks lummust kirvele."),  # 1 rejected
        ("Axe enchantments", "Kirveloitsud"),  # 2 ok
        ("An enchanted hat.", "Nõiutud kübar."),  # 3 rejected
        ("My enchanted hat!", "Mu loitsitud kübar!"),  # 4 ok
        ("Enchanting the hat...", "Kübara loitsimine…"),  # 5 ok
        ("The Enchanter's hat", "Lummaja kübar"),  # 6 rejected
        ("An Enchanter's hat", "Loitsija kübar"),  # 7 ok
        ("Hats can be enchanted twice.", "Kübaraid saab kaks korda loitsida."),  # 8 ok
        ("The hat was mesmerizing.", "Kübar oli lummav."),  # 9 normal sense, no English term
    ), c.load_decisions())
    found = {(f.kind, i) for f in rep.findings for i in f.ids if f.kind != "identical"}
    assert found == {("rejected", 1), ("rejected", 3), ("rejected", 6)}


def test_real_glossary_enforces_talu_and_talunik():
    """Owner decision 2026-12-07: the farm is always talu and the farmer always talunik. Codes that contain the
    word (%farm, [farmer name], event commands) are not words, and the nicknames keep their own word (also)."""
    rep = c.check(rows(
        ("{0} Farm has earned 15,000g.", 'Farm "{0}" on teeninud 15 000g.'),  # 1 rejected
        ("{0} Farm has earned 50,000g.", 'Talu "{0}" on teeninud 50 000g.'),  # 2 ok
        ("Welcome to %farm Farm!", "Tere tulemast %farm talusse!"),  # 3 ok
        ("I love %farm!", "Ma armastan %farm!"),  # 4 %farm is a code, not the term
        ("It's farmer {0}!", "Oh, farmer {0}!"),  # 5 rejected
        ("It's farmer {0}!", "Oh, talunik {0}!"),  # 6 ok
        ("{0} [farmer name]: kicks.", "{0} [farmer name]: viskab välja."),  # 7 the insert is a code
        ('Hi!$h"/emote farmer 16/speak Shane "Bye.', 'Tere!$h"/emote farmer 16/speak Shane "Head aega.'),  # 8 command
        ("Hey, farmer girl.", "Hei, talutüdruk."),  # 9 another sense (also)
    ), c.load_decisions())
    found = {(f.kind, f.term, i) for f in rep.findings for i in f.ids if f.kind != "identical"}
    assert found == {("rejected", "Farm", 1), ("rejected", "Farmer", 5)}


def test_bundle_names_are_grouped_apart():
    """A bundle's display name (Data/Bundles field 6) is a genitive attribute ("{0} pakk"), not the item."""
    rows_ = [({"id": 1, "asset": "Data/Bundles", "key": "Fish Tank/11#f6", "en": "Crab Pot"}, "Krabimõrra"),
             ({"id": 2, "asset": "Strings/Objects", "key": "CrabPot_Name", "en": "Crab Pot"}, "Krabimõrd"),
             ({"id": 3, "asset": "Data/Bundles", "key": "Pantry/5#f6", "en": "Artisan"}, "Käsitöötoodete"),
             ({"id": 4, "asset": "Data/Bundles", "key": "Pantry/9#f6", "en": "Artisan"}, "Käsitöö")]
    assert kinds(c.check(rows_, [])) == [("identical", "Artisan", (3, 4))]
    assert c.line_key("Data/Bundles", "x#f6", "Crab Pot") != c.line_key("Strings/Objects", "x", "Crab Pot")
    assert c.line_key("Strings/UI", "a", "Hi.$h") == c.line_key("Strings/Objects", "b", "Hi.$s")


def test_accepted_identical_groups():
    lines = rows(("Back", "Tagasi"), ("Back", "Backspace"), ("Fish", "Kala"), ("Fish", "Kalad"), ("Fish", "Kalad"))
    accepted = [{"rows": ["Strings/Test:k1", "Strings/Test:k2"], "reason": "button vs key name"},
                {"rows": ["Strings/Test:k3", "Strings/Test:k4"], "reason": "a new copy (k5) is not covered"}]
    rep = c.check(lines, [], accepted=accepted)
    assert kinds(rep, explained=True) == [("identical", "Back", (1, 2))]
    assert "button vs key name" in rep.findings[0].residual
    assert kinds(rep) == [("identical", "Fish", (3, 4, 5))]


def test_real_accepted_groups_load():
    assert all(a["rows"] and a["reason"] for a in c.load_accepted())
