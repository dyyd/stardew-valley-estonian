"""Text dump of the whole strings database without the game's text, and the restore that puts the game text back.

This file is standard-library only: ``tools/backup_db_branch.py`` copies it to the ``db-backup`` branch as
``restore.py``, where it runs without the rest of the repo.

**Dump** (``dump(db, out_dir)``): ``schema.sql`` (the database's own ``CREATE`` statements), ``manifest.json`` (row
counts, what was stripped) and ``tables/<table>.jsonl``: one JSON object per row, ordered by the primary key, columns in
schema order. Plain text, so git stores each refresh as a small delta.

What is stripped, because it is copyrighted game text (ConcernedApe's English, the official German, Russian and French
translations) that any copy of the game has and ``sdvet.extract`` reads again:

- ``strings.en``, ``strings.sources`` (the official de/ru/fr lines), ``strings.speaker`` (a character name taken from the
  asset path or the event command): dropped; ``en_hash`` stays, so the restore can tell whether the game changed.
- ``glossary.term_en``, ``glossary.de``, ``glossary.ru``: the English term and the official translations of it (the same
  values as the row's ``en`` and ``sources``): dropped, restored from the strings row of the same asset and key.
- ``image_feedback.text``, ``.choice``, ``.meta``, ``.resolution`` (image review, issue #73): comments and texts that
  can quote the text drawn in the game's images: dropped (restored empty); who did what on which area, and when, stays.
- ``consistency_decisions.group_key``, ``.en`` (Consistency tab, issue #90): the normalised English the decision is
  about: dropped (restored empty); the decisions reach git through ``sdvet.segments export-decisions``.
- Any text we keep (``candidates.text``, ``reviews.text``, ``glossary.et_final`` and the ``text`` of each
  ``glossary.et_candidates`` entry) that *is* a game line or *contains* one: a machine draft identical to the
  English or the German (names, "OK", untranslated lines), or a draft that echoes the English sentence. That line is
  replaced by a reference: the value becomes a list of strings and ``{"ref": "en"|"de"|"ru"|"fr"}`` parts, which the
  restore resolves against the same row's game text. Lines under ``MIN_EMBED`` characters are only replaced when the
  whole value equals them.

- The image rows (group ``image``, ``sdvet.images_sync``): their ``strings.en`` is the transcription of the English
  drawn in the image, so it is dropped like any other ``en``; their Estonian (``image-sync`` reviews) and
  ``image_texts`` are kept. ``sdvet.extract`` does not make these rows, so the restore counts them under "not in
  the game files" with empty English: run ``python -m sdvet.images_sync`` on the restored database to fill it again.

Everything we made is kept: ids, asset, key, ``en_hash``, group, length limit, status, every candidate of every engine
with its problems and time, every score (quality signals, confidence, agreement), every review with its action,
reviewer, time and the calibration labels (``needed_edit``, ``naturalness``), the calibration sample and the glossary
decisions. ``KNOWN`` lists every column the dump has looked at; a new table or column stops the dump until it is
added there or to ``STRIPPED``.

**Restore** (``python restore.py BACKUP_DIR EXTRACTED_DB OUT_DB``): ``EXTRACTED_DB`` is a database made by
``python -m sdvet.extract <your unpacked game content> EXTRACTED_DB`` (on main). The restore creates ``OUT_DB`` with
the dumped schema, takes every dumped row with its original id, and fills the stripped columns from the extracted
row of the same asset and key. A row whose asset/key the extraction lacks gets empty English; a row whose English
hash differs keeps the dumped hash, so running ``sdvet.extract`` on the restored database afterwards treats that line
as changed (drops its drafts and scores, keeps the reviews), as for any game update. Both are counted in the summary.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

FORMAT = 1
# Columns copied from the game files: dropped from the dump.
STRIPPED = {
    "strings": ("en", "sources", "speaker"),
    "glossary": ("term_en", "de", "ru"),
    # image review (sdvet.review.images): comments, chosen texts and imported decisions.json notes can quote the text
    # drawn in the game's images; only the master database keeps them
    "image_feedback": ("text", "choice", "meta", "resolution"),
    # Consistency tab decisions (sdvet.segments): the group key and the shown segment are the normalised English;
    # the decisions themselves reach git through `sdvet.segments export-decisions` (data/consistency_accepted.json,
    # data/phrases.json)
    "consistency_decisions": ("group_key", "en"),
}
# Columns of our own text that may contain a game line: such a line becomes a {"ref": lang} part.
REF_TEXT = {"candidates": ("text",), "reviews": ("text",), "glossary": ("et_final", "et_candidates")}
# Every column the dump knows. A table or column not listed here stops the dump: a new one could hold game text, so
# someone has to look at it and add it here (kept) or to STRIPPED (dropped) first.
KNOWN = {
    "strings": {"id", "asset", "key", "en", "en_hash", "sources", "speaker", "grp", "max_len", "status"},
    "candidates": {"id", "string_id", "engine", "source", "text", "problems", "created"},
    "scores": {"string_id", "candidate_id", "signal", "value"},
    "reviews": {"id", "string_id", "action", "text", "needed_edit", "naturalness", "created", "reviewer"},
    "glossary": {"id", "term_en", "asset", "key", "de", "ru", "et_candidates", "et_final", "status"},
    "calibration_sample": {"name", "pos", "string_id", "grp", "bin", "proofread_before", "signals", "created"},
    "image_feedback": {"id", "area", "action", "choice", "text", "parent", "reviewer", "meta", "created", "resolved",
                       "resolved_by", "resolution"},
    # image rows (issue #76, sdvet.images_sync): the Images tab's status, sources, region ids and reasons; no game text
    "image_texts": {"string_id", "status", "source", "regions", "why", "synced"},
    # approved image fingerprints (issue #83, sdvet.image_fingerprints): piece keys, card ids, file names, hashes,
    # dates and who approved; no game text (the same values are committed in data/translations/image-fingerprints.json)
    "image_fingerprints": {"key", "card", "file", "fingerprint", "recipe", "engine", "fonts", "source", "approved",
                           "approved_by"},
    # the owner's picks that ship (sdvet.pick_store): card and region ids, recipe and option positions, the option's
    # Estonian text, the feedback row, date and who; no game text (committed in data/translations/image-picks.json)
    "image_picks": {"card", "sources", "feedback", "picked", "picked_by"},
    # Consistency tab decisions (issue #90): the chosen Estonian, member rows as asset:key, the owner's reason and what
    # was applied; group_key and en (English) are stripped
    "consistency_decisions": {"id", "group_key", "action", "text", "en", "rows", "reason", "applied", "reviewer",
                              "created"},
}
LANGS = ("en", "de", "ru", "fr")
MIN_EMBED = 15
# a text this short is kept as it is (a single letter "T" on a sign): it is no game content, and an image row's
# reference could never be resolved (its English is not in the extracted game files)
MIN_REF = 3
WHY = {
    "strings.en": "the game's English line (copyrighted); en_hash is kept",
    "strings.sources": "the official de/ru/fr translations of the line (copyrighted)",
    "strings.speaker": "a character name read from the game files; sdvet.extract sets it again",
    "glossary.term_en": "the English term (the row's strings.en)",
    "glossary.de": "the official German term (the row's strings.sources)",
    "glossary.ru": "the official Russian term (the row's strings.sources)",
    "image_feedback.text": "image review comment or chosen text (may quote text drawn in the game's images)",
    "image_feedback.choice": "the chosen render's label (may quote text drawn in the game's images)",
    "image_feedback.meta": "an imported decisions.json entry (its notes quote the images' text)",
    "image_feedback.resolution": "an agent's closing note (may quote the images' text)",
    "consistency_decisions.group_key": "the normalised English segment or line the decision is about",
    "consistency_decisions.en": "the English segment as shown in the Consistency tab",
}


# --- references --------------------------------------------------------------------------------------------------


def game_lines(en: str | None, sources: str | dict | None) -> dict[str, str]:
    src = json.loads(sources) if isinstance(sources, str) else (sources or {})
    out = {"en": en} if en else {}
    out.update({lang: v for lang, v in src.items() if lang in LANGS and isinstance(v, str) and v})
    return out


def to_ref(text, lines: dict[str, str]):
    """``text`` with every game line in it replaced by a {"ref": lang} part: the text itself when none is in it, else
    a list of parts."""
    if not isinstance(text, str) or not text:
        return text
    for lang, line in lines.items():
        if text == line and len(line) >= MIN_REF:
            return [{"ref": lang}]
    parts: list = [text]
    for lang, line in sorted(lines.items(), key=lambda kv: -len(kv[1])):
        if len(line) < MIN_EMBED:
            continue
        new = []
        for p in parts:
            if isinstance(p, str) and line in p:
                pieces = p.split(line)
                for i, piece in enumerate(pieces):
                    if i:
                        new.append({"ref": lang})
                    if piece:
                        new.append(piece)
            else:
                new.append(p)
        parts = new
    return text if parts == [text] else parts


def from_ref(value, lines: dict[str, str], missing: list | None = None):
    if not isinstance(value, list):
        return value
    out = []
    for p in value:
        if isinstance(p, dict):
            if p["ref"] not in lines and missing is not None:
                missing.append(p["ref"])
            out.append(lines.get(p["ref"], ""))
        else:
            out.append(p)
    return "".join(out)


def _glossary_refs(value: str, lines: dict[str, str]) -> str | list:
    """et_candidates is a JSON list of {"text", "sources"}: the texts are referenced one by one (the list, as
    a value, marks the column as having references; without any the JSON string is kept as it is)."""
    items = json.loads(value)
    if not isinstance(items, list):
        return value
    return [{**it, "text": to_ref(it.get("text"), lines)} if isinstance(it, dict) else it for it in items]


# --- dump --------------------------------------------------------------------------------------------------------


def _tables(db: sqlite3.Connection) -> list[str]:
    return [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                                     "ORDER BY name")]


def _columns(db: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in db.execute(f'PRAGMA table_info("{table}")')]


def _order(db: sqlite3.Connection, table: str) -> str:
    pk = [r[1] for r in sorted(db.execute(f'PRAGMA table_info("{table}")'), key=lambda r: r[5]) if r[5]]
    return ", ".join(f'"{c}"' for c in (pk or _columns(db, table)))


def dump(db_path: str | Path, out: str | Path) -> dict:
    """Write the dump of ``db_path`` (opened read-only) into ``out``; returns the manifest."""
    out = Path(out)
    db = sqlite3.connect(f"file:{Path(db_path).resolve()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    lines_of = {r["id"]: game_lines(r["en"], r["sources"]) for r in db.execute("SELECT id, en, sources FROM strings")}
    by_key = {(r["asset"], r["key"]): lines_of[r["id"]] for r in db.execute("SELECT id, asset, key FROM strings")}
    (out / "tables").mkdir(parents=True, exist_ok=True)
    schema = [r[0] + ";" for r in db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE "
                                             "'sqlite_%' ORDER BY rowid")]  # creation order
    (out / "schema.sql").write_text("\n".join(schema) + "\n", encoding="utf-8")
    unknown = [f"{t}.{c}" for t in _tables(db) for c in _columns(db, t) if c not in KNOWN.get(t, ())]
    if unknown:
        raise SystemExit(f"error: unknown table columns {unknown}: check them for game text and list them in "
                         "dbdump.KNOWN (kept) or dbdump.STRIPPED (dropped) first")
    manifest = {"format": FORMAT, "tables": {}, "stripped": {}, "referenced": {}}
    written = set()
    for table in _tables(db):
        cols = [c for c in _columns(db, table) if c not in STRIPPED.get(table, ())]
        dropped = [c for c in _columns(db, table) if c in STRIPPED.get(table, ())]
        for c in dropped:
            manifest["stripped"][f"{table}.{c}"] = WHY.get(f"{table}.{c}", "game text")
        refs = 0
        path = out / "tables" / f"{table}.jsonl"
        written.add(path)
        n = 0
        with path.open("w", encoding="utf-8", newline="\n") as f:
            for r in db.execute(f'SELECT * FROM "{table}" ORDER BY {_order(db, table)}'):
                row = {c: r[c] for c in cols}
                if table in REF_TEXT:
                    lines = lines_of.get(r["string_id"]) if "string_id" in r.keys() else by_key.get((r["asset"], r["key"]))
                    for c in REF_TEXT[table]:
                        if c not in row or row[c] is None or not lines:
                            continue
                        if c == "et_candidates":  # kept as the JSON string unless an entry has a reference
                            items = _glossary_refs(row[c], lines)
                            new = row[c] if items == json.loads(row[c]) else items
                        else:
                            new = to_ref(row[c], lines)
                        if new != row[c]:
                            refs += 1
                            row[c] = new
                f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                n += 1
        manifest["tables"][table] = n
        if refs:
            manifest["referenced"][table] = refs
    for stale in (out / "tables").glob("*.jsonl"):
        if stale not in written:
            stale.unlink()
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    db.close()
    return manifest


# --- restore -----------------------------------------------------------------------------------------------------


def restore(backup: str | Path, extracted: str | Path, out: str | Path) -> dict:
    """Rebuild a full database at ``out`` from a dump and a database made by ``sdvet.extract``; returns counts."""
    backup, out = Path(backup), Path(out)
    if out.exists():
        raise SystemExit(f"error: {out} exists; restore into a new file")
    src = sqlite3.connect(f"file:{Path(extracted).resolve()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    fresh = {(r["asset"], r["key"]): r for r in src.execute("SELECT asset, key, en, en_hash, sources, speaker FROM strings")}
    db = sqlite3.connect(out)
    db.executescript((backup / "schema.sql").read_text(encoding="utf-8"))
    stats = {"rows": {}, "not in the game files": 0, "English changed": 0, "unresolved references": 0}
    lines_of, by_key = {}, {}

    notnulls: dict[str, set] = {}

    def notnull(table):
        if table not in notnulls:
            notnulls[table] = {r[1] for r in db.execute(f'PRAGMA table_info("{table}")') if r[3]}
        return notnulls[table]

    def insert(table, row):
        for c in STRIPPED.get(table, ()):  # a stripped NOT NULL column (consistency_decisions.group_key) gets ""
            if row.get(c) is None and c in notnull(table):
                row[c] = ""
        cols = list(row)
        db.execute(f'INSERT INTO "{table}" ({", ".join(chr(34) + c + chr(34) for c in cols)}) '
                   f'VALUES ({", ".join("?" * len(cols))})', [row[c] for c in cols])

    def rows(table):
        path = backup / "tables" / f"{table}.jsonl"
        if not path.exists():
            return
        with path.open(encoding="utf-8") as f:
            for line in f:
                yield json.loads(line)

    tables = [t.removesuffix(".jsonl") for t in sorted(p.name for p in (backup / "tables").glob("*.jsonl"))]
    order = ["strings"] + [t for t in tables if t != "strings"]  # strings first: the others reference it
    with db:
        for table in order:
            n = 0
            for row in rows(table):
                if table == "strings":
                    f = fresh.get((row["asset"], row["key"]))
                    if f is None:
                        stats["not in the game files"] += 1
                        row.update(en="", sources="{}", speaker=None)
                    else:
                        if f["en_hash"] != row["en_hash"]:
                            stats["English changed"] += 1
                        row.update(en=f["en"], sources=f["sources"], speaker=f["speaker"])
                    lines_of[row["id"]] = game_lines(row["en"], row["sources"])
                    by_key[row["asset"], row["key"]] = (row["en"], json.loads(row["sources"]))
                elif table in REF_TEXT:
                    lines = lines_of.get(row["string_id"], {}) if "string_id" in row else \
                        game_lines(*by_key.get((row["asset"], row["key"]), ("", {})))
                    missing: list = []
                    for c in REF_TEXT[table]:
                        if c not in row or row[c] is None:
                            continue
                        if c == "et_candidates" and isinstance(row[c], list):
                            row[c] = json.dumps([{**it, "text": from_ref(it.get("text"), lines, missing)}
                                                 if isinstance(it, dict) else it for it in row[c]], ensure_ascii=False)
                        else:
                            row[c] = from_ref(row[c], lines, missing)
                    stats["unresolved references"] += len(missing)
                    if table == "glossary":
                        en, sources = by_key.get((row["asset"], row["key"]), ("", {}))
                        row.update(term_en=en, de=sources.get("de"), ru=sources.get("ru"))
                insert(table, row)
                n += 1
            stats["rows"][table] = n
    db.close()
    src.close()
    return stats


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 3:
        sys.exit("usage: python restore.py BACKUP_DIR EXTRACTED_DB OUT_DB\n"
                 "  EXTRACTED_DB: made by `uv run python -m sdvet.extract <game content> EXTRACTED_DB` on main")
    stats = restore(*argv)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
