from sdvet.batches import validate


BATCH = {"batch": "b", "rows": [
    {"id": 1, "en": 'Hi, <x id="1"/>!'},
    {"id": 2, "en": "Thanks!"},
]}


def test_valid_output_has_no_problems():
    out = {"batch": "b", "rows": [{"id": 1, "et": 'Tere, <x id="1"/>!'}, {"id": 2, "et": "Aitäh!"}]}
    assert validate(BATCH, out) == {1: [], 2: []}


def test_reports_missing_rows_bad_placeholders_and_leftover_english():
    out = {"batch": "b", "rows": [{"id": 1, "et": "Tere!"}]}
    assert validate(BATCH, out) == {1: ["missing:1"], 2: ["no_output"]}


def test_flags_unchanged_english_and_wrong_batch():
    batch = {"batch": "b", "rows": [{"id": 1, "en": 'Welcome back, <x id="1"/>!'}]}
    out = {"batch": "other", "rows": [{"id": 1, "et": 'Welcome back, <x id="1"/>!'}]}
    result = validate(batch, out)
    assert "batch_mismatch" in result[1] and "untranslated" in result[1]


def test_short_capitalised_names_may_stay_identical():
    lines = ["Gunther", "Pelican Town", "Sombrero", 'Mr. <x id="1"/>', "25 Calico", "Cave Carrot Seeds",
             "Hello there", "Good morning now", "Thanks for coming"]
    batch = {"batch": "b", "rows": [{"id": i, "en": en} for i, en in enumerate(lines, 1)]}
    out = {"batch": "b", "rows": [{"id": r["id"], "et": r["en"]} for r in batch["rows"]]}
    result = validate(batch, out)
    assert [i for i, probs in result.items() if "untranslated" in probs] == [7, 8, 9]
