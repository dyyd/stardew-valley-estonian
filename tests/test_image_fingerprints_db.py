"""Approved image fingerprints in the master DB (issue #83): the DB is the source of truth, the review server never
writes the repo, ``sdvet.export_translations`` writes image-fingerprints.json and ``--check --db`` catches drift, the
one-time import merges the committed file with a working-tree copy. Invented keys and hashes only."""

import json
import shutil
import subprocess
import threading
import urllib.request

import pytest
from test_review_images import imgdir  # noqa: F401 - the Images tab fixture (invented areas)

from sdvet import dbdump, export_translations, translations
from sdvet import image_fingerprints as fp
from sdvet.db import Store
from sdvet.review import images as im
from sdvet.review.server import make_server

K1, K2, K3 = "Sheets/Signs@1,1,8,3", "Sheets/Signs@20,1,8,3", "LanguageButton"


def rec(fingerprint, day="2026-12-01", by="seed", card="Sheets/Signs@0,0,10,5"):
    return {"card": card, "file": "Text_x.png", "fingerprint": fingerprint, "recipe": "r" * 16, "approved": day,
            "by": by}


def test_db_round_trip_is_the_files_format(tmp_path):
    store = Store(tmp_path / "s.db")
    areas = {K1: rec("a" * 16), K3: dict(rec("b" * 16), card=None)}
    fp.save(areas, tmp_path / "f.json")
    assert fp.import_json(store.db, tmp_path / "f.json") == {"in_file": 2, "added": 2, "replaced": 0, "kept": 0}
    assert fp.db_load(store.db) == fp.load(tmp_path / "f.json")
    assert fp.export_json(store.db, tmp_path / "out.json") is True
    assert (tmp_path / "out.json").read_text() == (tmp_path / "f.json").read_text()
    assert fp.export_json(store.db, tmp_path / "out.json") is False  # unchanged
    # importing again changes nothing; the DB wins over a different file unless --replace
    fp.save({K1: rec("c" * 16)}, tmp_path / "g.json")
    assert fp.import_json(store.db, tmp_path / "g.json")["kept"] == 1
    assert fp.db_load(store.db)[K1]["fingerprint"] == "a" * 16
    assert fp.import_json(store.db, tmp_path / "g.json", replace=True)["replaced"] == 1
    assert fp.db_load(store.db)[K1]["fingerprint"] == "c" * 16
    assert fp.export_json(Store(tmp_path / "empty.db").db, tmp_path / "x.json") is None  # nothing: file left alone
    assert not (tmp_path / "x.json").exists()


def test_readonly_db_without_the_table_has_no_fingerprints(tmp_path):
    import sqlite3
    sqlite3.connect(tmp_path / "old.db").close()
    assert fp.db_load(Store(tmp_path / "old.db", readonly=True).db) == {}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def make_repo(tmp_path, areas):
    repo = tmp_path / "repo"
    path = repo / "data" / "translations" / translations.FINGERPRINTS_FILE
    path.parent.mkdir(parents=True)
    fp.save(areas, path)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "seed")
    return repo, path


def test_import_merges_the_committed_file_with_uncommitted_approvals(tmp_path, capsys):
    repo, path = make_repo(tmp_path, {K1: rec("a" * 16), K2: rec("b" * 16)})
    # the VM's working tree: one approval changed today, one new, one committed key missing from it
    fp.save({K1: rec("d" * 16, day="2026-12-08", by="owner-review"), K3: rec("e" * 16, day="2026-12-08")}, path)
    assert fp.git_file(repo) == {K1: rec("a" * 16), K2: rec("b" * 16)}
    db = tmp_path / "s.db"
    fp.main(["import", "--db", str(db), "--repo", str(repo), "--dry-run"])
    assert "3 merged" in capsys.readouterr().out and not fp.db_load(Store(db).db)
    fp.main(["import", "--db", str(db), "--repo", str(repo)])
    got = fp.db_load(Store(db).db)
    assert {k: v["fingerprint"] for k, v in got.items()} == {K1: "d" * 16, K2: "b" * 16, K3: "e" * 16}
    assert got[K1]["by"] == "owner-review"
    # after the import a checkout of the file loses nothing: the export writes it all back
    git(repo, "checkout", "--", ".")
    fp.export_json(Store(db).db, path)
    assert {k: v["fingerprint"] for k, v in fp.load(path).items()} == {K1: "d" * 16, K2: "b" * 16, K3: "e" * 16}
    # the newer approval wins in a merge; a tie goes to the later file
    assert fp.merge({K1: rec("a" * 16, day="2026-12-09")}, {K1: rec("b" * 16, day="2026-12-08")})[K1]["fingerprint"] \
        == "a" * 16
    assert fp.merge({K1: rec("a" * 16)}, {K1: rec("b" * 16)})[K1]["fingerprint"] == "b" * 16


def test_export_writes_the_fingerprints_and_check_finds_drift(tmp_path, capsys):
    db = tmp_path / "s.db"
    store = Store(db)
    store.upsert_string("Strings/Invented", "A", "Invented line", {})
    fp.db_store(store.db, {K1: rec("a" * 16)})
    out = tmp_path / "export"
    export_translations.main(["--db", str(db), "--out", str(out), "--content", str(tmp_path / "no-content")])
    assert fp.load(out / translations.FINGERPRINTS_FILE)[K1]["fingerprint"] == "a" * 16
    export_translations.main(["--check", "--out", str(out), "--db", str(db)])
    assert "no drift" in capsys.readouterr().out
    fp.db_store(store.db, {K1: rec("f" * 16, day="2026-12-08")})  # a pick after the export
    with pytest.raises(SystemExit):
        export_translations.main(["--check", "--out", str(out), "--db", str(db)])
    assert f"{translations.FINGERPRINTS_FILE}: differs from the database" in capsys.readouterr().out
    export_translations.main(["--check", "--out", str(out)])  # CI: no DB, only the format


def test_dump_keeps_the_fingerprints(tmp_path):
    store = Store(tmp_path / "s.db")
    fp.db_store(store.db, {K1: rec("a" * 16)})
    store.db.close()
    man = dbdump.dump(tmp_path / "s.db", tmp_path / "dump")
    assert man["tables"]["image_fingerprints"] == 1
    row = json.loads((tmp_path / "dump" / "tables" / "image_fingerprints.jsonl").read_text())
    assert row["key"] == K1 and row["fingerprint"] == "a" * 16


def test_a_pick_goes_to_the_db_and_the_export_and_never_touches_the_repo(imgdir, tmp_path):  # noqa: F811
    d, tex = imgdir
    seed = {"Maps/fall_village@10,10,20,8": rec("a" * 16, card="Maps/spring_village@10,10,20,8")}
    repo, path = make_repo(tmp_path, seed)
    rep = json.loads((d / "previews" / "E2" / "report.json").read_text())
    rep["areas"][0]["options"][0].update(file="g00a00.c0.png",
                                         fingerprints={"Maps/spring_village@10,10,20,8": "c" * 16})
    (d / "previews" / "E2" / "report.json").write_text(json.dumps(rep))
    db = tmp_path / "strings.db"
    Store(db).db.close()
    imageset = im.ImageSet(d, textures=tex, approved=path, releases=tmp_path / "releases")
    box, ready = {}, threading.Event()

    def run():
        box["server"] = make_server(db, port=0, imageset=imageset)
        ready.set()
        box["server"].serve_forever()

    threading.Thread(target=run, daemon=True).start()
    assert ready.wait(10)
    try:
        url = f"http://127.0.0.1:{box['server'].server_address[1]}/api/images/feedback"
        body = {"area": "Maps/spring_village@10,10,20,8", "action": "approve",
                "choice": {"page": "E2", "file": "g00a00.c0.png", "label": "LAUD"}}
        req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            res = json.loads(r.read())
    finally:
        box["server"].shutdown()
        box["server"].server_close()
    assert res["fingerprints_approved"] == ["Maps/spring_village@10,10,20,8"]
    assert git(repo, "status", "--porcelain") == ""  # the server wrote nothing in the checkout
    got = fp.db_load(Store(db).db)  # the committed file was seeded into the DB at start, the pick added
    assert {k: v["fingerprint"] for k, v in got.items()} == {"Maps/fall_village@10,10,20,8": "a" * 16,
                                                             "Maps/spring_village@10,10,20,8": "c" * 16}
    Store(db).upsert_string("Strings/Invented", "A", "Invented line", {})
    export_translations.main(["--db", str(db), "--out", str(path.parent), "--content", str(tmp_path / "no-content")])
    assert fp.load(path)["Maps/spring_village@10,10,20,8"]["fingerprint"] == "c" * 16
    assert "image-fingerprints.json" in git(repo, "status", "--porcelain")  # the export is what changes the repo
    shutil.rmtree(repo)
