"""Refresh the ``db-backup`` branch from the master database (issue #64).

Usage (from the repo root, on the machine with the master database):
    uv run python tools/backup_db_branch.py [--db ~/sdvet/work/strings.db] [--push] [--remote origin]

``db-backup`` is an orphan branch that is never merged into main. It holds a text dump of the whole working database
(``sdvet.dbdump``: every candidate, review, score, calibration label and glossary decision) without the game's text:
the English, the official translations and anything copied from them are stripped or replaced by references, so the
branch can be public. ``restore.py`` on the branch rebuilds the database together with ``sdvet.extract`` run on your
own game files.

Steps: a consistent copy of the database (SQLite backup API, the master is only read), the dump into a temporary
worktree of the branch (created as an orphan the first time), one commit when anything changed, ``--push`` to send it.
Nothing in the current checkout changes.
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sdvet import dbdump  # noqa: E402

BRANCH = "db-backup"
WARN_BYTES = 50 * 1024 * 1024  # GitHub warns above 50 MB per file and refuses 100 MB

README = """# db-backup: the working database of stardew-valley-estonian, without game text

This is an **orphan branch**. It shares no history with `main`, is **never merged into main** and is not meant for pull
requests. `tools/backup_db_branch.py` on main refreshes it from the master database; each refresh is one commit, so
`git log` here is the history of the working data.

## What is here

- `tables/<table>.jsonl`: every row of every table, one JSON object per line, ordered by primary key. All engine
  drafts (`candidates`), every review with reviewer, time and calibration labels (`reviews`), every quality score and
  confidence (`scores`), the glossary decisions (`glossary`), the calibration sample when there is one, and the image
  review: who decided what on which image area (`image_feedback`, without its texts), the image rows' status
  (`image_texts`) and the approved image fingerprints (`image_fingerprints`).
- `schema.sql`: the database's `CREATE` statements.
- `manifest.json`: row counts, the stripped columns and why, and how many values hold references.
- `restore.py`: rebuilds the database (standard-library Python only).

## What is not here

Stardew Valley's text is © ConcernedApe and is never stored on any branch: `strings.en` (the English), `strings.sources`
(the official German, Russian and French lines), `strings.speaker`, and the glossary's `term_en`, `de` and `ru` are
dropped. Where one of our own texts is or contains a game line (a machine draft that kept the English, a name the
same in German), that line is a `{"ref": "en"}` part that the restore fills from your game files. Every row keeps its
`en_hash`, so a restore can tell when the game's line has changed.

## Restore

You need your own copy of the game, unpacked with StardewXnbHack, and a checkout of `main`:

```
git worktree add ../db-backup db-backup                                   # from a checkout of main
uv run python -m sdvet.extract ~/sdvet/content-unpacked extracted.db     # your game files -> database
python ../db-backup/restore.py ../db-backup extracted.db strings.db      # backup + game text -> full database
```

The summary counts rows whose line is missing from your game files or whose English changed (a different game
version). Running `sdvet.extract` on the restored `strings.db` then handles those as after any game update.

## Licence

The data here is part of the translation: see `LICENSE-TRANSLATION.md` on main (all rights reserved; use the pack to
play, ask before reusing). The code (`restore.py`) is MIT, like the rest of the repository's code.
"""


def git(*args, cwd=ROOT, check=True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, check=check, text=True, capture_output=True)


def snapshot(db: Path, dest: Path) -> None:
    """A consistent copy of a live database (read-only on the source)."""
    src = sqlite3.connect(f"file:{db.resolve()}?mode=ro", uri=True)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def has_branch(ref: str) -> bool:
    return git("rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0


def open_worktree(path: Path, remote: str) -> None:
    git("fetch", remote, BRANCH, check=False)
    if has_branch(f"refs/heads/{BRANCH}"):
        git("worktree", "add", str(path), BRANCH)
    elif has_branch(f"refs/remotes/{remote}/{BRANCH}"):
        git("worktree", "add", "-b", BRANCH, str(path), f"{remote}/{BRANCH}")
    else:  # first run: an orphan branch with no files
        git("worktree", "add", "--detach", str(path))
        git("checkout", "--orphan", BRANCH, cwd=path)
        git("rm", "-rfq", ".", cwd=path)


def fill(path: Path, db: Path) -> dict:
    for p in path.iterdir():
        if p.name != ".git":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    manifest = dbdump.dump(db, path)
    shutil.copyfile(ROOT / "src" / "sdvet" / "dbdump.py", path / "restore.py")
    shutil.copyfile(ROOT / "LICENSE-TRANSLATION.md", path / "LICENSE-TRANSLATION.md")
    (path / "README.md").write_text(README, encoding="utf-8")
    for p in path.rglob("*"):
        if p.is_file() and p.stat().st_size > WARN_BYTES:
            print(f"warning: {p.relative_to(path)} is {p.stat().st_size >> 20} MB: split or gzip it before it reaches 100 MB")
    return manifest


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="tools/backup_db_branch.py")
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--push", action="store_true", help=f"push {BRANCH} to the remote after committing")
    a = ap.parse_args(argv)
    if not a.db.is_file():
        sys.exit(f"error: no database at {a.db}")
    with tempfile.TemporaryDirectory(prefix="sdvet-backup-") as tmp:
        copy, work = Path(tmp) / "strings.db", Path(tmp) / BRANCH
        snapshot(a.db, copy)
        open_worktree(work, a.remote)
        try:
            manifest = fill(work, copy)
            git("add", "-A", cwd=work)
            if git("diff", "--cached", "--quiet", cwd=work, check=False).returncode == 0:
                print("no changes since the last backup")
            else:
                stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                counts = ", ".join(f"{t} {n}" for t, n in manifest["tables"].items())
                git("commit", "-q", "-m", f"DB backup {stamp}\n\n{counts}", cwd=work)
                print(f"committed to {BRANCH}: {counts}")
            if a.push:
                git("push", a.remote, f"{BRANCH}:{BRANCH}", cwd=work)
                print(f"pushed {BRANCH} to {a.remote}")
        finally:
            git("worktree", "remove", "--force", str(work), check=False)


if __name__ == "__main__":
    main()
