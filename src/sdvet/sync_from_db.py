"""Bring the master database's decisions into git from the ``db-backup`` branch, on a laptop (no commit on the VM).

    uv run python -m sdvet.sync_from_db [--content ~/sdvet/content-unpacked] [--remote origin] [--rev REV]
                                        [--extracted DB] [--keep DIR] [--pr [--branch NAME]]

The VM's checkout is pull-only, so what the owner decides there (the review tool's text, the Images tab's picks and
approved fingerprints) lives only in its database. ``tools/backup_db_branch.py --push`` on the VM sends a dump of
that database (without game text) to the ``db-backup`` branch; this command turns it into the committed export:

1. fetches ``db-backup`` from ``--remote`` (or takes ``--rev``);
2. unpacks it (``git archive``) into a temporary folder and rebuilds the database with the branch's own
   ``restore.py``, after ``sdvet.extract`` has read your game files (``--content``; ``--extracted`` reuses a database
   ``sdvet.extract`` made): the backup strips the English and the official translations, the restore puts them back;
3. runs ``sdvet.export_translations --db <restored> --content <content>`` into this checkout's ``data/translations``
   (the text files, images.json, image-fingerprints.json, and source-hashes.json from your game files);
4. shows ``git diff --stat`` of ``data/translations``; with ``--pr`` it creates a branch (``db-sync/<backup date>``),
   commits only ``data/translations`` and opens a pull request with ``gh``.

What the export needs and the backup holds: ``strings`` (asset, key, hash, group, status; ``en`` and ``sources``
come back from your game files), ``candidates`` and ``reviews`` (the shipped text: ``build.choose``),
``image_texts`` with the image rows' ``image-sync`` reviews (images.json), and ``image_fingerprints``
(image-fingerprints.json). ``image_feedback`` is in the backup without its texts and choices: the export does not
read it, but the Images tab's decisions.json and the fingerprint backfill need the VM's own database. The image rows'
English (the transcription of the text drawn in the image) is not in the game files and comes back empty: no
exported file holds it. A backup made before the image tables were dumped leaves images.json and
image-fingerprints.json as they are (said in the output).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from sdvet import paths, translations

ROOT = Path(__file__).resolve().parents[2]
BRANCH = "db-backup"
NEEDED = ("strings", "candidates", "reviews")  # the text export
IMAGE_TABLES = ("image_texts", "image_fingerprints")  # images.json, image-fingerprints.json


def git(*args, cwd: Path = ROOT, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, check=check, text=True, capture_output=capture)


def fetch(remote: str, repo: Path = ROOT) -> str:
    """Fetch db-backup from ``remote``; returns the fetched commit."""
    git("fetch", "--quiet", remote, f"{BRANCH}:refs/remotes/{remote}/{BRANCH}", cwd=repo)
    return git("rev-parse", f"refs/remotes/{remote}/{BRANCH}", cwd=repo).stdout.strip()


def unpack(rev: str, dest: Path, repo: Path = ROOT) -> dict:
    """The backup at ``rev`` as files in ``dest``; returns its manifest."""
    dest.mkdir(parents=True, exist_ok=True)
    tar = dest.parent / f"{dest.name}.tar"
    with tar.open("wb") as f:
        subprocess.run(["git", "archive", "--format=tar", rev], cwd=repo, check=True, stdout=f)
    with tarfile.open(tar) as t:
        try:
            t.extractall(dest, filter="data")
        except TypeError:  # Python without extraction filters (before 3.10.12)
            t.extractall(dest)
    tar.unlink()
    return json.loads((dest / "manifest.json").read_text(encoding="utf-8"))


def check_manifest(manifest: dict) -> list[str]:
    """What the export will lack with this backup (empty: everything is there)."""
    tables = manifest.get("tables", {})
    out = [f"the backup has no {t} table: the text export cannot be made" for t in NEEDED if t not in tables]
    for t, file in zip(IMAGE_TABLES, (translations.IMAGES_FILE, translations.FINGERPRINTS_FILE)):
        if not tables.get(t):
            out.append(f"the backup has no {t} rows (made before they were dumped, or none yet): {file} is left as "
                       "it is; run tools/backup_db_branch.py --push on the VM again")
    return out


def restore(backup: Path, extracted: Path, out: Path) -> dict:
    """The branch's own restore.py (standard library only) on the backup and an extracted DB."""
    r = subprocess.run([sys.executable, "-I", str(backup / "restore.py"), str(backup), str(extracted), str(out)],
                       check=True, text=True, capture_output=True)
    return json.loads(r.stdout)


def extract(content: Path, out: Path) -> None:
    subprocess.run([sys.executable, "-m", "sdvet.extract", str(content), str(out)], check=True, cwd=ROOT,
                   capture_output=True, text=True)


def export(db: Path, content: Path | None, out: Path) -> str:
    args = [sys.executable, "-m", "sdvet.export_translations", "--db", str(db), "--out", str(out)]
    if content is not None:
        args += ["--content", str(content)]
    r = subprocess.run(args, check=True, cwd=ROOT, text=True, capture_output=True)
    return r.stdout


def backup_date(rev: str, repo: Path = ROOT) -> str:
    return git("log", "-1", "--format=%cs", rev, cwd=repo).stdout.strip()


def open_pr(rev: str, branch: str, out: Path, repo: Path = ROOT) -> str:
    """Commit ``out`` (data/translations) on a new branch and open a pull request; returns its URL."""
    rel = out.resolve().relative_to(repo.resolve()).as_posix()
    git("switch", "-c", branch, cwd=repo)
    git("add", "--", rel, cwd=repo)
    msg = (f"Export the master database's decisions (db-backup {rev[:10]})\n\n"
           f"python -m sdvet.sync_from_db: db-backup {rev} restored with your game files and exported to {rel}.")
    git("commit", "-q", "-m", msg, "--", rel, cwd=repo)
    git("push", "-u", "origin", branch, cwd=repo)
    body = (f"The VM database's decisions, from `db-backup` {rev[:10]} ({backup_date(rev, repo)}), exported with "
            "`python -m sdvet.sync_from_db` (restore + `sdvet.export_translations`). Only `data/translations` "
            "changes.")
    r = subprocess.run(["gh", "pr", "create", "--head", branch, "--title",
                        f"Export the DB's decisions (db-backup {backup_date(rev, repo)})", "--body", body],
                       cwd=repo, check=True, text=True, capture_output=True)
    return r.stdout.strip()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.sync_from_db", description=__doc__.split("\n")[0])
    ap.add_argument("--content", type=Path, help="unpacked game content (default $SDVET_CONTENT or a usual place)")
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--rev", help=f"a commit of {BRANCH} to use instead of fetching")
    ap.add_argument("--extracted", type=Path, help="a database sdvet.extract already made from the game content")
    ap.add_argument("--out", type=Path, default=translations.EXPORT_DIR, help="export folder (default data/translations)")
    ap.add_argument("--keep", type=Path, help="keep the unpacked backup and the restored database in this folder")
    ap.add_argument("--pr", action="store_true", help="commit data/translations on a new branch and open a PR")
    ap.add_argument("--branch", help="branch for --pr (default db-sync/<backup date>)")
    a = ap.parse_args(argv)
    content = paths.find_content(a.content)
    if a.extracted is None and (content is None or not content.is_dir()):
        sys.exit("error: " + paths.not_found_message())
    if a.pr and not a.out.resolve().is_relative_to(ROOT):
        sys.exit("error: --pr commits data/translations of this checkout: leave --out as it is")
    if a.pr and git("status", "--porcelain", "--", str(a.out)).stdout.strip():
        sys.exit(f"error: {a.out} has uncommitted changes: commit or discard them before --pr")
    rev = a.rev or fetch(a.remote)
    with tempfile.TemporaryDirectory(prefix="sdvet-sync-") as tmp:
        work = a.keep.expanduser().resolve() if a.keep else Path(tmp)
        work.mkdir(parents=True, exist_ok=True)
        manifest = unpack(rev, work / "backup")
        print(f"{BRANCH} {rev[:10]} ({backup_date(rev)}): " + ", ".join(f"{t} {n}" for t, n in
                                                                     manifest["tables"].items()))
        problems = check_manifest(manifest)
        for p in problems:
            print("note: " + p)
        if any("cannot be made" in p for p in problems):
            sys.exit(1)
        extracted = a.extracted.expanduser() if a.extracted else work / "extracted.db"
        if a.extracted is None:
            extracted.unlink(missing_ok=True)
            extract(content, extracted)
        restored = work / "strings.db"
        restored.unlink(missing_ok=True)
        stats = restore(work / "backup", extracted, restored)
        print(f"restored {restored if a.keep else 'a temporary database'}: "
              f"{stats['not in the game files']} rows not in your game files (the image rows among them), "
              f"{stats['English changed']} with other English, {stats['unresolved references']} unresolved references")
        print(export(restored, content if content and content.is_dir() else None, a.out).rstrip())
    if not a.out.resolve().is_relative_to(ROOT):
        print(f"exported to {a.out} (outside this checkout: compare it yourself)")
        return
    diff = git("diff", "--stat", "--", str(a.out)).stdout
    new = git("ls-files", "--others", "--exclude-standard", "--", str(a.out)).stdout
    if not diff.strip() and not new.strip():
        print(f"no changes: {a.out} already matches the database")
        return
    print(diff + "".join(f" {p} (new)\n" for p in new.splitlines()))
    if a.pr:
        print(open_pr(rev, a.branch or f"db-sync/{backup_date(rev)}", a.out))
    else:
        print("review with git diff; --pr commits it on a new branch and opens a pull request")


if __name__ == "__main__":
    main()
