"""Apply owner-approved prepared row edits (issues #26 and #29).

Usage (from the repo root):
    uv run python tools/apply_prepared.py [--db ~/sdvet/work/strings.db]
        [--names ~/sdvet/work/corrections/apply_names.json]
        [--rephrased ~/sdvet/work/corrections/apply_rephrased.json]
        [--no-backup] [--dry]

Each file is ``{"rows": [{"id", "key", "old", "new", "what"}]}``. Names are applied first, then the
rephrased file, so a row that is in both (its rephrased ``old`` is the post-names text) is updated twice.

For every row, ``old`` is compared with the text the pack ships now (``sdvet.build.shipped_text``, which
is ``Store.decision`` when there is one, otherwise the shipping candidate). ``old: null`` means the row
ships identical to English (no Estonian): that state matches. When it matches, the new text is stored with
``Store.add_review(id, "edit", new, reviewer="owner-feedback")``. When the shipped text has moved on, the
row is skipped and listed. Before a write, ``sdvet.mask.check`` runs on the new text with placeholders
aligned to the English tokens (each code once, no case ending glued to a runtime insert); a failure is
skipped and listed, not written.

A shipped line that differs from ``old`` only by the punctuation the spelling pass rewrote (``…``/``...``,
``„“``/``"``, ``–``/``-``) still matches. The edit is applied onto that shipped line, so the name or word
change lands and the line keeps the punctuation it already ships. A second run then finds nothing to
change. The DB is
backed up first with SQLite's online backup to ``strings.db.bak-<YYYYMMDD-HHMMSS>-pre-26-29`` (the review
server may keep the database open; a locked database is retried).
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import json
import sqlite3
import time
from pathlib import Path

from sdvet.build import choose, shipped_text
from sdvet.db import Store
from sdvet.mask import check, mask

REVIEWER = "owner-feedback"
ENGLISH = "identical to English"


def backup(path: Path) -> Path:
    dest = path.with_name(f"{path.name}.bak-{datetime.datetime.now():%Y%m%d-%H%M%S}-pre-26-29")
    src = sqlite3.connect(path)
    src.execute("PRAGMA busy_timeout = 60000")
    dst = sqlite3.connect(dest)
    try:
        with dst:
            src.backup(dst)
    finally:
        src.close()
        dst.close()
    return dest


def _retry(fn, tries: int = 60, wait: float = 2.0):
    """The review server may hold the DB for a moment: retry on 'database is locked'."""
    for n in range(tries):
        try:
            return fn()
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) or n == tries - 1:
                raise
            time.sleep(wait)


def align(text: str, tokens) -> str:
    """``text`` with each English token replaced by ``<x id="N"/>`` (earliest, then longest).

    The same code may occur twice; each English token is used once, so a reordered line still lines
    up with the English placeholder ids. A code that is not in the English is left as it is.
    """
    remaining = list(tokens)
    pos, out = 0, []
    while pos < len(text) and remaining:
        best_i = best_at = None
        best_len = -1
        for i, tok in enumerate(remaining):
            at = text.find(tok.text, pos)
            if at < 0:
                continue
            if best_at is None or at < best_at or (at == best_at and len(tok.text) > best_len):
                best_i, best_at, best_len = i, at, len(tok.text)
        if best_i is None:
            break
        tok = remaining.pop(best_i)
        out.append(text[pos:best_at])
        out.append(f'<x id="{tok.id}"/>')
        pos = best_at + len(tok.text)
    out.append(text[pos:])
    return "".join(out)


def placeholder_problems(en: str, new: str) -> list[str]:
    """``sdvet.mask.check`` of ``new`` against the English placeholders."""
    _, tokens = mask(en)
    return check(align(new, tokens), tokens)


# Punctuation the spelling pass rewrote. Compared as pairs so "..." stays distinct from a single dot.
_PUNCT = (
    ("...", "…"),
    ("…", "..."),
    ("—", "–"),
    ("–", "-"),
    ("-", "–"),
    ("—", "-"),
    ("„", '"'),
    ("“", '"'),
    ("”", '"'),
    ('"', "„"),
    ('"', "“"),
    ('"', "”"),
    ("’", "'"),
    ("‘", "'"),
    ("'", "’"),
    ("«", '"'),
    ("»", '"'),
)


def _step(src: str, i: int, limit: int, dst: str, j: int):
    """One equivalent chunk of ``src[i:limit]`` and ``dst[j:]``, or None."""
    if i >= limit or j >= len(dst):
        return None
    if src[i] == dst[j]:
        return 1, 1
    for left, right in _PUNCT:
        if i + len(left) <= limit and src.startswith(left, i) and dst.startswith(right, j):
            return len(left), len(right)
    return None


def _take(src: str, i1: int, i2: int, dst: str, j: int):
    """The slice of ``dst`` at ``j`` equivalent to ``src[i1:i2]``. ``(None, j)`` when it is not."""
    i, start = i1, j
    while i < i2:
        step = _step(src, i, i2, dst, j)
        if step is None:
            return None, j
        di, dj = step
        i += di
        j += dj
    return dst[start:j], j


def equivalent(a: str, b: str) -> bool:
    piece, j = _take(a, 0, len(a), b, 0)
    return piece is not None and j == len(b)


def adapt(old: str, new: str, shipped: str) -> str | None:
    """``new`` rewritten onto ``shipped`` when ``shipped`` is ``old`` plus punctuation.

    Unchanged stretches keep the shipped punctuation. None when the lines differ by more than that,
    so the caller skips the row instead of overwriting a newer edit.
    """
    if old == shipped:
        return new
    if not equivalent(old, shipped):
        return None
    out, j = [], 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        piece, j = _take(old, i1, i2, shipped, j)
        if piece is None:
            return None
        out.append(piece if tag == "equal" else new[j1:j2])
    if j != len(shipped):
        return None
    return "".join(out)


def _row(store: Store, string_id: int):
    return store.db.execute(
        "SELECT id, asset, key, en, grp, max_len FROM strings WHERE id=?", (string_id,)
    ).fetchone()


def current(store: Store, row, overlay: dict) -> tuple[str | None, str | None, str]:
    """``(shipped, raw, reason)``. ``shipped`` is None when the row ships identical to English.

    ``overlay`` holds text applied earlier in this run (the names file, or a dry run). ``raw`` is the
    decision or candidate before ``shipped_text`` normalises it, so an ``old`` taken from either form
    still matches.
    """
    rid = row["id"]
    if rid in overlay:
        text = overlay[rid]
        if text == row["en"]:
            return None, text, ENGLISH
        return text, text, "reviewed"
    chosen, reason = choose(store, rid)
    if chosen is None:
        return None, None, ENGLISH if reason == "no candidate" else reason
    shipped, sreason = shipped_text(store, row)
    if sreason == ENGLISH:
        return None, chosen, ENGLISH
    return shipped, chosen, sreason


def _matches(old, shipped, raw, reason: str) -> bool:
    if old is None:
        return shipped is None and reason == ENGLISH
    return old == shipped or (raw is not None and old == raw)


def apply_rows(store: Store, rows: list[dict], overlay: dict | None = None, dry: bool = False) -> dict:
    """Apply one file. Returns applied / skipped_changed / skipped_check / skipped_other.

    Each item is ``{"id", "key", "what", "detail"}``. ``overlay`` is updated with applied text even on
    a dry run, so a later file sees this file's result.
    """
    overlay = {} if overlay is None else overlay
    applied, changed, failed, other = [], [], [], []
    for raw_row in rows:
        rid = int(raw_row["id"])
        key = raw_row.get("key") or ""
        what = raw_row.get("what") or ""
        item = {"id": rid, "key": key, "what": what, "detail": ""}
        db = _row(store, rid)
        if db is None:
            item["detail"] = "no such row"
            other.append(item)
            continue
        where = f"{db['asset']}|{db['key']}"
        if key and key != where:
            item["detail"] = f"key is {where}"
            other.append(item)
            continue
        shipped, raw, reason = current(store, db, overlay)
        file_new = raw_row.get("new")
        if not isinstance(file_new, str):
            item["detail"] = "new text is missing"
            other.append(item)
            continue
        old = raw_row.get("old")
        if old is None:
            if not _matches(None, shipped, raw, reason):
                item["detail"] = reason if shipped is None else "shipped text differs"
                changed.append(item)
                continue
            new = file_new
        else:
            base = shipped if isinstance(shipped, str) and (old == shipped or equivalent(old, shipped)) else None
            if base is None and isinstance(raw, str) and (old == raw or equivalent(old, raw)):
                base = raw
            if base is None:
                item["detail"] = reason if shipped is None else "shipped text differs"
                changed.append(item)
                continue
            new = adapt(old, file_new, base)
            if new is None:
                item["detail"] = "shipped text differs"
                changed.append(item)
                continue
        problems = placeholder_problems(db["en"], new)
        if problems:
            item["detail"] = ", ".join(problems)
            failed.append(item)
            continue
        if new == shipped or new == raw:
            continue
        item["detail"] = what
        applied.append(item)
        overlay[rid] = new
        if not dry:
            _retry(lambda rid=rid, new=new: store.add_review(
                rid, "edit", new, needed_edit=True, reviewer=REVIEWER))
    return {"applied": applied, "skipped_changed": changed, "skipped_check": failed, "skipped_other": other}


def apply_files(store: Store, files: list[tuple[str, list[dict]]], dry: bool = False) -> list[dict]:
    """Apply each ``(name, rows)`` in order. Later files see earlier writes."""
    overlay: dict = {}
    reports = []
    for name, rows in files:
        report = apply_rows(store, rows, overlay, dry)
        report["file"] = name
        reports.append(report)
    return reports


def load_rows(path: Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data["rows"] if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise SystemExit(f"{path}: expected a rows list")
    return rows


def _print_report(report: dict) -> None:
    name = report["file"]
    print(f"{name}: applied {len(report['applied'])}, "
          f"skipped-changed {len(report['skipped_changed'])}, "
          f"skipped-check {len(report['skipped_check'])}, "
          f"skipped-other {len(report['skipped_other'])}")
    for label, items in (("changed", report["skipped_changed"]), ("check", report["skipped_check"]),
                         ("other", report["skipped_other"])):
        if not items:
            continue
        print(f"  {label}:")
        for it in items:
            extra = f" ({it['detail']})" if it["detail"] else ""
            print(f"    {it['id']} {it['what']}{extra}")


def main(argv: list[str] | None = None) -> list[dict]:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--names", type=Path, default=Path("~/sdvet/work/corrections/apply_names.json").expanduser())
    ap.add_argument("--rephrased", type=Path,
                    default=Path("~/sdvet/work/corrections/apply_rephrased.json").expanduser())
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--dry", action="store_true", help="print what would change, write nothing")
    a = ap.parse_args(argv)
    files = [("apply_names.json", load_rows(a.names)), ("apply_rephrased.json", load_rows(a.rephrased))]
    if not a.no_backup and not a.dry:
        print(f"backup: {_retry(lambda: backup(a.db))}")
    store = Store(a.db)
    store.db.execute("PRAGMA busy_timeout = 60000")
    reports = apply_files(store, files, dry=a.dry)
    for report in reports:
        _print_report(report)
    total = sum(len(r["applied"]) for r in reports)
    print(("would change" if a.dry else "changed"), total, "rows")
    return reports


if __name__ == "__main__":
    main()
