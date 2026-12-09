"""The owner's picks that ship: the master DB's table ``image_picks`` and its export ``data/translations/image-picks.json``.

A pick in the Images tab (``sdvet.review.images``) is an ``approve`` with a ``choice``: a render on a phase page. Only
picks of E2 renders ship, because only those have a recipe in git that rebuilds them (tools/image_e2*.py). The
review tool resolves such a pick to the E2 recipe option of every source area its card covers (``sync_picks``: the
card's region and its copies on the seasonal sheets or for the other controllers) and keeps one row per card here,
for as long as the pick is the card's newest decision. ``sdvet.export_translations`` writes the table to the file,
which tools/image_picks.py reads, so a machine without the DB (CI, the db-backup restore) builds the same pack.

File format (canonical: ``dumps``)::

    {"version": 1, "cards": {"<card id>": {"picked": "YYYY-MM-DD", "by": "owner-review",
                                           "sources": [{"region": "Asset/Name@x,y,w,h", "recipe": 0, "option": 2,
                                                        "text": "<the option's Estonian>"}]}}}

``region`` is the E2 recipe's region, ``recipe`` which recipe of that region (0: the first in ``image_e2.recipes()``),
``option`` the option's position (``Recipe.options`` are only ever appended; an ``Auto``: its renders' position) and
``text`` the option's text, which the build checks. Only region ids, positions and Estonian texts: never English.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from sdvet import translations

FILE = translations.PICKS_FILE
PATH = translations.EXPORT_DIR / FILE
VERSION = 1
SOURCE_FIELDS = ("region", "recipe", "option", "text")
CARD_FIELDS = ("picked", "by", "sources")
_REGION = re.compile(r"^(?:[A-Za-z0-9_]+/)+[A-Za-z0-9_.\-]+@\d+,\d+,\d+,\d+$")


def db_has_table(db) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='image_picks'").fetchone() is not None


def db_load(db) -> dict[str, dict]:
    """{card: {"picked", "by", "sources", "feedback"}} from the DB ({} without the table)."""
    if not db_has_table(db):
        return {}
    out = {}
    for card, sources, feedback, picked, by in db.execute(
            "SELECT card, sources, feedback, picked, picked_by FROM image_picks"):
        out[card] = {"picked": picked, "by": by, "sources": json.loads(sources), "feedback": feedback}
    return out


def db_store(db, card: str, sources: list[dict], feedback: int | None, picked: str | None, by: str | None) -> None:
    with db:
        db.execute("INSERT INTO image_picks (card, sources, feedback, picked, picked_by) VALUES (?, ?, ?, ?, ?) "
                   "ON CONFLICT(card) DO UPDATE SET sources=excluded.sources, feedback=excluded.feedback, "
                   "picked=excluded.picked, picked_by=excluded.picked_by",
                   (card, json.dumps([{k: s[k] for k in SOURCE_FIELDS} for s in sources], ensure_ascii=False),
                    feedback, picked, by))


def db_delete(db, card: str) -> None:
    with db:
        db.execute("DELETE FROM image_picks WHERE card=?", (card,))


def dumps(cards: dict[str, dict]) -> str:
    return translations.dumps({"version": VERSION, "cards": {
        c: {f: cards[c][f] for f in CARD_FIELDS if cards[c].get(f) is not None}
        for c in sorted(cards, key=translations.natural_key)}})


def load(path: Path = PATH) -> dict[str, dict]:
    """The ``cards`` of a picks file ({} when there is none)."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d.get("cards", {}) if isinstance(d, dict) else {}


def export_json(db, path: Path = PATH) -> bool | None:
    """Write the DB's picks to ``path``; None when the DB has no picks table (the file is left as it is), else whether
    the file changed."""
    if not db_has_table(db):
        return None
    text = dumps(db_load(db))
    path = Path(path)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8")
    return True


def validate(path: Path) -> list[str]:
    """Problems in a committed picks file (format, fields, canonical form)."""
    rel = path.name
    try:
        raw = path.read_text(encoding="utf-8")
        d = json.loads(raw)
    except (OSError, ValueError) as e:
        return [f"{rel}: {e}"]
    if not isinstance(d, dict) or d.get("version") != VERSION or not isinstance(d.get("cards"), dict):
        return [f"{rel}: expected {{\"version\": {VERSION}, \"cards\": {{...}}}}"]
    errs = []
    for card, c in d["cards"].items():
        if not _REGION.match(card) or not isinstance(c, dict) or set(c) - set(CARD_FIELDS):
            errs.append(f"{rel}: {card}: bad card entry")
            continue
        srcs = c.get("sources")
        if not isinstance(srcs, list) or not srcs:
            errs.append(f"{rel}: {card}: no sources")
            continue
        for s in srcs:
            if not (isinstance(s, dict) and set(s) == set(SOURCE_FIELDS) and isinstance(s["region"], str)
                    and _REGION.match(s["region"]) and isinstance(s["recipe"], int) and s["recipe"] >= 0
                    and isinstance(s["option"], int) and s["option"] >= 0 and isinstance(s["text"], str)):
                errs.append(f"{rel}: {card}: bad source {s!r}")
    if not errs and raw != dumps(d["cards"]):
        errs.append(f"{rel}: not in canonical form (written by sdvet.export_translations)")
    return errs
