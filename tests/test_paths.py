"""sdvet.paths: where the unpacked game content is (flag > $SDVET_CONTENT > first usual place that exists)."""

from pathlib import Path

import pytest

from sdvet import build, paths


@pytest.fixture
def places(tmp_path, monkeypatch):
    """Two usual places under tmp_path (neither exists yet) and no SDVET_CONTENT."""
    monkeypatch.delenv(paths.ENV, raising=False)
    first, second = tmp_path / "home" / "content-unpacked", tmp_path / "repo" / "content"
    monkeypatch.setattr(paths, "candidates", lambda: [first, second])
    return first, second


def test_first_existing_usual_place_wins(places):
    first, second = places
    assert paths.find_content() is None
    second.mkdir(parents=True)
    assert paths.find_content() == second
    first.mkdir(parents=True)
    assert paths.find_content() == first


def test_flag_beats_env_beats_usual_places(places, tmp_path, monkeypatch):
    places[0].mkdir(parents=True)
    monkeypatch.setenv(paths.ENV, str(tmp_path / "env"))
    assert paths.find_content() == tmp_path / "env"  # taken as given, even if missing
    assert paths.find_content(tmp_path / "flag") == tmp_path / "flag"
    monkeypatch.setenv(paths.ENV, "~/x")
    assert paths.find_content() == Path("~/x").expanduser()


def test_missing_content_names_the_env_var(places, tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match=paths.ENV):
        paths.game_content()
    monkeypatch.setenv(paths.ENV, str(tmp_path / "typo"))
    with pytest.raises(SystemExit, match=f"from {paths.ENV}"):
        paths.game_content()


def test_usual_places_start_with_the_home_folder():
    assert paths.candidates()[0] == Path("~/sdvet/content-unpacked").expanduser()
    assert paths.candidates()[-1] == paths.ROOT / "content"


def test_build_without_content_flag_reports_the_env_var(places, tmp_path):
    with pytest.raises(SystemExit, match=paths.ENV):
        build.main(["--groups", "ui", "--out", str(tmp_path / "pack"), "--db", str(tmp_path / "s.db")])
