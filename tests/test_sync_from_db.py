"""``sdvet.sync_from_db``: the db-backup branch, restored with your game files, exports exactly what the master
database exports (text files, images.json, image-fingerprints.json), and an old backup without the image tables is
said so. Synthetic game files, invented areas and hashes only."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

from test_translations import translated

from sdvet import dbdump, export_translations, sync_from_db, translations
from sdvet import image_fingerprints as fp
from sdvet.db import IMAGE_GROUP, IMAGE_REVIEWER, Store
from sdvet.review import images as im

ROOT = Path(__file__).resolve().parents[1]
AREA = "Maps/Invented@1,2,30,8"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def master(tmp_path):
    """The VM's database: text decisions, an image row with its status and Estonian, an approved fingerprint and a
    pick in the Images tab."""
    content, store = translated(tmp_path)
    store.upsert_string(AREA.split("@")[0], AREA, "INVENTED SIGN", {}, grp=IMAGE_GROUP)
    sid = store.row_id(AREA.split("@")[0], AREA)
    store.add_review(sid, "edit", "LEIUTATUD SILT", reviewer=IMAGE_REVIEWER)
    with store.db:
        store.db.execute("INSERT INTO image_texts (string_id, status, source, regions, why, synced) VALUES "
                         "(?, 'approved', 'review-tool', ?, '[]', '2026-12-08')", (sid, json.dumps([AREA])))
    fp.db_store(store.db, {AREA: {"card": AREA, "fingerprint": "a" * 16, "approved": "2026-12-08",
                                  "by": "owner-review"}})
    im.Feedback(store.db).add(AREA, "approve", text="LEIUTATUD SILT",
                              choice={"page": "E2", "file": "g00a00.c0.png", "label": "LEIUTATUD SILT"})
    from sdvet import segments
    with store.db:  # a Consistency tab decision: its group_key (NOT NULL) is stripped from the dump
        store.db.executescript(segments.SCHEMA)
        store.db.execute("INSERT INTO consistency_decisions (group_key, action, text, en, reason) VALUES "
                         "('seg:invented sign', 'canonical', 'LEIUTATUD SILT', 'INVENTED SIGN', 'same everywhere')")
    store.db.close()
    return content, tmp_path / "live.db"


def backup_repo(tmp_path, db):
    """A repo whose db-backup branch holds the dump of ``db``, as tools/backup_db_branch.py makes it."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "db-backup")
    dbdump.dump(db, repo)
    shutil.copyfile(ROOT / "src" / "sdvet" / "dbdump.py", repo / "restore.py")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "DB backup")
    return repo, git(repo, "rev-parse", "HEAD").strip()


def test_the_backup_exports_what_the_master_exports(tmp_path):
    content, db = master(tmp_path)
    repo, rev = backup_repo(tmp_path, db)
    manifest = sync_from_db.unpack(rev, tmp_path / "work" / "backup", repo)
    assert sync_from_db.check_manifest(manifest) == []
    extracted = tmp_path / "work" / "extracted.db"
    sync_from_db.extract(content, extracted)
    stats = sync_from_db.restore(tmp_path / "work" / "backup", extracted, tmp_path / "work" / "strings.db")
    assert stats["unresolved references"] == 0 and stats["not in the game files"] == 1  # the image row
    want = export_translations.expected(Store(db, readonly=True))
    got = export_translations.expected(Store(tmp_path / "work" / "strings.db", readonly=True))
    assert translations.IMAGES_FILE in want and translations.FINGERPRINTS_FILE in want
    assert got == want
    # the command: into an export folder, as it writes data/translations
    out = tmp_path / "export"
    sync_from_db.export(tmp_path / "work" / "strings.db", None, out)
    assert json.loads((out / translations.IMAGES_FILE).read_text())["areas"][AREA]["et"] == "LEIUTATUD SILT"
    assert fp.load(out / translations.FINGERPRINTS_FILE)[AREA]["fingerprint"] == "a" * 16
    assert "INVENTED" not in "".join(p.read_text() for p in out.rglob("*.json"))  # no English in the export


def test_an_old_backup_without_the_image_tables_is_reported(tmp_path):
    content, db = master(tmp_path)
    repo, rev = backup_repo(tmp_path, db)
    for t in ("image_texts", "image_fingerprints"):
        (repo / "tables" / f"{t}.jsonl").unlink()
    man = json.loads((repo / "manifest.json").read_text())
    man["tables"] = {t: n for t, n in man["tables"].items() if not t.startswith("image_")}
    (repo / "manifest.json").write_text(json.dumps(man))
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "old")
    notes = sync_from_db.check_manifest(sync_from_db.unpack("HEAD", tmp_path / "b", repo))
    assert len(notes) == 2 and all("left as it is" in n for n in notes)


def test_cli_without_game_content_says_where_it_looked(tmp_path, monkeypatch):
    monkeypatch.setenv("SDVET_CONTENT", str(tmp_path / "missing"))
    r = subprocess.run([sys.executable, "-m", "sdvet.sync_from_db", "--rev", "HEAD"], cwd=ROOT, capture_output=True,
                       text=True)
    assert r.returncode != 0 and "content" in r.stderr
