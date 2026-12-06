"""tools/apply_real_spelling.py (issue #23): sh/zh workaround words back to š/ž, Estonian punctuation where safe."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from sdvet.build import choose
from sdvet.db import Store
from sdvet.textmode import fallback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("apply_real_spelling", ROOT / "tools" / "apply_real_spelling.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

# Invented words and lines: "kaprishok" stands in for a workaround word, "kollaazh" for a -ž- loanword.
WORDS = [{"sh": "kaprishok", "real": "kaprišok"}, {"sh": "kollaazh", "real": "kollaaž"},
         {"sh": "plirtsh", "real": "plirtš", "whole": True}]
PATTERNS = tool.word_patterns(WORDS)


@pytest.mark.parametrize("old, new", [
    ("Kaprishokk", "Kaprišokk"),
    ("üks kaprishokk ja kaks kaprishokki", "üks kaprišokk ja kaks kaprišokki"),
    ("Kaprishokiseemned", "Kaprišokiseemned"),
    ("Talvekaprishokk", "Talvekaprišokk"),
    ("KAPRISHOKK!", "KAPRIŠOKK!"),
    ("kuivanud lehtede kollaazhi", "kuivanud lehtede kollaaži"),
    ("*plirtsh*", "*plirtš*"),
    ("plirtshoone", "plirtshoone"),  # whole-word entry: not inside a longer word
    ("magushapu kastmega", "magushapu kastmega"),  # magus+hapu: not on the list
    ("Uudishimulik Shane", "Uudishimulik Shane"),
])
def test_respell_keeps_case_and_follows_inflection_and_compounds(old, new):
    assert tool.respell(old, PATTERNS)[0] == new


def test_respell_never_touches_codes():
    text = "[ItemName kaprishok] ja kaprishokk"
    assert tool.respell(text, PATTERNS)[0] == "[ItemName kaprishok] ja kaprišokk"


def test_a_word_entry_must_be_a_real_workaround():
    with pytest.raises(tool.corrections.DataError):
        tool.word_patterns([{"sh": "kasuta", "real": "kasuta"}])


@pytest.mark.parametrize("old, new", [
    ("Oota... mida?", "Oota… mida?"),
    ("Hmm...#$b#...Jah.$h", "Hmm…#$b#…Jah.$h"),  # box breaks and portraits carry no text
    ("Laen....", "Laen...."),  # four dots: left alone
    ("Tere, @...", "Tere, @..."),  # touches a runtime insert
    ("{0}... ja {1}", "{0}... ja {1}"),
    ("tasemed 1...5", "tasemed 1...5"),
    ("Pood - avatud iga päev.", "Pood – avatud iga päev."),
    ("Avatud 9:00 - 15:00", "Avatud 9:00 - 15:00"),  # number range
    ("{0} - siin elada ei saa.", "{0} - siin elada ei saa."),  # touches a code
    ("Isu-äratav kook", "Isu-äratav kook"),  # a hyphen inside a word
])
def test_ellipsis_and_dash(old, new):
    assert tool.punctuate(old, "Strings/UI", "Key", "ui")[0] == new


@pytest.mark.parametrize("old, new", [
    ('Ta ütles "tere" ja läks.', "Ta ütles „tere“ ja läks."),
    ('Mina olin nagu: "...Ära muretse!"$h#$e#Jah.', "Mina olin nagu: „…Ära muretse!“$h#$e#Jah."),
    ('"Kõrv" ja "nina".', "„Kõrv“ ja „nina“."),
    ('Tänane roog on "{0}"!', 'Tänane roog on "{0}"!'),  # touches an insert
    ('Üks " üksik jutumärk', 'Üks " üksik jutumärk'),
    ('Ta ütles "tere" ja " siis', 'Ta ütles "tere" ja " siis'),  # odd count: whole row left alone
    ('Lõpp."/pause 500/speak Alex "Ma tulen."', 'Lõpp."/pause 500/speak Alex "Ma tulen."'),  # event script
    ('Ta luges "Päevikut"%revealtaste:Lewis:24', 'Ta luges "Päevikut"%revealtaste:Lewis:24'),
])
def test_quotes_only_around_clear_phrases_in_dialogue(old, new):
    assert tool.punctuate(old, "Characters/Dialogue/Someone", "Mon", "dialogue")[0] == new


def test_quotes_left_alone_outside_dialogue_and_mail_and_in_script_segments():
    assert tool.punctuate('Vajuta "OK".', "Strings/UI", "Key", "ui")[0] == 'Vajuta "OK".'
    assert tool.punctuate("Ta ütles 'tere'.", "Data/Events/Town", "1/f x#q3", "events")[0] == "Ta ütles 'tere'."


def test_lines_pasted_into_a_speak_command_quote_with_apostrophes():
    old = 'Seda võiks nimetada "kasvuks"... hehe.$10'
    new, kinds = tool.punctuate(old, "Data/ExtraDialogue", "SummitEvent_Dialogue3_Someone", "dialogue")
    assert new == "Seda võiks nimetada 'kasvuks'… hehe.$10" and kinds["script-quotes"] == 1
    assert '"' not in fallback(new)


def test_credits_are_skipped():
    assert tool.punctuate("Nimi - roll...", "Strings/credits", "1", "other")[0] == "Nimi - roll..."


def test_fallback_of_the_new_text_is_the_old_text():
    old = 'Ta ütles "kaprishokk" - ja siis... vaikus.'
    new = tool.respell(tool.punctuate(old, "Data/mail", "x", "mail")[0], PATTERNS)[0]
    assert new == "Ta ütles „kaprišokk“ – ja siis… vaikus."
    assert fallback(new) == old


ROWS = [
    ("Strings/Objects", "Kap_Name", "Caper Choke", "Kaprishokk", "items"),
    ("Characters/Dialogue/Someone", "Mon", "I said \"hi\"... a caper choke!", 'Ütlesin "tere"... kaprishokk!', "dialogue"),
    ("Strings/UI", "Wait", "Wait...", "Oota...", "ui"),
    ("Strings/Objects", "KapSeeds_Name", "Caper Choke Seeds", "Kaprishokiseemned", "items"),
    ("Strings/UI", "Flagged", "Wait... caper choke", "Oota... kaprishokk", "ui"),
    ("Strings/UI", "Plain", "Hello", "Tere", "ui"),
]


def make_store(tmp_path):
    store = Store(tmp_path / "s.db")
    for asset, key, en, et, grp in ROWS:
        store.upsert_string(asset, key, en, {}, grp=grp)
        store.add_candidate(store.row_id(asset, key), "claude-opus-5-5", "multi", et, [])
    # a person's edit on the seeds and on the flagged row, then a person's flag on the latter
    store.add_review(store.row_id("Strings/Objects", "KapSeeds_Name"), "edit", "Kaprishokiseemned...",
                     reviewer="owner-review")
    flagged = store.row_id("Strings/UI", "Flagged")
    store.add_review(flagged, "edit", "Oota... kaprishokk", reviewer="owner-feedback")
    store.add_review(flagged, "flag", reviewer="owner-review")
    return store


def test_apply_respells_as_owner_punctuates_as_machine_and_respects_people(tmp_path):
    store = make_store(tmp_path)
    log, counts, skipped = tool.apply(store, WORDS)
    by_key = {r[1]: r for r in log}
    rid = lambda asset, key: store.row_id(asset, key)
    # respelled, a candidate row: owner-feedback
    assert choose(store, rid("Strings/Objects", "Kap_Name")) == ("Kaprišokk", "reviewed")
    assert by_key["Strings/Objects|Kap_Name"][4] == "owner-feedback"
    # respelled and punctuated in one owner-feedback edit
    assert choose(store, rid("Characters/Dialogue/Someone", "Mon"))[0] == "Ütlesin „tere“… kaprišokk!"
    assert by_key["Characters/Dialogue/Someone|Mon"][4] == "owner-feedback"
    # punctuation only: a machine edit
    assert choose(store, rid("Strings/UI", "Wait"))[0] == "Oota…"
    assert by_key["Strings/UI|Wait"][4] == tool.PUNCT_REVIEWER
    # a person's text: only the respelling, the dots stay
    assert choose(store, rid("Strings/Objects", "KapSeeds_Name"))[0] == "Kaprišokiseemned..."
    # the newest person's review is a flag: nothing stored, reported
    flagged = rid("Strings/UI", "Flagged")
    assert store.person_flagged(flagged) and choose(store, flagged)[0] == "Oota... kaprishokk"
    assert {(w, why.split(" ")[0]) for _, w, why in skipped} == {
        ("Strings/Objects|KapSeeds_Name", "punctuation"), ("Strings/UI|Flagged", "punctuation"),
        ("Strings/UI|Flagged", "respelling")}
    assert "Strings/UI|Plain" not in by_key
    assert counts[("items", "respelled")] == 2 and counts[("dialogue", "quotes")] == 1
    assert counts[("ui", "ellipsis")] == 1


def test_apply_keeps_the_status_and_is_idempotent(tmp_path):
    store = make_store(tmp_path)
    rid = store.row_id("Strings/UI", "Wait")
    before = store.status(rid)
    tool.apply(store, WORDS)
    assert store.status(rid) == before
    log, _, _ = tool.apply(store, WORDS)
    assert log == []


def test_dry_run_writes_nothing(tmp_path):
    store = make_store(tmp_path)
    n = store.db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
    log, _, _ = tool.apply(store, WORDS, dry=True)
    assert log and store.db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == n


def test_main_reads_the_data_file(tmp_path, capsys):
    make_store(tmp_path).db.close()
    data, log = tmp_path / "d.json", tmp_path / "log.tsv"
    data.write_text(json.dumps({"words": WORDS, "kept": [], "rephrased": []}), encoding="utf-8")
    tool.main(["--db", str(tmp_path / "s.db"), "--data", str(data), "--no-backup", "--log", str(log)])
    out = capsys.readouterr().out
    assert "changed 4 rows" in out and "skipped 3 changes" in out
    assert log.read_text(encoding="utf-8").count("\n") == 5
