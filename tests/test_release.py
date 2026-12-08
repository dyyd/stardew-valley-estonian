"""sdvet.release: release manifest, zip layout and the validator that also runs on uploaded release assets."""

import io
import json
import os
import time
import zipfile

import pytest

from sdvet import build, release

Image = pytest.importorskip("PIL.Image")


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (174, 78), (10, 20, 30, 255)).save(buf, "PNG")
    return buf.getvalue()


PNG = _png()


def make_pack(path, version="0.1.0-alpha.1"):
    (path / "assets" / "data").mkdir(parents=True)
    (path / "assets" / "LanguageButton.png").write_bytes(PNG)
    include = {"Changes": [{"Action": "EditData", "Target": "Strings/UI", "When": {"Language": "et"},
                            "Entries": {"Hello": "Tere"}}]}
    (path / "assets" / "data" / "Strings_UI.json").write_text(json.dumps(include), encoding="utf-8")
    content = {"Format": "2.9.0", "Changes": [
        *build.language_changes(),
        {"Action": "Load", "Target": build.BUTTON_ASSET, "FromFile": "assets/LanguageButton.png"},
        {"Action": "Include", "FromFile": "assets/data/Strings_UI.json"},
    ]}
    (path / "content.json").write_text(json.dumps(content), encoding="utf-8")
    (path / "manifest.json").write_text(json.dumps(release.release_manifest(version)), encoding="utf-8")
    (path / "LICENSE.md").write_text("# Licence\n\nAll rights reserved.\n", encoding="utf-8")
    return path


def zipped(pack, tmp_path, extra=None):
    dest = tmp_path / "out.zip"
    release.write_zip(pack, dest)
    if extra:
        with zipfile.ZipFile(dest, "a") as zf:
            for name, data in extra.items():
                zf.writestr(name, data)
    return dest.read_bytes()


def test_release_manifest_fields():
    m = release.release_manifest("0.1.0-alpha.1")
    assert m["Name"] == "Eesti keel" and m["Version"] == "0.1.0-alpha.1"
    assert m["UniqueID"] == build.UNIQUE_ID
    assert m["ContentPackFor"] == {"UniqueID": "Pathoschild.ContentPatcher", "MinimumVersion": "2.9.0"}
    assert "UpdateKeys" not in m  # no placeholder unless it is a valid key
    assert release.release_manifest("1.0.0", ["GitHub:dyyd/stardew-valley-estonian"])["UpdateKeys"] == [
        "GitHub:dyyd/stardew-valley-estonian"]
    with pytest.raises(release.ReleaseError):
        release.release_manifest("1.0.0", ["TODO"])


@pytest.mark.parametrize("v", ["0.1.0-alpha.1", "1.2.3", "1.0.0-rc.1+build.5"])
def test_semver_accepted(v):
    assert release.check_version(v) == v


@pytest.mark.parametrize("v", ["v0.1.0", "0.1", "0.1.0-", "01.0.0", "0.1.0 dev"])
def test_semver_rejected(v):
    with pytest.raises(release.ReleaseError):
        release.check_version(v)


def test_zip_holds_exactly_the_mod_folder_and_validates(tmp_path):
    data = zipped(make_pack(tmp_path / "p"), tmp_path)
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert all(n.startswith("[CP] Eesti keel/") for n in names)
    assert "[CP] Eesti keel/manifest.json" in names and "[CP] Eesti keel/LICENSE.md" in names
    assert release.validate_zip(data, "0.1.0-alpha.1") == []


def test_the_translation_licence_is_required(tmp_path):
    pack = make_pack(tmp_path / "p")
    (pack / "LICENSE.md").unlink()
    assert any("LICENSE.md missing" in e for e in release.validate_zip(zipped(pack, tmp_path)))
    (pack / "LICENSE.md").write_text("  \n")
    assert any("LICENSE.md is empty" in e for e in release.validate_zip(zipped(pack, tmp_path)))


def test_zip_is_reproducible(tmp_path):
    pack = make_pack(tmp_path / "p")
    a = zipped(pack, tmp_path)
    os.utime(pack / "content.json", (time.time() + 100, time.time() + 100))
    assert zipped(pack, tmp_path) == a


@pytest.mark.parametrize("extra, problem", [
    ({"[CP] Eesti keel/content.json.bak": "{}"}, "stray file"),
    ({"[CP] Eesti keel/SMAPI-latest.log": "x"}, "stray file"),
    ({"[CP] Eesti keel/strings.db": "x"}, "stray file"),
    ({"[CP] Eesti keel/assets/extra.png": PNG}, "not referenced"),
    ({"[CP] Eesti keel/.DS_Store": "x"}, "hidden file"),
    ({"README.md": "x"}, "outside"),
    ({"[CP] Eesti keel/../evil.json": "{}"}, "unsafe path"),
])
def test_stray_files_are_rejected(tmp_path, extra, problem):
    errors = release.validate_zip(zipped(make_pack(tmp_path / "p"), tmp_path, extra))
    assert any(problem in e for e in errors), errors


def test_manifest_problems_are_reported(tmp_path):
    pack = make_pack(tmp_path / "p")
    m = json.loads((pack / "manifest.json").read_text())
    m["Name"] = "Eesti keel (dev)"
    m["ContentPackFor"]["MinimumVersion"] = "2.8.0"
    m["UpdateKeys"] = []
    (pack / "manifest.json").write_text(json.dumps(m))
    errors = release.validate_zip(zipped(pack, tmp_path), "0.2.0")
    assert any("Name" in e for e in errors)
    assert any("MinimumVersion" in e for e in errors)
    assert any("UpdateKeys" in e for e in errors)
    assert any("expected '0.2.0'" in e for e in errors)


def test_broken_json_missing_file_and_unconditioned_patch(tmp_path):
    pack = make_pack(tmp_path / "p")
    (pack / "assets" / "data" / "Strings_UI.json").write_text(json.dumps({"Changes": [
        {"Action": "EditData", "Target": "Strings/UI", "Entries": {"Hello": 'Tere <x id="1"/>'}}]}))
    content = json.loads((pack / "content.json").read_text())
    content["Changes"].append({"Action": "Include", "FromFile": "assets/data/Missing.json"})
    (pack / "content.json").write_text(json.dumps(content))
    errors = release.validate_zip(zipped(pack, tmp_path))
    assert any("Missing.json is not in the zip" in e for e in errors)
    assert any("not conditioned on Language" in e for e in errors)
    assert any("leftover placeholder" in e for e in errors)
    (pack / "content.json").write_text("{not json")
    assert any("invalid JSON" in e for e in release.validate_zip(zipped(pack, tmp_path)))


def test_reuse_needs_a_build_newer_than_the_db(tmp_path):
    pack = make_pack(tmp_path / "p")
    db = tmp_path / "s.db"
    db.write_bytes(b"")
    os.utime(pack / "content.json", (time.time() - 100, time.time() - 100))
    with pytest.raises(release.ReleaseError, match="older"):
        release.check_reusable(pack, db)
    os.utime(pack / "content.json", (time.time() + 100, time.time() + 100))
    release.check_reusable(pack, db)


def test_release_from_a_reused_build_writes_zip_checksum_and_notes(tmp_path, monkeypatch):
    pack = make_pack(tmp_path / "p", version="0.0.1")
    (pack / "LICENSE.md").unlink()  # the release adds it from the repo
    licence = tmp_path / "LICENSE-TRANSLATION.md"
    licence.write_text("# Translation licence\n", encoding="utf-8")
    db = tmp_path / "s.db"
    db.write_bytes(b"")
    os.utime(pack / "content.json", (time.time() + 100, time.time() + 100))
    monkeypatch.setattr(release, "progress_table", lambda db: "| | Translated |\n|---|---|")
    approved, releases = tmp_path / "fps.json", tmp_path / "releases"
    with pytest.raises(release.ReleaseError, match="LanguageButton"):  # no approved fingerprint yet
        release.make_release("0.1.0-alpha.1", db, tmp_path / "content", tmp_path / "dist", reuse=pack,
                             licence=licence, approved=approved, releases=releases)
    from sdvet import image_fingerprints as fp
    fp.save({"LanguageButton": {"card": None, "file": "LanguageButton.png",
                                "fingerprint": fp.pixel_hash(Image.open(pack / "assets" / "LanguageButton.png"))}},
            approved)
    out = release.make_release("0.1.0-alpha.1", db, tmp_path / "content", tmp_path / "dist", reuse=pack,
                               licence=licence, approved=approved, releases=releases)
    manifest = json.loads(out["images"].read_text())
    assert out["images"] == releases / "images-0.1.0-alpha.1.json"
    assert list(manifest["areas"]) == ["LanguageButton"] and manifest["version"] == "0.1.0-alpha.1"
    assert out["zip"].name == "EestiKeel-0.1.0-alpha.1.zip"
    zf = zipfile.ZipFile(out["zip"])
    m = json.loads(zf.read("[CP] Eesti keel/manifest.json"))
    assert m["Version"] == "0.1.0-alpha.1"
    assert zf.read("[CP] Eesti keel/LICENSE.md") == licence.read_bytes()
    digest, name = out["sha256"].read_text().split()
    assert name == out["zip"].name and digest == release.sha256(out["zip"])
    notes = out["notes"].read_text()
    assert "| | Translated |" in notes and "#installing" in notes and "Content Patcher" in notes
    assert digest in notes and "pre-release" in notes
    assert "all rights reserved" in notes and "re-uploads" in notes
    assert sorted(p.name for p in (tmp_path / "dist").iterdir()) == [
        "EestiKeel-0.1.0-alpha.1.sha256", "EestiKeel-0.1.0-alpha.1.zip", "release-notes-0.1.0-alpha.1.md"]
    assert json.loads((pack / "manifest.json").read_text())["Version"] == "0.0.1"  # the reused build is untouched
    with pytest.raises(release.ReleaseError, match="licence"):
        release.make_release("0.1.0", db, tmp_path / "content", tmp_path / "dist", reuse=pack,
                             licence=tmp_path / "missing.md", approved=approved, releases=releases)


def test_leftover_placeholder_in_fields_edit(tmp_path):
    pack = make_pack(tmp_path / "p")
    (pack / "assets" / "data" / "Strings_UI.json").write_text(json.dumps({"Changes": [
        {"Action": "EditData", "Target": "Strings/UI", "When": {"Language": "et"},
         "Fields": {"Hat": {"1": 'Müts <x id="1"/>'}}}]}))
    errors = release.validate_zip(zipped(pack, tmp_path))
    assert errors == ["Strings/UI/Hat field 1: leftover placeholder"]


def test_consistency_check_warns_or_fails_with_strict(tmp_path, capsys, monkeypatch):
    from sdvet import consistency
    from sdvet.db import Store

    store = Store(tmp_path / "c.db")  # invented: one line in two places, translated two ways
    store.bulk_upsert([dict(asset="Strings/UI", key=k, en="Go home.", sources={}, grp="ui") for k in ("a", "b")])
    for k, et in (("a", "Mine koju."), ("b", "Kõnni koju.")):
        store.add_candidate(store.row_id("Strings/UI", k), "claude-opus-5-5", "eng", et, [])
    store.db.close()
    monkeypatch.setattr(consistency, "load_decisions", lambda path=None: [])
    release.check_consistency(tmp_path / "c.db")
    assert "warning: consistency: 1 findings in 2 rows" in capsys.readouterr().out
    with pytest.raises(release.ReleaseError, match="identical 1"):
        release.check_consistency(tmp_path / "c.db", strict=True)
    assert build.consistency_warning(Store(tmp_path / "c.db"), {"ui"}).counts()["identical"] == 1
    assert "warning: consistency" in capsys.readouterr().out
