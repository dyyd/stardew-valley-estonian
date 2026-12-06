"""Issue #23: real Estonian spelling and punctuation, now that the pack ships two text modes (issue #1).

Usage (from the repo root):  uv run python tools/apply_real_spelling.py [--db ~/sdvet/work/strings.db] [--no-backup]
                                                                        [--groups ui,items,...] [--dry] [--log changes.tsv]
                                                                        [--data ~/sdvet/work/corrections/apply_real_spelling.json]

While the game fonts could not draw š/ž, a few words were written with the sh/zh fallback (Artishokk, Baklazhaan,
Anshoovis, ...) and the text used ASCII punctuation only. Since PRs #21/#22 the build ships the real spelling with
Font Smasher and derives the sh/zh / ASCII fallback itself (``sdvet.textmode``), so the DB can hold the real text.

1. **Respelling** (owner decision, 2026-12-06): every shipped row whose text contains one of the ``words`` of
   ``--data`` gets the real spelling. A word entry is ``{"sh": "artishok", "real": "artišok"}``: ``sh`` is matched
   case-insensitively anywhere inside a word, so inflected forms and compounds follow (Artishokidipp ->
   Artišokidipp); ``"whole": true`` matches whole words only. The case of the first letter (or of the whole match)
   is kept. The change is stored as an "owner-feedback" edit, on rows with a person's review too: it is the pure
   sh->š / zh->ž respelling of the person's own text and nothing else (the person's text is the shipped text). A
   row whose newest person's review is a flag is skipped and reported (a new edit would hide the flag).
2. **Punctuation**, only where it is clearly safe, and never on rows with a person's review (``PersonGuard``):
   - ``...`` -> ``…`` (exactly three dots, not between digits);
   - ``"phrase"`` -> ``„phrase“`` in dialogue and mail rows, when every straight double quote of the row pairs up
     around a phrase in running text (rows with event-script structure such as ``"/speak``, ``$y`` questions and
     event-script segments are skipped);
   - `` - `` -> `` – `` between words (not between numbers);
   - in the ``Data/ExtraDialogue`` ``SummitEvent_*`` lines, which the game pastes into an event script's
     ``speak <npc> "…"`` command, a straight-quote pair would end the spoken text in both modes: it becomes '…'
     like the English (and like ``#q`` segments in ``textmode.normalise``). This one changes the fallback text too.
   Nothing inside a game code is touched, and a mark that touches a code is left alone unless the code is a
   dialogue-box separator or portrait (``#``, ``#$b#``, ``^``, ``|``, line break, ``$h``). ``Strings/credits`` is
   skipped. A row whose only change is punctuation is stored as a machine edit (reviewer ``PUNCT_REVIEWER``); a row
   that is also respelled gets one "owner-feedback" edit with both.

Both modes stay valid: apart from the script-quote fix, the fallback text of the new spelling is exactly the old text
(``textmode.fallback``), so the fallback length is unchanged. The row's ``status`` is left as it was, so the review queue (``Store.queue``) still
offers the row to a person. Idempotent: a second run finds nothing to change. ``--data`` (kept outside the repo,
see ``sdvet.corrections``) also holds ``kept`` (sh/zh words checked and left alone, e.g. compounds such as
magus+hapu) and ``rephrased`` (rows that avoided a š/ž word, for the owner to decide; listed, never changed).
"""

from __future__ import annotations

import argparse
import datetime
import re
import sqlite3
import time
from collections import Counter
from pathlib import Path

from sdvet import corrections
from sdvet.build import shipped_rows
from sdvet.db import Store
from sdvet.extract import group_of
from sdvet.mask import _TOKEN_RE

REVIEWER = "owner-feedback"
PUNCT_REVIEWER = "real-spelling-punct"
GROUPS = ("ui", "items", "dialogue", "events", "mail", "maps", "other")
QUOTE_GROUPS = {"dialogue", "mail"}
SKIP_ASSETS = {"Strings/credits"}

# Codes a punctuation mark may touch: dialogue-box separators and portraits carry no text.
_SAFE_CODE = re.compile(r"#\$[a-z]#|#|\^|\||\n|\$(?:[a-z]|\d+)")
_SCRIPT_KEY = re.compile(r"#q\d+$")
_EVENT_STRUCTURE = re.compile(r'"\s*/|/\s*"|/\s*speak\s|\$y\s')
_DOTS = re.compile(r"(?<![.…])\.\.\.(?![.…])")
_DASH = re.compile(r"(?<=[^\W\d_]|[.!?…)\"']) - (?=[^\W\d_]|[(\"'„])")
_OPEN_BEFORE = set(" \t(–—-")
_CLOSE_AFTER = set(" \t.,!?;:…)–—-")


# --- text --------------------------------------------------------------------------------------------------------
def segments(text: str) -> list[tuple[bool, str]]:
    """``text`` split into (is_code, part): the game codes of ``sdvet.mask`` and the prose between them."""
    out, pos = [], 0
    for m in _TOKEN_RE.finditer(text):
        if m.start() > pos:
            out.append((False, text[pos:m.start()]))
        out.append((True, m.group(0)))
        pos = m.end()
    if pos < len(text):
        out.append((False, text[pos:]))
    return out


def _edge_ok(parts: list[tuple[bool, str]], i: int, side: int) -> bool:
    """May a mark at the start (side=-1) / end (side=+1) of prose part i touch the neighbouring part?"""
    j = i + side
    return j < 0 or j >= len(parts) or _SAFE_CODE.fullmatch(parts[j][1]) is not None


def _case_like(model: str, word: str) -> str:
    if model.isupper() and len(model) > 1:
        return word.upper()
    if model[:1].isupper():
        return word[:1].upper() + word[1:]
    return word


def word_patterns(words: list[dict]) -> list[tuple[re.Pattern, str]]:
    out = []
    for w in words:
        sh, real = w["sh"], w["real"]
        if not re.search(r"(?i)sh|zh", sh) or not re.search(r"[šž]", real):
            raise corrections.DataError(f"bad word entry {w}: sh must contain sh/zh and real š/ž")
        body = re.escape(sh)
        pat = rf"(?<![^\W\d_]){body}(?![^\W\d_])" if w.get("whole") else body
        out.append((re.compile(pat, re.I), real.lower()))
    return out


def respell(text: str, patterns: list[tuple[re.Pattern, str]]) -> tuple[str, list[str]]:
    """Real spelling of the listed words, outside game codes. Returns (text, the words as they were)."""
    found: list[str] = []
    parts = []
    for is_code, part in segments(text):
        if not is_code:
            for pat, real in patterns:
                def sub(m, real=real):
                    found.append(m.group(0))
                    return _case_like(m.group(0), real)
                part = pat.sub(sub, part)
        parts.append(part)
    return "".join(parts), found


def _dots(parts, i: int) -> tuple[str, int]:
    s = parts[i][1]
    out, n, pos = [], 0, 0
    for m in _DOTS.finditer(s):
        a, b = m.start(), m.end()
        if (a == 0 and not _edge_ok(parts, i, -1)) or (b == len(s) and not _edge_ok(parts, i, 1)):
            continue
        if a > 0 and b < len(s) and s[a - 1].isdigit() and s[b].isdigit():
            continue
        out.append(s[pos:a] + "…")
        pos, n = b, n + 1
    return "".join(out) + s[pos:], n


def _dashes(s: str) -> tuple[str, int]:
    return _DASH.subn(" – ", s)


def _quotes(parts, open_: str = "„", close: str = "“") -> int:
    """Turn every straight-quote pair into ``open_``…``close`` in place (``parts`` is a list of [is_code, text]); 0
    when any pair is not a clear quotation in running text (then nothing changes)."""
    if any(c and '"' in t for c, t in parts):
        return 0
    marks = [(i, k) for i, (c, t) in enumerate(parts) if not c for k, ch in enumerate(t) if ch == '"']
    if not marks or len(marks) % 2:
        return 0
    pairs = list(zip(marks[::2], marks[1::2]))
    for (i, o), (j, c) in pairs:
        s = parts[i][1]
        if i != j or c - o < 2:
            return 0
        before, first = (s[o - 1] if o else None), s[o + 1]
        last, after = s[c - 1], (s[c + 1] if c + 1 < len(s) else None)
        if before is None and not _edge_ok(parts, i, -1) or before is not None and before not in _OPEN_BEFORE:
            return 0
        if after is None and not _edge_ok(parts, i, 1) or after is not None and after not in _CLOSE_AFTER:
            return 0
        if first.isspace() or last.isspace():
            return 0
    for (i, o), (_, c) in pairs:
        s = parts[i][1]
        parts[i][1] = s[:o] + open_ + s[o + 1:c] + close + s[c + 1:]
    return len(pairs)


def spliced(asset: str, key: str) -> bool:
    """Lines the game pastes into an event script's ``speak <npc> "…"`` command (the English quotes with ')."""
    return asset == "Data/ExtraDialogue" and key.startswith("SummitEvent_")


def punctuate(text: str, asset: str, key: str, grp: str) -> tuple[str, Counter]:
    """Estonian punctuation where clearly safe (see the module doc). Returns (text, Counter of changes by kind:
    ellipsis / quotes / dash)."""
    counts: Counter = Counter()
    if asset in SKIP_ASSETS or _EVENT_STRUCTURE.search(text):
        return text, counts
    parts = [list(p) for p in segments(text)]
    for i, (is_code, s) in enumerate(parts):
        if is_code:
            continue
        s, n = _dots(parts, i)
        parts[i][1] = s
        counts["ellipsis"] += n
        s, n = _dashes(parts[i][1])
        parts[i][1] = s
        counts["dash"] += n
    if spliced(asset, key):
        counts["script-quotes"] += _quotes(parts, "'", "'")
    elif grp in QUOTE_GROUPS and not _SCRIPT_KEY.search(key):
        counts["quotes"] += _quotes(parts)
    return "".join(p[1] for p in parts), +counts


# --- DB ----------------------------------------------------------------------------------------------------------
def backup(path: Path) -> Path | None:
    dest = path.with_name(f"{path.name}.bak-{datetime.date.today():%Y%m%d}-pre-real-spelling")
    if dest.exists():
        return None
    src, dst = sqlite3.connect(path), sqlite3.connect(dest)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    return dest


def _retry(fn, tries: int = 30, wait: float = 2.0):
    """The review server may hold the DB for a moment: retry on 'database is locked'."""
    for n in range(tries):
        try:
            return fn()
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) or n == tries - 1:
                raise
            time.sleep(wait)


def store_edit(store: Store, string_id: int, text: str, reviewer: str) -> None:
    """Add the edit and keep the row's status, so the review queue still offers the row to a person."""
    def go():
        status = store.status(string_id)
        with store.db:
            store.db.execute("INSERT INTO reviews (string_id, action, text, needed_edit, reviewer) VALUES (?,?,?,?,?)",
                             (string_id, "edit", text, 1, reviewer))
            store.db.execute("UPDATE strings SET status=? WHERE id=?", (status, string_id))
    _retry(go)


def apply(store: Store, words: list[dict], groups=GROUPS, dry: bool = False):
    """Returns (log, counts, skipped). log: (id, asset|key, grp, what, reviewer, old, new); counts: Counter of
    (grp, kind) with kind respelled / ellipsis / quotes / dash (rows) and the respelled words; skipped: rows not
    changed because of a person's review, (id, asset|key, why)."""
    patterns = word_patterns(words)
    log, skipped, counts = [], [], Counter()
    for r, text in list(shipped_rows(store, set(groups))):
        grp = r["grp"] or group_of(r["asset"])
        where = f"{r['asset']}|{r['key']}"
        person = store.person_review(r["id"])
        punct, kinds = punctuate(text, r["asset"], r["key"], grp)
        if person is not None and kinds:
            skipped.append((r["id"], where, f"punctuation ({person['reviewer'] or 'review tool'} {person['action']})"))
            punct, kinds = text, Counter()
        new, found = respell(punct, patterns)
        if found and person is not None and person["action"] == "flag":
            skipped.append((r["id"], where, "respelling (newest person's review is a flag)"))
            continue
        if new == text:
            continue
        reviewer = REVIEWER if found else PUNCT_REVIEWER
        what = [f"respelled {'/'.join(found)}"] if found else []
        what = ", ".join(what + [f"{k} {n}" for k, n in sorted(kinds.items())])
        log.append((r["id"], where, grp, what, reviewer, text, new))
        counts[(grp, "respelled")] += bool(found)
        for w in found:
            counts[("word", w)] += 1
        for k in kinds:
            counts[(grp, k)] += 1
        if not dry:
            store_edit(store, r["id"], new, reviewer)
    return log, counts, skipped


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--groups", default=",".join(GROUPS))
    ap.add_argument("--dry", action="store_true", help="print the counts, write nothing")
    ap.add_argument("--log", type=Path, help="write the change log (TSV) here (it quotes game text: keep it out of git)")
    ap.add_argument("--data", type=Path, default=corrections.default_path("apply_real_spelling"))
    a = ap.parse_args(argv)
    data = corrections.load(a.data)
    if not a.no_backup and not a.dry:
        b = backup(a.db)
        print(f"backup: {b}" if b else "backup: already exists for today")
    store = Store(a.db)
    store.db.execute("PRAGMA busy_timeout = 60000")
    groups = [g.strip() for g in a.groups.split(",") if g.strip()]
    log, counts, skipped = apply(store, data["words"], groups, dry=a.dry)
    print(("would change" if a.dry else "changed"), len(log), "rows")
    kinds = ("respelled", "ellipsis", "quotes", "dash", "script-quotes")
    print(f"{'group':<10}" + "".join(f"{k:>14}" for k in kinds))
    for g in groups:
        print(f"{g:<10}" + "".join(f"{counts[(g, k)]:>14}" for k in kinds))
    print(f"{'total':<10}" + "".join(f"{sum(counts[(g, k)] for g in groups):>14}" for k in kinds))
    print("respelled words:", ", ".join(f"{w} {n}" for (t, w), n in sorted(counts.items()) if t == "word") or "none")
    print(f"skipped {len(skipped)} changes on rows with a person's review:")
    for sid, where, why in skipped:
        print(f"  {sid} {where}: {why}")
    if a.log and log:
        with open(a.log, "w", encoding="utf-8") as f:
            f.write("id\tasset|key\tgroup\tchange\treviewer\told\tnew\n")
            for row in log:
                f.write("\t".join(str(x).replace("\t", " ").replace("\n", "\\n") for x in row) + "\n")


if __name__ == "__main__":
    main()
