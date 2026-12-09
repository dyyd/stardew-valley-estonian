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
CREATE INDEX IF NOT EXISTS reviews_string ON reviews(string_id);
CREATE INDEX IF NOT EXISTS candidates_string ON candidates(string_id);
-- Image review (issue #73, sdvet.review.images): one row per reviewer action or comment on an image area. ``area``
-- is the area's card id (the inventory id of its first region, "Asset/Name@x,y,w,h"). Rows are never deleted;
-- an agent closes one by setting resolved_*.
CREATE TABLE IF NOT EXISTS image_feedback (
    id INTEGER PRIMARY KEY,
    area TEXT NOT NULL,
    action TEXT NOT NULL,      -- approve | changes | keep | defer | pending | comment | reply
    choice TEXT,               -- approve: JSON {"page", "file", "label"} of the chosen candidate (null: a text only)
    text TEXT,                 -- approve: the Estonian text chosen; others: the comment
    parent INTEGER REFERENCES image_feedback(id),
    reviewer TEXT,             -- owner-review (the tool), decisions.json (imported), or an agent's name
    meta TEXT,                 -- JSON: e.g. the original decisions.json entry and its key
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved TEXT,             -- when it was closed (NULL: open)
    resolved_by TEXT,
    resolution TEXT
);
CREATE INDEX IF NOT EXISTS image_feedback_area ON image_feedback(area);
-- Image texts (issue #76, sdvet.images_sync): the ``strings`` rows of group ``image`` are a read-only mirror of the
-- image pipeline, one per image area (asset = the sheet, key = the area id); their Estonian is the newest
-- ``image-sync`` review. This table holds what the Images tab derives for the area. Written only by the sync.
CREATE TABLE IF NOT EXISTS image_texts (
    string_id INTEGER PRIMARY KEY REFERENCES strings(id) ON DELETE CASCADE,
    status TEXT NOT NULL,      -- in_pack | approved | wip | deferred | keep | todo (sdvet.review.images.STATUSES)
    source TEXT,               -- where the Estonian comes from: recipe | transcription | review-tool | e2-recipe | ...
    regions TEXT NOT NULL DEFAULT '[]',  -- JSON list of the inventory region ids of the area
    why TEXT NOT NULL DEFAULT '[]',      -- JSON list: the Images tab's reasons for the status
    synced TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Approved fingerprints of the packaged images (issue #83, sdvet.image_fingerprints): the source of truth for what the
-- owner approved or picked in the Images tab. ``sdvet.export_translations`` writes them to
-- data/translations/image-fingerprints.json, which packaging (tools/make_textures.py, sdvet.build) reads.
CREATE TABLE IF NOT EXISTS image_fingerprints (
    key TEXT PRIMARY KEY,      -- the piece: "<target>@x,y,w,h" or "LanguageButton"
    card TEXT,                 -- the Images tab card (images.json area id) it belongs to
    file TEXT,                 -- the packaged PNG (Text_<id>.png, ...)
    fingerprint TEXT NOT NULL, -- update_check.pixel_hash of its pixels
    recipe TEXT, engine TEXT, fonts TEXT, source TEXT,  -- what it was built from (hashes)
    approved TEXT,             -- YYYY-MM-DD
    approved_by TEXT           -- owner-review, an agent, or "seed: ..."
);
-- The owner's picks that ship (sdvet.pick_store, tools/image_picks.py): per Images-tab card whose newest decision is a
-- pick of an E2 render, the E2 recipe option of each source area it covers. Kept by the review tool
-- (sdvet.review.images ``sync_picks``); ``sdvet.export_translations`` writes data/translations/image-picks.json.
CREATE TABLE IF NOT EXISTS image_picks (
    card TEXT PRIMARY KEY,     -- the Images tab card id
    sources TEXT NOT NULL,     -- JSON [{"region", "recipe", "option", "text"}]: E2 recipe region, its n-th recipe of
                               -- that region, the option's position, the option's Estonian text
    feedback INTEGER,          -- the image_feedback row of the pick
    picked TEXT,               -- YYYY-MM-DD
    picked_by TEXT
);
"""


# Reviewers who are people: the owner's in-game notes, the review tool (sdvet.review) and the owner's decisions
# recorded in data/ and applied by a tool (``owner-decision``: python -m sdvet.segments apply-phrases). A NULL reviewer is the
# first version of the review tool, so it counts as a person too. Every other reviewer ("grok-review-auto",
# "import-todo", ...) is a machine pass. tools/progress.py and the review tool use this same definition.
PEOPLE = ("owner-feedback", "owner-review", "owner-decision")
# The same test as SQL, for a ``reviews`` row (alias r).
PERSON_SQL = f"(r.reviewer IS NULL OR r.reviewer IN ({', '.join(repr(p) for p in PEOPLE)}))"
# Which review's text ships (``Store.decision``), as SQL over the ``reviews`` rows of one string (alias r): the first
# row of ``WHERE <string filter> AND {DECISION_SQL}``. Used by ``decision`` and the review tool's list filters.
DECISION_SQL = f"r.action != 'flag' ORDER BY {PERSON_SQL} DESC, r.id DESC LIMIT 1"
# Image texts (issue #76): the group of the read-only image rows and the reviewer of their Estonian.
IMAGE_GROUP = "image"
IMAGE_REVIEWER = "image-sync"


def is_person(reviewer: str | None) -> bool:
    return reviewer is None or reviewer in PEOPLE


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class Store:
    def __init__(self, path: str | Path, readonly: bool = False):
        """``readonly``: open the file read-only (an export from the master database); the schema is not touched."""
        if readonly:
            self.db = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
            self.db.row_factory = sqlite3.Row
            return
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(reviews)")}
        if "reviewer" not in cols:  # databases created before the column existed
            with self.db:
                self.db.execute("ALTER TABLE reviews ADD COLUMN reviewer TEXT")

    def is_image(self, string_id) -> bool:
        """True for a read-only image row (``sdvet.images_sync``): never edited, reviewed or shipped as text."""
        r = self.db.execute("SELECT grp FROM strings WHERE id=?", (string_id,)).fetchone()
        return r is not None and r["grp"] == IMAGE_GROUP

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

    def person_review(self, string_id) -> dict | None:
        """The newest review a person made on the row (any action, a flag too), or None."""
        r = self.db.execute(
            f"SELECT r.id, r.action, r.text, r.reviewer FROM reviews r WHERE r.string_id=? AND {PERSON_SQL} "
            "ORDER BY r.id DESC LIMIT 1", (string_id,)).fetchone()
        return dict(r) if r else None

    def person_flagged(self, string_id) -> bool:
        """True when the row's newest person's review is a flag: the row needs a person's attention and does not
        count as proofread, but its text keeps shipping (see ``decision``)."""
        person = self.person_review(string_id)
        return person is not None and person["action"] == "flag"

    def decision(self, string_id) -> dict | None:
        """The review whose text ships (issue #19): the newest person's accept/pick/edit when there is one, so a
        later machine edit never replaces an owner's correction and a later person's review replaces an earlier
        one. Without one: the newest machine accept/pick/edit, as before. Flags never decide the text, a person's
        flag included: it only marks the row for attention (``person_flagged``), and the text this rule picks keeps
        shipping. None: no decision (the build falls back to the candidate)."""
        r = self.db.execute(
            f"SELECT r.id, r.action, r.text, r.reviewer FROM reviews r WHERE r.string_id=? AND {DECISION_SQL}",
            (string_id,)).fetchone()
        return dict(r) if r else None

    def final_text(self, string_id) -> str | None:
        """The reviewed text that ships (see ``decision``), or None when the row has no accept/pick/edit."""
        d = self.decision(string_id)
        return d["text"] if d else None


# How often a player sees each group; higher = proofread sooner.
VISIBILITY = {"ui": 1.0, "items": 0.9, "dialogue": 0.7, "events": 0.6, "mail": 0.4, "maps": 0.4, "other": 0.3}


def priority(confidence: float, grp: str | None, broken: bool) -> float:
    if broken:
        return 10.0 + VISIBILITY.get(grp or "other", 0.3)
    return (1.0 - confidence) * VISIBILITY.get(grp or "other", 0.3)
