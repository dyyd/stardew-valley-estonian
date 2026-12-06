"""sdvet.corrections: the correction data the tools read from outside the repo."""

import pytest

from sdvet import corrections as c


def test_key_and_id_edits_round_trip(tmp_path):
    keyed = {("Strings/UI", "A"): "Uus tekst", ("Strings/UI", "B"): [("vana", "uus"), ("üks", "kaks")]}
    by_id = {7: [("kass", "koer")]}
    path = tmp_path / "x.json"
    c.save(path, {"edits": c.key_items(keyed), "auto": c.id_items(by_id)})
    data = c.load(path)
    assert c.key_edits(data["edits"]) == keyed
    assert c.id_edits(data["auto"]) == by_id
    assert "Uus tekst" in path.read_text(encoding="utf-8")  # kept readable: no \u escapes


def test_missing_file_says_where_the_data_lives(tmp_path):
    with pytest.raises(c.DataError, match="outside the repo"):
        c.load(tmp_path / "nope.json")


def test_default_path_is_one_file_per_tool():
    assert c.default_path("apply_ui_fixes").name == "apply_ui_fixes.json"
    assert c.default_path("apply_ui_fixes").parent == c.DEFAULT_DIR


@pytest.mark.parametrize("items", [
    [{"asset": "S", "key": "A", "text": "x"}, {"asset": "S", "key": "A", "text": "y"}],
    [{"asset": "S", "key": "A"}],
    [{"asset": "S", "key": "A", "text": "x", "replace": [["a", "b"]]}],
    [{"asset": "S", "key": "A", "replace": [["only one"]]}],
])
def test_bad_key_edits_are_rejected(items):
    with pytest.raises(c.DataError):
        c.key_edits(items)


def test_duplicate_id_edit_is_rejected():
    with pytest.raises(c.DataError):
        c.id_edits([{"id": 1, "replace": [["a", "b"]]}, {"id": "1", "replace": [["c", "d"]]}])
