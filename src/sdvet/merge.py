"""Take a GPU worker's machine drafts into the master database.

A worker drafts on its own copy of a master snapshot (``python -m sdvet.passes.tartunlp_pass`` or
``translategemma_pass``) and sends the file back. ``merge`` copies the ``candidates`` of the given engines that the
master lacks, matched by ``(string_id, engine, source)``:

- the worker's row must be the same string on the master: same id, same asset and key, same English. Otherwise the
  draft is skipped and reported (the master was re-extracted since the snapshot, or the worker is from another DB);
- a draft whose text the master already has for that key is identical and skipped, so a rerun adds nothing;
- a draft whose key the master holds with different text keeps the master's, unless ``replace`` is set (then the
  master's drafts for that key and their scores are dropped).

Per-draft scores (``scores`` rows on a candidate) travel with their draft, except ``agreement``: that one is recomputed
on the master for every row that gained or changed a draft (``sdvet.agreement``), so it covers all drafts of the row.
Row-level scores and reviews are never copied.
"""

from __future__ import annotations

import gzip
import shutil
import sqlite3
import tempfile
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from sdvet.agreement import score_agreement
from sdvet.db import Store
from sdvet.extract import group_of


@dataclass
class Report:
    """Draft counts per ``(engine, group)``."""

    added: Counter = field(default_factory=Counter)
    identical: Counter = field(default_factory=Counter)
    kept: Counter = field(default_factory=Counter)  # master has other text for the key; master's kept
    replaced: Counter = field(default_factory=Counter)  # ... and the worker's replaced it (replace=True)
    mismatched: Counter = field(default_factory=Counter)  # the row is not the same string on the master
    mismatched_rows: set = field(default_factory=set)
    affected: set = field(default_factory=set)  # master rows whose agreement was rescored
    rescored: int = 0  # of those, rows with an agreement score now

    def lines(self) -> list[str]:
        keys = sorted(set(self.added) | set(self.identical) | set(self.kept) | set(self.replaced)
                      | set(self.mismatched))
        out = [f"{'engine':<16}{'group':<10}{'added':>8}{'identical':>10}{'kept':>7}{'replaced':>9}{'mismatched':>11}"]
        for k in keys:
            out.append(f"{k[0]:<16}{k[1]:<10}{self.added[k]:>8}{self.identical[k]:>10}{self.kept[k]:>7}"
                       f"{self.replaced[k]:>9}{self.mismatched[k]:>11}")
        tot = [sum(c.values()) for c in (self.added, self.identical, self.kept, self.replaced, self.mismatched)]
        out.append(f"{'total':<26}{tot[0]:>8}{tot[1]:>10}{tot[2]:>7}{tot[3]:>9}{tot[4]:>11}")
        return out


@contextmanager
def opened(path: Path):
    """The worker DB read-only; a ``.gz`` file is unpacked to a temporary file first (the original is kept)."""
    path = Path(path)
    with tempfile.TemporaryDirectory(prefix="sdvet-merge-") as tmp:
        if path.suffix == ".gz":
            plain = Path(tmp) / path.stem
            with gzip.open(path, "rb") as src, open(plain, "wb") as dst:
                shutil.copyfileobj(src, dst)
            path = plain
        if not path.is_file():
            raise FileNotFoundError(path)
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            yield con
        finally:
            con.close()


def merge(worker: Path, master: Path, engines, replace: bool = False, dry_run: bool = False) -> Report:
    engines = list(engines)
    report = Report()
    store = Store(master)
    db = store.db
    with opened(worker) as w:
        strings = {r["id"]: (r["asset"], r["key"], r["en"], r["grp"])
                   for r in db.execute("SELECT id, asset, key, en, grp FROM strings")}
        wstrings = {r["id"]: (r["asset"], r["key"], r["en"])
                    for r in w.execute("SELECT id, asset, key, en FROM strings")}
        have: dict[tuple, list] = {}
        marks = ",".join("?" * len(engines))
        for r in db.execute(f"SELECT id, string_id, engine, source, text FROM candidates WHERE engine IN ({marks})",
                            engines):
            have.setdefault((r["string_id"], r["engine"], r["source"]), []).append((r["id"], r["text"]))
        newest = {}  # the worker's newest draft per key
        for r in w.execute(f"SELECT * FROM candidates WHERE engine IN ({marks}) ORDER BY id", engines):
            newest[r["string_id"], r["engine"], r["source"]] = r
        wscores: dict[int, list] = {}
        for r in w.execute("SELECT candidate_id, signal, value FROM scores WHERE candidate_id != 0 "
                           "AND signal != 'agreement'"):
            wscores.setdefault(r["candidate_id"], []).append((r["signal"], r["value"]))

        to_add, to_drop = [], []
        for key, c in newest.items():
            sid, engine, _ = key
            m, ws = strings.get(sid), wstrings.get(sid)
            if m is None or ws is None or m[:3] != ws:
                asset = (ws or m or ("", ""))[0]
                report.mismatched[engine, (m[3] if m else None) or group_of(asset)] += 1
                report.mismatched_rows.add(sid)
                continue
            k = (engine, m[3] or group_of(m[0]))
            old = have.get(key, [])
            if any(text == c["text"] for _, text in old):
                report.identical[k] += 1
            elif old and not replace:
                report.kept[k] += 1
            else:
                (report.replaced if old else report.added)[k] += 1
                to_drop += [cid for cid, _ in old]
                to_add.append(c)
                report.affected.add(sid)

        if dry_run:
            return report
        with db:
            for cid in to_drop:
                db.execute("DELETE FROM scores WHERE candidate_id=?", (cid,))
                db.execute("DELETE FROM candidates WHERE id=?", (cid,))
            for c in to_add:
                cur = db.execute(
                    "INSERT INTO candidates (string_id, engine, source, text, problems, created) VALUES (?,?,?,?,?,?)",
                    (c["string_id"], c["engine"], c["source"], c["text"], c["problems"], c["created"]))
                db.executemany(
                    "INSERT OR REPLACE INTO scores (string_id, candidate_id, signal, value) VALUES (?,?,?,?)",
                    [(c["string_id"], cur.lastrowid, s, v) for s, v in wscores.get(c["id"], [])])
    if report.affected:
        report.rescored = score_agreement(store, ids=report.affected)
    store.db.close()
    return report
