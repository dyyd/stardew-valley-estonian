# Getting the VM database's decisions into git

The VM's checkout is pull-only: nothing is committed there. What the owner decides on the VM (the review tool's text,
the Images tab's picks and approved fingerprints) lives in its master database (`~/sdvet/work/strings.db`). It reaches
git in two hops: the VM pushes a backup to the `db-backup` branch, and a laptop turns that backup into the committed
export (`data/translations/`) and opens a pull request.

```
VM:      uv run python tools/backup_db_branch.py --push            # DB -> db-backup branch (no game text)
laptop:  uv run python -m sdvet.sync_from_db --pr                   # db-backup -> data/translations -> PR
```

## The round trip

1. **VM**: `tools/backup_db_branch.py --push` dumps the database (`sdvet.dbdump`) into the orphan `db-backup` branch
   (one commit per change) and pushes it. The game's English and the official translations are stripped. So are
   the Images tab's comment texts and choices (`image_feedback.text`, `choice`, `meta`, `resolution`).
2. **Laptop**: `uv run python -m sdvet.sync_from_db` does the rest:
   1. fetches `db-backup`;
   2. runs `sdvet.extract` on your game files (`--content`, `$SDVET_CONTENT` or `~/sdvet/content-unpacked`);
   3. rebuilds the database with the branch's own `restore.py`, which fills the stripped English back in from the
      extraction;
   4. runs `sdvet.export_translations` on the result into `data/translations/`;
   5. prints `git diff --stat`.

   With `--pr` it also creates a branch `db-sync/<backup date>`, commits only `data/translations/`, pushes the branch
   and opens a pull request with `gh`. Without `--pr`, review the diff and commit it yourself.

Other options: `--rev <commit>` uses a given backup instead of fetching. `--extracted DB` reuses an extraction.
`--keep DIR` keeps the unpacked backup and the restored database. `--out DIR` exports somewhere else (no diff, no PR).

## What the backup holds, and what the export needs

| export file | DB tables it reads | in the backup |
|---|---|---|
| `text/<asset>.json` | `strings`, `candidates`, `reviews` | yes. `strings.en` and `sources` come back from your game files (the export needs the English for the "identical to English" and credits rules) |
| `images.json` | `image_texts` and the image rows' `image-sync` reviews | yes. The image rows' English (the transcription) is not in the game files and comes back empty, but no exported file holds it |
| `image-fingerprints.json` | `image_fingerprints` | yes |
| `source-hashes.json` | your game files + images.json | from `--content` |

`image_feedback` is in the backup without its texts and choices. The export does not read it, but two things need
the VM's own database and must run on the VM:

- the Images tab's `decisions.json`, which is not in git;
- `python -m sdvet.review.images backfill-fingerprints`, which needs each pick's choice.

Checked on 2026-12-08: the `db-backup` commit of 2026-12-07, restored with `~/sdvet/content-unpacked`, exports text
files byte-identical to main's `data/translations/text/`.

A backup made before the image tables were dumped (older `sdvet.dbdump`, e.g. the `db-backup` commit of
2026-12-07) has no `image_texts` or `image_fingerprints`. The command then says so and leaves `images.json` and
`image-fingerprints.json` as they are; the text files are still exported. Push a new backup from the VM with the
current main.

## On the VM

The nightly `~/sdvet/snapshot.sh` should push the backup, so a laptop sync never waits for someone to run it by hand.
Add this after the database snapshot step, run from the VM's checkout (adjust the path to it):

```
(cd ~/sdvet/repo && uv run python tools/backup_db_branch.py --db ~/sdvet/work/strings.db --push) || echo "db-backup push failed" >&2
```

It only reads the database (SQLite backup API), commits only when something changed, and touches nothing in the
checkout. The `|| echo` keeps a failed push (network, credentials) from failing the rest of the snapshot. After an
owner review session that should land today, run the same command once by hand.

Picks made before the fix for full fingerprints (a pick of an older page's option, a card on the four seasonal
sheets) lack some fingerprints. Fill them once on the VM, before the next backup push:

```
uv run python -m sdvet.review.images backfill-fingerprints --db ~/sdvet/work/strings.db --dry-run   # look first
uv run python -m sdvet.review.images backfill-fingerprints --db ~/sdvet/work/strings.db
```

The backfill needs the game content (`--content`, `$SDVET_CONTENT` or a usual place) for pieces that no report
carries. Keys it cannot work out are listed under `missing`.
