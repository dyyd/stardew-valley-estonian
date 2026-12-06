"""SQLite store: one row per game string (asset + key), with every engine's
candidate, every score and every review decision kept against it."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS strings (
    id INTEGER PRIMARY KEY,
    asset TEXT NOT NULL,
    key TEXT NOT NULL,
    en TEXT NOT NULL,
    en_hash TEXT NOT NULL,
    sources TEXT NOT NULL DEFAULT '{}',   -- {"de": ..., "ru": ..., "fr": ...} official lines
    speaker TEXT,
    grp TEXT,
    max_len INTEGER,
    status TEXT NOT NULL DEFAULT 'pending', -- pending | done | reviewed
    UNIQUE (asset, key)
);
CREATE TABLE IF NOT EXISTS candidates (
    id INTEGER PRIMARY KEY,
    string_id INTEGER NOT NULL REFERENCES strings(id) ON DELETE CASCADE,
    engine TEXT NOT NULL,      -- tartunlp | claude-* | translategemma
    source TEXT NOT NULL,      -- language the draft was made from: eng | ger | rus | multi
    text TEXT NOT NULL,        -- unmasked Estonian
    problems TEXT NOT NULL DEFAULT '[]',
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS scores (
    string_id INTEGER NOT NULL REFERENCES strings(id) ON DELETE CASCADE,
    candidate_id INTEGER NOT NULL DEFAULT 0,  -- 0 = score for the row as a whole
    signal TEXT NOT NULL,
    value REAL NOT NULL,
    PRIMARY KEY (string_id, candidate_id, signal)
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY,
    string_id INTEGER NOT NULL REFERENCES strings(id) ON DELETE CASCADE,
    action TEXT NOT NULL,      -- accept | pick | edit | flag
    text TEXT,
    needed_edit INTEGER,
    naturalness INTEGER,       -- 1-5 calibration label
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewer TEXT              -- who decided (e.g. "owner-feedback"); NULL = review tool
);
"""


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(reviews)")}
        if "reviewer" not in cols:  # databases created before the column existed
            with self.db:
                self.db.execute("ALTER TABLE reviews ADD COLUMN reviewer TEXT")

    def upsert_string(self, asset, key, en, sources, speaker=None, grp=None, max_len=None) -> None:
        h = _hash(en)
        row = self.db.execute("SELECT id, en_hash FROM strings WHERE asset=? AND key=?", (asset, key)).fetchone()
        with self.db:
            if row is None:
                self.db.execute(
                    "INSERT INTO strings (asset, key, en, en_hash, sources, speaker, grp, max_len) VALUES (?,?,?,?,?,?,?,?)",
                    (asset, key, en, h, json.dumps(sources, ensure_ascii=False), speaker, grp, max_len),
                )
            elif row["en_hash"] != h:
                self.db.execute("DELETE FROM candidates WHERE string_id=?", (row["id"],))
                self.db.execute("DELETE FROM scores WHERE string_id=?", (row["id"],))
                self.db.execute(
                    "UPDATE strings SET en=?, en_hash=?, sources=?, status='pending' WHERE id=?",
                    (en, h, json.dumps(sources, ensure_ascii=False), row["id"]),
                )
            else:
                self.db.execute(
                    "UPDATE strings SET sources=? WHERE id=?", (json.dumps(sources, ensure_ascii=False), row["id"])
                )

    def bulk_upsert(self, rows) -> int:
        """Upsert many rows (dicts with asset, key, en, sources[, speaker, grp, max_len]) in one
        transaction. Changed English drops candidates/scores and resets status, like upsert_string;
        speaker and grp are refreshed. Returns the number of rows processed."""
        existing = {(r["asset"], r["key"]): (r["id"], r["en_hash"])
                    for r in self.db.execute("SELECT id, asset, key, en_hash FROM strings")}
        n = 0
        with self.db:
            for r in rows:
                h = _hash(r["en"])
                src = json.dumps(r.get("sources") or {}, ensure_ascii=False)
                speaker, grp, max_len = r.get("speaker"), r.get("grp"), r.get("max_len")
                old = existing.get((r["asset"], r["key"]))
                if old is None:
                    cur = self.db.execute(
                        "INSERT INTO strings (asset, key, en, en_hash, sources, speaker, grp, max_len)"
                        " VALUES (?,?,?,?,?,?,?,?)",
                        (r["asset"], r["key"], r["en"], h, src, speaker, grp, max_len),
                    )
                    existing[(r["asset"], r["key"])] = (cur.lastrowid, h)
                elif old[1] != h:
                    self.db.execute("DELETE FROM candidates WHERE string_id=?", (old[0],))
                    self.db.execute("DELETE FROM scores WHERE string_id=?", (old[0],))
                    self.db.execute(
                        "UPDATE strings SET en=?, en_hash=?, sources=?, speaker=?, grp=?, max_len=?,"
                        " status='pending' WHERE id=?",
                        (r["en"], h, src, speaker, grp, max_len, old[0]),
                    )
                    existing[(r["asset"], r["key"])] = (old[0], h)
                else:
                    self.db.execute(
                        "UPDATE strings SET sources=?, speaker=?, grp=?, max_len=? WHERE id=?",
                        (src, speaker, grp, max_len, old[0]),
                    )
                n += 1
        return n

    def row_id(self, asset, key) -> int:
        return self.db.execute("SELECT id FROM strings WHERE asset=? AND key=?", (asset, key)).fetchone()["id"]

    def status(self, string_id) -> str:
        return self.db.execute("SELECT status FROM strings WHERE id=?", (string_id,)).fetchone()["status"]

    def mark_done(self, string_id) -> None:
        with self.db:
            self.db.execute("UPDATE strings SET status='done' WHERE id=?", (string_id,))

    def add_candidate(self, string_id, engine, source, text, problems) -> int:
        with self.db:
            cur = self.db.execute(
                "INSERT INTO candidates (string_id, engine, source, text, problems) VALUES (?,?,?,?,?)",
                (string_id, engine, source, text, json.dumps(problems)),
            )
        return cur.lastrowid

    def replace_candidate(self, string_id, engine, source, text, problems) -> int:
        """Store the single candidate of `engine` for a row, replacing an earlier one (so re-importing a
        batch is idempotent). Scores of a replaced candidate are dropped unless the text is unchanged."""
        old = self.db.execute(
            "SELECT id, text FROM candidates WHERE string_id=? AND engine=? ORDER BY id", (string_id, engine)
        ).fetchall()
        keep = next((o for o in old if o["text"] == text), None)
        with self.db:
            for o in old:
                if o is not keep:
                    self.db.execute("DELETE FROM scores WHERE string_id=? AND candidate_id=?", (string_id, o["id"]))
                    self.db.execute("DELETE FROM candidates WHERE id=?", (o["id"],))
            if keep is not None:
                self.db.execute("UPDATE candidates SET source=?, problems=? WHERE id=?",
                                (source, json.dumps(problems), keep["id"]))
                return keep["id"]
            cur = self.db.execute(
                "INSERT INTO candidates (string_id, engine, source, text, problems) VALUES (?,?,?,?,?)",
                (string_id, engine, source, text, json.dumps(problems)),
            )
        return cur.lastrowid

    def candidates(self, string_id) -> list[dict]:
        rows = self.db.execute(
            "SELECT id, engine, source, text, problems FROM candidates WHERE string_id=? ORDER BY id", (string_id,)
        )
        return [{**dict(r), "problems": json.loads(r["problems"])} for r in rows]

    # --- scores -------------------------------------------------------------
    def set_score(self, string_id, signal, value, candidate_id=0) -> None:
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO scores (string_id, candidate_id, signal, value) VALUES (?,?,?,?)",
                (string_id, candidate_id, signal, float(value)),
            )

    def _scores(self, string_id, candidate_id=0) -> dict:
        rows = self.db.execute(
            "SELECT signal, value FROM scores WHERE string_id=? AND candidate_id=?", (string_id, candidate_id)
        )
        return {r["signal"]: r["value"] for r in rows}

    # --- review queue ---------------------------------------------------------
    def queue(self, limit=50) -> list[dict]:
        """Unreviewed rows, worst first: any hard-check problem, then (1 - confidence) x visibility."""
        out = []
        for r in self.db.execute("SELECT id, asset, key, en, grp FROM strings WHERE status != 'reviewed'"):
            cands = self.candidates(r["id"])
            conf = self._scores(r["id"]).get("confidence", 0.5)
            prio = priority(conf, r["grp"], broken=any(c["problems"] for c in cands) or not cands)
            out.append({**dict(r), "priority": prio, "confidence": conf})
        out.sort(key=lambda x: -x["priority"])
        return out[:limit]

    def row(self, string_id) -> dict:
        r = self.db.execute("SELECT * FROM strings WHERE id=?", (string_id,)).fetchone()
        cands = [{**c, "scores": self._scores(string_id, c["id"])} for c in self.candidates(string_id)]
        reviews = [dict(x) for x in self.db.execute(
            "SELECT action, text, needed_edit, naturalness, created, reviewer FROM reviews WHERE string_id=? ORDER BY id",
            (string_id,))]
        return {**dict(r), "sources": json.loads(r["sources"]), "candidates": cands,
                "scores": self._scores(string_id), "reviews": reviews}

    def add_review(self, string_id, action, text=None, needed_edit=None, naturalness=None, reviewer=None) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO reviews (string_id, action, text, needed_edit, naturalness, reviewer)"
                " VALUES (?,?,?,?,?,?)",
                (string_id, action, text, None if needed_edit is None else int(needed_edit), naturalness, reviewer),
            )
            if action != "flag":
                self.db.execute("UPDATE strings SET status='reviewed' WHERE id=?", (string_id,))

    def final_text(self, string_id) -> str | None:
        r = self.db.execute(
            "SELECT text FROM reviews WHERE string_id=? AND action != 'flag' ORDER BY id DESC LIMIT 1", (string_id,)
        ).fetchone()
        return r["text"] if r else None


# How often a player sees each group; higher = proofread sooner.
VISIBILITY = {"ui": 1.0, "items": 0.9, "dialogue": 0.7, "events": 0.6, "mail": 0.4, "maps": 0.4, "other": 0.3}


def priority(confidence: float, grp: str | None, broken: bool) -> float:
    if broken:
        return 10.0 + VISIBILITY.get(grp or "other", 0.3)
    return (1.0 - confidence) * VISIBILITY.get(grp or "other", 0.3)
