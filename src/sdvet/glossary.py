"""Glossary of game terms (item, building, skill and season names) with Estonian candidates.

Usage: python -m sdvet.glossary STRINGS_DB

Terms are the name rows of the strings table; et_candidates holds the distinct TartuNLP
drafts of that row (with the sources that produced each). Rebuilding refreshes the English,
de/ru and candidates but keeps et_final and status. Character, place and festival names are
never translated (project rule), so they are not glossary terms.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict

from sdvet.db import Store

SCHEMA = """
CREATE TABLE IF NOT EXISTS glossary (
    id INTEGER PRIMARY KEY,
    term_en TEXT NOT NULL,
    asset TEXT NOT NULL,
    key TEXT NOT NULL,
    de TEXT,
    ru TEXT,
    et_candidates TEXT NOT NULL DEFAULT '[]',  -- [{"text": ..., "sources": ["eng", ...]}]
    et_final TEXT,
    status TEXT NOT NULL DEFAULT 'candidate',  -- candidate | approved | rejected
    UNIQUE (asset, key)
);
"""

_NAME_KEY = re.compile(r"_Name(?:_Female|_Male)?$")
# asset -> predicate on the key
RULES = {
    # items
    **{a: _NAME_KEY.search for a in ("Strings/Objects", "Strings/BigCraftables", "Strings/Tools",
                                     "Strings/Weapons", "Strings/Shirts", "Strings/Pants")},
    "Strings/Furniture": lambda k: True,  # every value is a furniture display name
    "Data/hats": lambda k: k.endswith("#f5"),  # display name field
    "Data/Boots": lambda k: k.endswith("#f6"),  # display name field
    # buildings
    "Strings/Buildings": lambda k: k.endswith("_Name"),
    # skills (1.6 names + the older Farmer.cs ones, which include Luck) and seasons
    "Strings/1_6_Strings": re.compile(r"^SkillName_\d+$").match,
    "Strings/StringsFromCSFiles": lambda k: k in TERM_KEYS_CS,
}
TERM_KEYS_CS = {f"Farmer.cs.{n}" for n in range(1991, 1997)} | {f"Utility.cs.{n}" for n in range(5680, 5684)}
NAME_ASSETS = {"Strings/NPCNames"}  # English values here are character names: excluded as terms


def ensure_schema(store: Store) -> None:
    store.db.executescript(SCHEMA)


def _drafts(store: Store) -> dict[int, list[dict]]:
    out: dict[int, dict[str, list[str]]] = defaultdict(dict)
    for r in store.db.execute("SELECT string_id, source, text FROM candidates WHERE engine='tartunlp' ORDER BY id"):
        out[r["string_id"]].setdefault(r["text"], []).append(r["source"])
    return {sid: [{"text": t, "sources": s} for t, s in d.items()] for sid, d in out.items()}


def build(store: Store) -> int:
    """(Re)fill the glossary from the strings table; returns the number of terms."""
    ensure_schema(store)
    marks = ",".join("?" * len(NAME_ASSETS))
    people = {r[0] for r in store.db.execute(f"SELECT en FROM strings WHERE asset IN ({marks})", list(NAME_ASSETS))}
    drafts = _drafts(store)
    marks = ",".join("?" * len(RULES))
    rows = []
    for r in store.db.execute(f"SELECT id, asset, key, en, sources FROM strings WHERE asset IN ({marks}) ORDER BY id",
                              list(RULES)):
        if not RULES[r["asset"]](r["key"]) or r["en"].strip() in people:
            continue
        src = json.loads(r["sources"])
        rows.append((r["en"], r["asset"], r["key"], src.get("de"), src.get("ru"),
                     json.dumps(drafts.get(r["id"], []), ensure_ascii=False)))
    with store.db:
        store.db.executemany(
            "INSERT INTO glossary (term_en, asset, key, de, ru, et_candidates) VALUES (?,?,?,?,?,?)"
            " ON CONFLICT (asset, key) DO UPDATE SET term_en=excluded.term_en, de=excluded.de, ru=excluded.ru,"
            " et_candidates=excluded.et_candidates", rows)
        keep = {(a, k) for _, a, k, *_ in rows}
        stale = [(r["id"],) for r in store.db.execute("SELECT id, asset, key FROM glossary")
                 if (r["asset"], r["key"]) not in keep]
        store.db.executemany("DELETE FROM glossary WHERE id=?", stale)
    return len(rows)


def terms(store: Store) -> list[dict]:
    ensure_schema(store)
    return [{**dict(r), "et_candidates": json.loads(r["et_candidates"])}
            for r in store.db.execute("SELECT * FROM glossary ORDER BY id")]


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        sys.exit("usage: python -m sdvet.glossary STRINGS_DB")
    store = Store(argv[0])
    n = build(store)
    by_asset = defaultdict(int)
    for t in terms(store):
        by_asset[t["asset"]] += 1
    print(f"{n} glossary terms: " + ", ".join(f"{a} {c}" for a, c in sorted(by_asset.items())))


if __name__ == "__main__":
    main()
