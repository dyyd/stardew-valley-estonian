import json

import pytest

from sdvet.db import Store
from sdvet.extract import extract, group_of, is_embedded_script, main, script_segments


def write(root, asset, data, **langs):
    """Write <asset>.json plus <asset>.<lang>.json for each lang=data given."""
    path = root / f"{asset}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    for lang, ldata in langs.items():
        (root / f"{asset}.{lang.replace('_', '-')}.json").write_text(json.dumps(ldata), encoding="utf-8")


def rows(store):
    out = {}
    for r in store.db.execute("SELECT asset, key, en, sources, speaker, grp FROM strings"):
        out[(r["asset"], r["key"])] = {**dict(r), "sources": json.loads(r["sources"])}
    return out


@pytest.fixture
def content(tmp_path):
    return tmp_path / "content"


def run(content, tmp_path):
    store = Store(tmp_path / "s.db")
    stats = extract(content, store)
    return rows(store), stats


# --- plain strings ------------------------------------------------------------

def test_plain_strings_one_row_per_lettered_string_with_sources(content, tmp_path):
    write(content, "Strings/UI", {"Ok": "Okay!", "Num": "12 / 34", "Bye": "Bye"},
          de_DE={"Ok": "Gut!", "Num": "12 / 34", "Bye": "Tschüss"}, ru_RU={"Ok": "Ладно!"})
    got, _ = run(content, tmp_path)
    assert set(got) == {("Strings/UI", "Ok"), ("Strings/UI", "Bye")}
    ok = got[("Strings/UI", "Ok")]
    assert ok["en"] == "Okay!"
    assert ok["sources"] == {"de": "Gut!", "ru": "Ладно!"}  # fr missing -> omitted
    assert ok["grp"] == "ui"


def test_nested_keys_are_joined_and_slash_escaped(content, tmp_path):
    write(content, "Strings/Thing", {"a/b": {"inner": ["Zero", "One"]}},
          de_DE={"a/b": {"inner": ["Null", "Eins"]}})
    got, _ = run(content, tmp_path)
    assert got[("Strings/Thing", r"a\/b/inner/1")]["sources"] == {"de": "Eins"}


def test_speaker_for_dialogue_and_schedules(content, tmp_path):
    write(content, "Characters/Dialogue/Bob", {"Mon": "Hi, @."})
    write(content, "Strings/schedules/Bob", {"Tue.000": "Busy day."})
    got, _ = run(content, tmp_path)
    assert got[("Characters/Dialogue/Bob", "Mon")]["speaker"] == "Bob"
    assert got[("Characters/Dialogue/Bob", "Mon")]["grp"] == "dialogue"
    assert got[("Strings/schedules/Bob", "Tue.000")]["speaker"] == "Bob"


def test_crafting_and_cooking_recipes_are_skipped(content, tmp_path):
    write(content, "Data/CraftingRecipes", {"Fence": "1 2/Field/3/false/default/"})
    write(content, "Data/CookingRecipes", {"Egg": "1 1/10 10/4/default/"})
    got, _ = run(content, tmp_path)
    assert got == {}


@pytest.mark.parametrize("asset,grp", [
    ("Strings/UI", "ui"), ("Strings/StringsFromCSFiles", "ui"), ("Strings/1_6_Strings", "ui"),
    ("Strings/Lexicon", "ui"), ("Strings/Objects", "items"), ("Strings/Weapons", "items"),
    ("Data/hats", "items"), ("Data/Boots", "items"), ("Characters/Dialogue/Bob", "dialogue"),
    ("Strings/Characters", "dialogue"), ("Data/ExtraDialogue", "dialogue"),
    ("Strings/schedules/Bob", "dialogue"), ("Data/EngagementDialogue", "dialogue"),
    ("Data/Events/Town", "events"), ("Data/Festivals/spring13", "events"), ("Data/mail", "mail"),
    ("Data/TV/TipChannel", "mail"), ("Data/Quests", "ui"), ("Strings/SpecialOrderStrings", "ui"),
    ("Data/SecretNotes", "mail"), ("Strings/StringsFromMaps", "maps"), ("Strings/Locations", "maps"),
    ("Data/Monsters", "other"), ("Data/Achievements", "other"),
])
def test_groups(asset, grp):
    assert group_of(asset) == grp


# --- event scripts ------------------------------------------------------------

SCRIPT = (
    'music/1 2/farmer 1 1 0 Bob 2 2 0/addTemporaryActor "Red Dog" 16 16 1 1 2 false/'
    'speak Bob "Hello / there.$h"/textAboveHead Bob "Hm."/message "A note."/'
    'quickQuestion #Pick one?#Yes#No(break)speak Bob \\"Good.\\"\\pause 10(break)speak Bob \\"Bad.\\"/'
    'end dialogue Bob "Bye."'
)


def test_script_segments_find_text_commands_only():
    segs = script_segments(SCRIPT.replace('\\"', '"'))
    assert [(s.text, s.command, s.speaker) for s in segs] == [
        ("Hello / there.$h", "speak", "Bob"),
        ("Hm.", "textAboveHead", "Bob"),
        ("A note.", "message", None),
        ("#Pick one?#Yes#No", "quickQuestion", None),
        ("Good.", "speak", "Bob"),
        ("Bad.", "speak", "Bob"),
        ("Bye.", "end", "Bob"),
    ]


def test_event_rows_aligned_by_quote_index(content, tmp_path):
    en = {"7/f Bob 100": SCRIPT.replace('\\"', '"')}
    de = {"7/f Bob 100": en["7/f Bob 100"].replace("Hm.", "Hmm.").replace("A note.", "Ein Zettel.")}
    ru = {"7/f Bob 100": 'speak Bob "Привет."'}  # different count -> omitted
    write(content, "Data/Events/Town", en, de_DE=de, ru_RU=ru)
    got, stats = run(content, tmp_path)
    keys = sorted(k for a, k in got)
    assert keys == [r"7\/f Bob 100#q%d" % i for i in range(7)]
    q1 = got[("Data/Events/Town", r"7\/f Bob 100#q1")]
    assert (q1["en"], q1["speaker"], q1["grp"]) == ("Hm.", "Bob", "events")
    assert q1["sources"] == {"de": "Hmm."}
    assert got[("Data/Events/Town", r"7\/f Bob 100#q3")]["en"] == "#Pick one?#Yes#No"
    assert stats["events"]["misaligned"] == 0


def test_event_misalignment_drops_de_and_is_counted(content, tmp_path):
    write(content, "Data/Events/Town", {"e1": 'speak Bob "One."/speak Bob "Two."'},
          de_DE={"e1": 'speak Bob "Eins und zwei."'})
    got, stats = run(content, tmp_path)
    assert got[("Data/Events/Town", "e1#q0")]["sources"] == {}
    assert len(got) == 2
    assert stats["events"]["misaligned"] == 2


def test_festival_plain_fields_and_scripts(content, tmp_path):
    write(content, "Data/Festivals/spring99", {
        "name": "Bean Day",
        "conditions": "Town/900 1400",
        "Bob": "Beans!$h",
        "Bob_spouse_y2": "More beans.",
        "set-up": 'none/1 1/farmer 1 1 0/speak Bob "Welcome."/pause 10',
    }, de_DE={"name": "Bohnentag", "conditions": "Town/900 1400", "Bob": "Bohnen!$h",
              "set-up": 'none/1 1/farmer 1 1 0/speak Bob "Willkommen."/pause 10'})
    got, _ = run(content, tmp_path)
    a = "Data/Festivals/spring99"
    assert set(k for _, k in got) == {"name", "Bob", "Bob_spouse_y2", "set-up#q0"}
    assert got[(a, "Bob")]["speaker"] == "Bob"
    assert got[(a, "Bob_spouse_y2")]["speaker"] == "Bob"
    assert got[(a, "set-up#q0")]["sources"] == {"de": "Willkommen."}


# --- event scripts stored in string assets (#6) ---------------------------------------

EMBEDDED = 'tune/-1000 -1000/farmer 5 7 2 Bob 4 4 0/skippable/speak Bob "Hi there, @."/pause 400/message "A sign."/end'
EMBEDDED_DE = 'tune/-1000 -1000/farmer 5 7 2 Bob 4 4 0/skippable/speak Bob "Hallo, @."/pause 400/message "Ein Schild."/end'
TAIL = 'pause 50/pause 1000/speak Bob "Thanks a lot."/end'


@pytest.mark.parametrize("text,expected", [
    (EMBEDDED, True), (TAIL, True),
    ("Hello there/General Kenobi", False),           # ordinary text with a slash
    ("tune/-1000 -1000/farmer 5 7 2/pause 10/end", False),  # a script without dialogue: nothing to split
    ('You did it!"/pause 300/speak Bob "Wow.', False),  # a fragment that starts inside a quote stays one row
])
def test_is_embedded_script(text, expected):
    assert is_embedded_script(text) is expected


def test_embedded_scripts_in_string_assets_are_split_like_events(content, tmp_path):
    write(content, "Strings/Locations", {"Isle_Event": EMBEDDED, "Tail": TAIL, "Sign": "Closed / Open"},
          de_DE={"Isle_Event": EMBEDDED_DE, "Tail": TAIL.replace("Thanks a lot.", "Danke."), "Sign": "Zu / Offen"})
    write(content, "Data/ExtraDialogue", {"Cave_event": EMBEDDED, "Hi": "Hello.", "Bye": "Bye now."})
    got, stats = run(content, tmp_path)
    assert set(got) == {("Strings/Locations", k) for k in ("Isle_Event#q0", "Isle_Event#q1", "Tail#q0", "Sign")} | {
        ("Data/ExtraDialogue", k) for k in ("Cave_event#q0", "Cave_event#q1", "Hi", "Bye")}
    q0 = got[("Strings/Locations", "Isle_Event#q0")]
    assert (q0["en"], q0["speaker"], q0["grp"], q0["sources"]) == ("Hi there, @.", "Bob", "maps", {"de": "Hallo, @."})
    assert got[("Strings/Locations", "Isle_Event#q1")]["speaker"] is None
    assert got[("Strings/Locations", "Tail#q0")]["sources"] == {"de": "Danke."}
    assert got[("Data/ExtraDialogue", "Cave_event#q0")]["grp"] == "dialogue"
    assert stats["maps"]["rows"] == 4


def test_reextract_keeps_old_whole_script_row_and_is_idempotent(content, tmp_path):
    store = Store(tmp_path / "s.db")
    store.upsert_string("Strings/Locations", "Isle_Event", EMBEDDED, {})  # as an older extractor stored it
    old = dict(store.db.execute("SELECT * FROM strings").fetchone())
    write(content, "Strings/Locations", {"Isle_Event": EMBEDDED})
    extract(content, store)
    first = rows(store)
    extract(content, store)
    assert rows(store) == first
    assert set(first) == {("Strings/Locations", k) for k in ("Isle_Event", "Isle_Event#q0", "Isle_Event#q1")}
    assert dict(store.db.execute("SELECT * FROM strings WHERE key='Isle_Event'").fetchone()) == old


# --- / records ---------------------------------------------------------------

def test_record_fields_kept_only_where_german_usually_differs(content, tmp_path):
    en = {"1": "Cap/A red cap./5/true/Cap", "2": "Hat/A big hat./7/false/Hat", "3": "Wig/Hairy./0/true/Wig"}
    de = {"1": "Cap/Eine rote Kappe./5/true/Kappe", "2": "Hat/Ein großer Hut./7/false/Hut",
          "3": "Wig/Haarig./0/true/Wig"}  # field 4 equal here, but differs in 2/3 records
    write(content, "Data/Widgets", en, de_DE=de, fr_FR={"1": "Cap/Une casquette./5/true/Casquette"})
    got, _ = run(content, tmp_path)
    assert sorted(k for _, k in got) == ["1#f1", "1#f4", "2#f1", "2#f4", "3#f1", "3#f4"]
    assert got[("Data/Widgets", "1#f4")]["sources"] == {"de": "Kappe", "fr": "Casquette"}
    assert got[("Data/Widgets", "3#f4")]["sources"] == {"de": "Wig"}
    assert got[("Data/Widgets", "1#f1")]["grp"] == "other"


def test_achievements_are_caret_records(content, tmp_path):
    en = {"0": "Rookie (5k)^Earn 5,000g^true^-1^18", "1": "Pal^Make a friend.^true^0^21",
          "2": "Boss^Hire someone.^false^1^3"}
    de = {"0": "Neuling (5.000)^Verdiene 5.000 G^true^-1^18", "1": "Kumpel^Finde einen Freund.^true^0^21",
          "2": "Chef^Stelle jemanden ein.^false^1^3"}
    write(content, "Data/Achievements", en, de_DE=de)
    got, _ = run(content, tmp_path)
    assert sorted(k for _, k in got) == ["0#f0", "0#f1", "1#f0", "1#f1", "2#f0", "2#f1"]
    assert got[("Data/Achievements", "1#f1")]["en"] == "Make a friend."
    assert got[("Data/Achievements", "1#f1")]["sources"] == {"de": "Finde einen Freund."}


def test_record_values_without_slash_or_letters_are_skipped(content, tmp_path):
    write(content, "Data/NPCGiftTastes",
          {"Universal_Love": "74 446", "Bob": "Yum!/1 2/Nice./3/Meh./4 5/Ugh./6/Bah./7/"},
          de_DE={"Universal_Love": "74 446", "Bob": "Lecker!/1 2/Schön./3/Naja./4 5/Igitt./6/Pah./7/"})
    got, _ = run(content, tmp_path)
    assert sorted(k for _, k in got) == ["Bob#f0", "Bob#f2", "Bob#f4", "Bob#f6", "Bob#f8"]


# --- CLI -----------------------------------------------------------------------

def test_cli_prints_group_table(content, tmp_path, capsys):
    write(content, "Strings/UI", {"Ok": "Okay then!"}, de_DE={"Ok": "Gut!"})
    write(content, "Data/Events/Town", {"e1": 'speak Bob "One."'}, de_DE={"e1": "pause 1"})
    main([str(content), str(tmp_path / "s.db")])
    out = capsys.readouterr().out
    ui = next(line for line in out.splitlines() if line.startswith("ui"))
    assert ui.split() == ["ui", "1", "2", "1", "0", "0"]
    ev = next(line for line in out.splitlines() if line.startswith("events"))
    assert ev.split() == ["events", "1", "1", "0", "0", "1"]
    assert "total" in out
