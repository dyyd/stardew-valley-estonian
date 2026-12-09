"""tools/progress.py: README progress counts from the strings DB and the Grok-reviewed batch files."""

import importlib.util
import json
import re
from pathlib import Path

import pytest

from sdvet.db import Store
from sdvet.mask import mask

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("progress", ROOT / "tools" / "progress.py")
progress = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(progress)

ENGINE = "claude-opus-5-5"


def batch(path: Path, rows, review=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"batch": path.stem, "rows": [{"id": i, "en": mask(en)[0]} for i, en in rows]}),
                    encoding="utf-8")
    if review is not None:
        path.with_name(f"{path.stem}.review.json").write_text(
            json.dumps({"batch": path.stem, "reviewer": "grok-4.7", "rows": review}), encoding="utf-8")


@pytest.fixture
def work(tmp_path):
    store = Store(tmp_path / "strings.db")
    rows = [
        ("Strings/UI", "A", "Apple"),            # 1 shipped, owner-feedback
        ("Strings/UI", "B", "Banana"),           # 2 shipped, import-todo only
        ("Strings/UI", "C", "Cherry"),           # 3 candidate has problems: not shipped
        ("Characters/Dialogue/Abigail", "Mon", "Hi, @."),  # 4 shipped, in a reviewed batch, not flagged
        ("Characters/Dialogue/Abigail", "Tue", "Bye."),    # 5 shipped, flagged by Grok, auto-applied
        ("Data/mail", "m1", "Dear @."),          # 6 shipped, in an unreviewed batch
        ("Data/mail", "m2", "Hello."),           # 7 English changed after its reviewed batch
        ("Strings/credits", "1", "[3]Code:"),    # 8 shipped: the credits list is patched too (#7)
        ("Strings/UI", "D", "OK"),               # 9 identical to English: not shipped
        ("Strings/UI", "E", "Date"),             # 10 review tool accept, then owner flag: shipped, not proofread
        ("Strings/UI", "F", "Fig"),              # 11 owner-feedback, then grok-review-auto: the owner's text wins
    ]
    for asset, key, en in rows:
        store.upsert_string(asset, key, en, {})
    for i, et in enumerate(["Õun", "Banaan", "Kirss", "Tere, @.", "Head aega.", "Kallis @.", "Tere.",
                            "[3]Kood:", "OK", "Dattel", "Viigimari"], start=1):
        store.add_candidate(i, ENGINE, "eng", et, ["length"] if i == 3 else [])
    store.add_review(1, "edit", "Õunake", reviewer="owner-feedback")
    store.add_review(2, "edit", "Banaanike", reviewer="import-todo")
    store.add_candidate(5, "grok-review", "multi", "Nägemist.", ["grok-flag:minor"])
    store.add_review(5, "edit", "Nägemist.", reviewer="grok-review-auto")
    store.add_review(10, "accept", "Dattel")
    store.add_review(10, "flag", reviewer="owner-feedback")
    store.add_review(11, "edit", "Viigike", reviewer="owner-feedback")
    store.add_review(11, "edit", "Viigimarjake", reviewer="grok-review-auto")
    b = tmp_path / "batches"
    batch(b / "dialogue" / "0001.json", [(4, "Hi, @."), (5, "Bye.")],
          review=[{"id": 5, "severity": "minor", "issue": "x", "suggestion": "Nägemist."}])
    batch(b / "mail" / "0001.json", [(6, "Dear @.")])
    batch(b / "mail" / "0002.json", [(7, "Hello there.")], review=[])
    batch(b / "dialogue.bak-1" / "0002.json", [(6, "Dear @.")], review=[])
    store.db.close()
    return tmp_path


def test_text_counts(work):
    t = progress.text_counts(work / "strings.db", work / "batches")
    # translated: 1, 2, 4, 5, 6, 7, 8, 10, 11 (10 is flagged by a person, but a flag does not stop shipping, #19).
    # ai_checked: 4 and 5 (reviewed batch, current English) + 1 and 11 (proofread); proofread: 1 and 11 (a later
    # machine edit does not cancel a person's decision, #19), not 10 (flagged by a person afterwards)
    assert t == {"total": 11, "translated": 9, "ai_checked": 4, "ai_flagged": 1, "proofread": 2}


def test_batches_default_to_the_db_folder(work):
    assert progress.text_counts(work / "strings.db") == progress.text_counts(work / "strings.db", work / "batches")


def test_missing_batches_count_only_flagged_and_proofread_rows(work):
    t = progress.text_counts(work / "strings.db", work / "nowhere")
    assert t["ai_checked"] == 3  # 5 (Grok candidate), 1 and 11 (proofread)


def fonts(missing=""):
    """Every game font draws Latin-1 and Latin Extended-A, minus `missing`."""
    chars = {chr(c) for c in range(32, 0x180)} - set(missing)
    return {f: chars for f in (*progress.font_audit.SPRITEFONTS, *progress.font_audit.SPRITETEXT)}


def add_shipped(db, asset, key, en, et):
    store = Store(db)
    store.upsert_string(asset, key, en, {})
    store.add_candidate(store.row_id(asset, key), ENGINE, "eng", et, [])
    store.db.close()


def test_step_counts(work):
    db = work / "strings.db"
    store = Store(db)
    store.add_candidate(1, "tartunlp", "eng", "Õun", [])
    store.add_candidate(2, "tartunlp", "ger", "Banaan", [])
    store.add_candidate(2, "translategemma", "eng", "Banaan", [])
    store.add_candidate(4, "translategemma", "rus", "Tere, @.", [])
    store.add_candidate(5, "claude-sonnet-5-5", "multi", "Head aega.", [])  # not a machine draft engine
    store.set_score(4, "agreement", 0.9)  # computed today, but not a meaning or naturalness signal
    store.db.close()
    s = progress.step_counts(db, fonts())
    # drafted: 1, 2, 4; hard_checked: all 9 translated rows pass; owner_proofread: 1 and 11 end on an owner edit
    assert s == {"drafted": 3, "meaning": 0, "naturalness": 0, "hard_checked": 9, "owner_proofread": 2}


def test_step_counts_count_rows_with_a_planned_signal(work):
    db = work / "strings.db"
    store = Store(db)
    store.set_score(1, "cometkiwi", 0.8)
    store.set_score(2, "backtrans_chrf", 55.0)
    store.set_score(2, "cometkiwi", 0.7)
    cand = store.candidates(4)[0]["id"]
    store.set_score(4, "slor", 1.2, candidate_id=cand)  # a candidate's score counts for its row
    store.db.close()
    s = progress.step_counts(db, fonts())
    assert (s["meaning"], s["naturalness"]) == (2, 1)


def test_hard_checks_fail_on_placeholders_case_endings_and_fonts(work):
    db = work / "strings.db"
    add_shipped(db, "Strings/UI", "G", "Sent to {0}.", "Saadetud {0}le.")  # case ending glued to an insert
    add_shipped(db, "Strings/UI", "H", "{0} apples", "õunad")          # placeholder dropped
    add_shipped(db, "Strings/UI", "I", "Ranch", "Ranðo")               # ð missing from the fonts
    add_shipped(db, "Strings/UI", "J", "{0}g", "{0}g kulda")           # fine: a unit letter is not a case ending
    add_shipped(db, "Strings/UI", "K", "Shock", "Šokk – „jah“")        # fine: sh/ASCII in the fallback, glyphs in full
    for full_mode in (False, True):
        s = progress.step_counts(db, fonts(missing="ðšŠ–„“"), full_mode)
        assert s["hard_checked"] == 11
    assert progress.text_counts(db)["translated"] == 14


def test_full_mode_text_is_checked_with_the_glyphs_added(work):
    db = work / "strings.db"
    add_shipped(db, "Strings/UI", "K", "Bang", "Šokk")
    store = Store(db)
    rows = [(r, t) for r, t in progress.shipped_rows(store, set(progress.GROUPS)) if r["key"] == "K"]
    assert progress.hard_check_failures(rows, fonts(missing="š"), full_mode=True) == set()
    assert progress.hard_check_failures(rows, fonts(missing="h"), full_mode=False) == {rows[0][0]["id"]}
    assert not progress.glyphs_exist(work / "no-glyphs")


def counts(**s):
    t = {"total": 15800, "translated": 15000, "ai_checked": 3000, "proofread": 400}
    i = {"total": 15, "translated": 15, "proofread": 2}
    steps = {"drafted": 7300, "meaning": 0, "naturalness": 0, "hard_checked": 14990, "owner_proofread": 400, **s}
    return t, i, steps


def table(block):
    return [line for line in block.splitlines() if line.startswith("|")]


def test_render_groups_independent_layers_and_marks_checks_that_have_not_run_as_planned():
    rows = table(progress.render(*counts()))
    assert rows[0] == "| Layer | **Text** (15 800 lines) | **Images with text** (15 to translate) |"
    assert len(rows) == 12 and all(r.count("|") == 4 for r in rows)
    assert [r for r in rows if r.startswith("| **")] == [
        "| **Translation** | | |", "| **Automatic checks** | | |", "| **People** | | |"]
    assert not any(re.match(r"\| \d\.", r) for r in rows)  # no step numbers: the rows are not a sequence
    assert rows[3].startswith("| Translated: Claude") and rows[3].endswith("95% | `██████████` 100% |")
    assert rows[4].startswith("| Machine drafts (hints for the translator): TartuNLP + TranslateGemma")
    assert rows[4].endswith("46% | n/a |")
    assert rows[6].startswith("| Hard checks") and rows[6].endswith(" 95% | n/a |")
    assert rows[7].startswith("| Second-opinion review: Grok 4.7")
    assert rows[8] == "| Meaning check: CometKiwi + back-translation (TartuNLP et→en) | Planned | n/a |"
    assert rows[9] == "| Naturalness score: EstLLM-8B | Planned | n/a |"
    assert rows[11].startswith("| Proofread by a person") and rows[11].endswith(" 13% |")


def test_render_explains_under_the_table_that_the_rows_are_independent():
    en, et = progress.render(*counts()), progress.render(*counts(), lang="et")
    assert "the layers are independent" in en and "machine drafts as optional hints" in en
    assert "kihid on üksteisest sõltumatud" in et and "masintõlke mustandid on vaid abiks" in et
    for block in (en, et):
        lines = block.splitlines()
        last_row = max(i for i, line in enumerate(lines) if line.startswith("|"))
        assert lines[last_row + 1] == "" and lines[last_row + 2] == progress.LABELS[
            "en" if block is en else "et"]["layers"]


def test_render_shows_a_bar_once_a_planned_check_has_run():
    block = progress.render(*counts(meaning=7900, naturalness=158))
    rows = table(block)
    assert rows[8].endswith("| `█████░░░░░` 50% | n/a |")
    assert rows[9].endswith("| `░░░░░░░░░░` 1% | n/a |")
    assert "Planned" not in block and "ahead of those checks" not in block


def test_render_note_takes_the_proofread_counts_from_the_data():
    block = progress.render(*counts())
    assert "all 400 lines proofread so far come from the owner's in-game testing, ahead of those checks" in block
    assert "[data/translations/images.json](data/translations/images.json)" in block and "ships Estonian" in block
    t, i, s = counts(owner_proofread=1234)
    t["proofread"] = 1300
    block = progress.render(t, i, s)
    assert "1 234 of the 1 300 lines proofread so far come from" in block and not re.search(r"\d,\d", block)


def test_main_replaces_only_the_progress_block(work, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(progress, "load_fonts", lambda content: fonts())
    readme = tmp_path / "README.md"
    readme.write_text(f"# x\n\n{progress.START}\nold\n{progress.END}\n\nrest\n", encoding="utf-8")
    images = tmp_path / "images.json"
    images.write_text(json.dumps({"areas": {"A@0,0,1,1": {"status": "in_pack"}, "B@0,0,1,1": {"status": "approved"},
                                          "C@0,0,1,1": {"status": "keep"}}}), encoding="utf-8")
    progress.main(["--db", str(work / "strings.db"), "--readme", str(readme), "--images", str(images)])
    text = readme.read_text(encoding="utf-8")
    assert text.startswith("# x\n\n<!-- progress:start -->") and text.endswith("<!-- progress:end -->\n\nrest\n")
    assert "| **Text** (11 lines) |" in text and "\nold\n" not in text


def test_render_in_estonian_has_the_same_table_shape():
    en, et = table(progress.render(*counts())), table(progress.render(*counts(), lang="et"))
    assert et[0] == "| Kiht | **Tekst** (15 800 rida) | **Pildid tekstiga** (15 tõlkida) |"
    assert len(et) == len(en) and all(r.count("|") == 4 for r in et)
    assert et[2] == "| **Tõlge** | | |" and et[10] == "| **Inimesed** | | |"
    assert et[4].startswith("| Masintõlke mustandid (abiks tõlkijale): TartuNLP + TranslateGemma")
    assert et[8].endswith("| Plaanis | – |") and et[3].endswith("95% | `██████████` 100% |")
    block = progress.render(*counts(), lang="et")
    assert "kõik 400 seni üle loetud rida pärinevad omaniku mängusisesest testimisest" in block
    t, i, s = counts(owner_proofread=1234)
    t["proofread"] = 1300
    assert "1 300 seni üle loetud reast 1 234 pärinevad" in progress.render(t, i, s, lang="et")
    assert "Plaanis" not in progress.render(*counts(meaning=1, naturalness=1), lang="et")


def test_main_updates_the_estonian_readme_when_it_exists(work, tmp_path, monkeypatch):
    monkeypatch.setattr(progress, "load_fonts", lambda content: fonts())
    images = tmp_path / "images.json"
    images.write_text(json.dumps({"areas": {"A@0,0,1,1": {"status": "in_pack"}}}), encoding="utf-8")
    readme, readme_et = tmp_path / "README.md", tmp_path / "README.et.md"
    args = ["--db", str(work / "strings.db"), "--readme", str(readme), "--images", str(images)]
    readme.write_text(f"{progress.START}\nold\n{progress.END}\n", encoding="utf-8")
    progress.main(args)
    assert not readme_et.exists()
    readme_et.write_text(f"# et\n{progress.START}\nvana\n{progress.END}\nlõpp\n", encoding="utf-8")
    progress.main(args)
    text = readme_et.read_text(encoding="utf-8")
    assert "| **Tekst** (11 rida) |" in text and "vana" not in text and text.endswith("lõpp\n")
    assert "| **Text** (11 lines) |" in readme.read_text(encoding="utf-8")


def test_release_notes_show_the_same_step_table(work, tmp_path):
    Image = pytest.importorskip("PIL.Image")
    from sdvet import release

    content = tmp_path / "content"
    (content / "Fonts").mkdir(parents=True)
    (content / "LooseSprites").mkdir()
    for name in progress.font_audit.SPRITEFONTS:
        (content / "Fonts" / f"{name}.json").write_text(
            json.dumps({"Characters": sorted(fonts()[name])}), encoding="utf-8")
    for name in progress.font_audit.SPRITETEXT:
        Image.new("RGBA", (128, 640)).save(content / "LooseSprites" / f"{name}.png")
    table = release.progress_table(work / "strings.db", content)
    n_images = progress.image_counts(progress.IMAGES)["total"]  # the repo's data/translations/images.json
    assert table.splitlines()[0] == \
        f"| Layer | **Text** (11 lines) | **Images with text** ({n_images} to translate) |"
    assert "| Naturalness score: EstLLM-8B | Planned | n/a |" in table
    assert f"]({release.REPO_URL}/blob/main/data/translations/images.json)" in table and progress.START not in table


def test_main_needs_the_game_fonts(work, tmp_path):
    with pytest.raises(SystemExit, match="--content"):
        progress.main(["--db", str(work / "strings.db"), "--content", str(tmp_path / "nowhere"),
                       "--readme", str(tmp_path / "README.md")])
