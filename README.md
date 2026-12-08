# db-backup: the working database of stardew-valley-estonian, without game text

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
