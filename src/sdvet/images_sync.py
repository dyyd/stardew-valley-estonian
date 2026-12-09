"""Image texts in the translations DB (issue #76): a read-only mirror of the image pipeline.

    uv run python -m sdvet.images_sync --db ~/sdvet/work/strings.db [--images ~/sdvet/images] [--dry-run | --check]

The image pipeline is the source of truth (the recipes in ``tools/image_areas*.py`` that the pack ships, the owner's
decisions, the E2 recipes in ``tools/image_e2*.py``); this module copies the text of every image area into the main
DB so the consistency checks (``sdvet.consistency``, ``tools/phrases.py``, ``tools/term_consistency.py``) see the
image text next to the game text. The rows are never edited by hand: the review tool shows them locked and its API
refuses every save on them, the build never makes a text patch from them. Changes go through the Images tab.

Rows. One ``strings`` row per card of the Images tab (``sdvet.review.images.build_cards``: one text-bearing image
area, its seasonal or per-controller copies included), group ``image`` (``sdvet.db.IMAGE_GROUP``), asset = the sheet
of its first region, key = the card id (``Asset/Name@x,y,w,h``, the id decisions.json and the Images tab use), English
= the transcription (local DB only: ``sdvet.dbdump`` strips ``strings.en``, and the export never writes it), status
``reviewed`` (so no machine pass or queue picks it up). ``image_texts`` holds the Images tab's status
(``derive_status``, not re-implemented here), where the Estonian came from, the regions and the reasons. The Estonian is the newest
review by ``image-sync`` (``sdvet.db.IMAGE_REVIEWER``), so the review tool's history lists every change of it.

The Estonian, by status:

- ``in_pack``: the words the shipped recipes draw (``TextArea.word`` / ``DrawnArea.word`` of every patch of
  ``tools/image_areas.py`` that covers the card, the picked option's text of a ``tools/image_picks.py`` patch,
  joined with " | "); an area shipped by the pack in another way
  (``kind`` done in the transcriptions: the title buttons) has the transcription's Estonian; a copy of an official
  variant's wordless art has none;
- ``approved``: the review tool's approved text when its decision is newer, else the text the owner approved in the
  E2 recipes (``Review.approved``; the E2 report when the recipes cannot be read), else the decided text of
  decisions.json;
- ``wip``, ``deferred``, ``todo``: the decided text, else the first option of the E2 recipe, else the
  transcription's proposal (a note in parentheses is not a text);
- ``keep``: none (the English art stays).

Sync. Upserts every card's row, adds an ``image-sync`` edit when the Estonian changed (deletes them when it no longer
has one), drops any other review, draft or score on an image row (nothing else may write them) and deletes the rows
of areas that are gone. Idempotent: a second run changes nothing. It refuses to run without image cards (no
inventory), so a server started without ``--images`` never empties the mirror. ``--dry-run`` lists the changes;
``--check`` exits 1 when the DB differs from the pipeline (a shipped area's text first) or an image text has a
character outside ``ALLOWED`` (a full-width letter, another script). The E2 recipes' art tokens (``Ｊ``/``ｊ``: the
Joja wordmark kept as drawn) are stored as what they show, "Joja." / "Joja".

Runs at the review server's start (with the Images tab), after every Images-tab decision, and in
``sdvet.release build``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from sdvet.db import IMAGE_GROUP, IMAGE_REVIEWER, Store, _hash

# Letter-like tokens of the E2 recipes for art that is kept as drawn (tools/image_e2_minigames.py): the Joja
# wordmark with its full stop (Ｊ) and without it, before a case ending (ｊ). The mirror stores what the player reads.
ART_TOKENS = {"Ｊ": "Joja.", "ｊ": "Joja"}
# Characters an image text may have: printable ASCII, the Estonian letters and the typographic marks the texts use.
# Anything else (a full-width letter, a token the mirror does not know) is a problem: --check fails on it.
ALLOWED = set(chr(c) for c in range(0x20, 0x7F)) | set("ÕÄÖÜŠŽõäöüšž„“”’–—…")


def readable(text: str | None) -> str | None:
    """An image text with the recipes' art tokens replaced by what they show (``ART_TOKENS``)."""
    if text is None:
        return None
    for tok, shown in ART_TOKENS.items():
        text = text.replace(tok, shown)
    return text


def bad_chars(text: str | None) -> list[str]:
    """Characters of an image text outside ``ALLOWED`` (full-width letters, other scripts, control characters)."""
    return sorted({c for c in text or "" if c not in ALLOWED})


SOURCES = ("recipe", "transcription", "review-tool", "e2-recipe", "e2-report", "decisions-json", "decision",
           "e2-option", "proposal")


# --- the pipeline's texts ------------------------------------------------------------------------------------


@dataclass
class Recipes:
    """What the image recipes draw: ``words`` (shipped patch file -> word), ``approved`` / ``first`` (region ->
    the E2 recipes' approved texts / first option texts, in recipe order)."""
    words: dict[str, str] = field(default_factory=dict)
    approved: dict[str, list[str]] = field(default_factory=dict)
    first: dict[str, list[str]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def load_recipes(e2: bool = True) -> Recipes:
    """Read tools/image_areas.py and tools/image_picks.py (what ships) and tools/image_e2*.py (approved and proposed
    renders). Needs Pillow (the dev group); no game files. A shipped-recipe module that fails to import raises: the mirror must not guess
    what ships. An E2 module that fails is noted, and the E2 report's texts are used instead."""
    from sdvet.review.images import TOOLS, _tool_modules

    _tool_modules()
    import image_areas  # noqa: PLC0415

    out = Recipes()
    for area in image_areas.AREAS:
        if getattr(area, "owner", ()):  # waits for the owner: not shipped (make_textures skips it)
            continue
        word = getattr(area, "word", "") or ""
        if word:
            out.words[f"Text_{area.id}.png"] = word
    import image_picks  # noqa: PLC0415 - the picked E2 renders that ship (they import every E2 recipe)

    for p in image_picks.pieces():
        out.words[p["file"]] = p["text"]
    if e2 and any(TOOLS.glob("image_e2_*.py")):
        try:
            import image_e2  # noqa: PLC0415

            recs = image_e2.recipes(strict=False)
        except Exception as e:  # noqa: BLE001
            out.notes.append(f"E2 recipes not read ({type(e).__name__}: {e}): using the E2 report")
            recs = []
        for r in recs:
            rv = getattr(r, "review", None)
            if rv is not None and rv.approved:
                out.approved.setdefault(r.region, []).append(rv.approved)
            texts = [o.text for o in r.options] if getattr(r, "options", None) else list(getattr(r, "texts", []))
            # the first option that draws Estonian ("keep ..." options leave the English art: image_e2.kept)
            text = next((t for t in texts if t and not image_e2.kept(t)), "")
            if text:
                out.first.setdefault(r.region, []).append(text)
    return out


def _join(texts) -> str | None:
    texts = [t for t in dict.fromkeys(t.strip() for t in texts if isinstance(t, str)) if t]
    return " | ".join(texts) or None


def _proposal(t) -> str | None:
    """A transcription's Estonian, unless it is a note ("(use the wordless international art)", "keep ...")."""
    if not isinstance(t, str) or not t.strip() or t.strip().startswith("(") or t.strip().lower().startswith("keep "):
        return None
    return t.strip()


def area_text(card: dict, rec: Recipes) -> tuple[str | None, str | None]:
    """(Estonian, source) of one Images-tab card (see the module doc)."""
    from sdvet.review.images import IMPORTED

    st, t = card["status"], card["texts"]
    dec = card.get("decision") or None
    regions = card["regions"]
    if st == "keep":
        return None, None
    if st == "in_pack":
        words = _join(rec.words[f] for f in card.get("patches", []) if f in rec.words)
        if words:
            return words, "recipe"
        if card.get("kind") == "done" and (p := _proposal(t.get("proposal"))):
            return p, "transcription"
        return None, None
    decided = t.get("decided") if dec and dec.get("action") == "approve" else None
    if st == "approved":
        if decided and dec.get("reviewer") != IMPORTED:
            return decided, "review-tool"
        if e2 := _join(x for g in regions for x in rec.approved.get(g, [])):
            return e2, "e2-recipe"
        if t.get("approved"):
            return t["approved"], "e2-report"
        if decided:
            return decided, "decisions-json"
        return None, None
    if decided:
        return decided, "decision"
    if first := _join(x for g in regions for x in rec.first.get(g, [])):
        return first, "e2-option"
    if p := _proposal(t.get("proposal")):
        return p, "proposal"
    return None, None


def expected_rows(cards: list[dict], rec: Recipes) -> dict[tuple[str, str], dict]:
    """(asset, key) -> the row the DB should have for each card."""
    out = {}
    for c in cards:
        et, source = area_text(c, rec)
        et = readable(et)
        en = c["texts"].get("en")
        out[c["sheet"], c["id"]] = {
            "asset": c["sheet"], "key": c["id"], "en": en if isinstance(en, str) else "", "et": et,
            "status": c["status"], "source": source, "regions": json.dumps(c["regions"], ensure_ascii=False),
            "why": json.dumps(c["why"], ensure_ascii=False)}
    return out


# --- the DB side -----------------------------------------------------------------------------------------------


def current_rows(store: Store) -> dict[tuple[str, str], dict]:
    """(asset, key) -> the image row as the DB has it: id, en, et (newest image-sync text), status, source,
    regions, why, and ``foreign``: how many reviews, drafts or scores of anything else it has."""
    db = store.db
    out = {}
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='image_texts'").fetchone():
        return out  # a database from before issue #76, opened read-only: no image rows yet
    for r in db.execute("SELECT s.id, s.asset, s.key, s.en, s.en_hash, s.status AS row_status, t.status, t.source, "
                        "t.regions, t.why FROM strings s LEFT JOIN image_texts t ON t.string_id = s.id "
                        "WHERE s.grp = ?", (IMAGE_GROUP,)):
        et = db.execute("SELECT text FROM reviews WHERE string_id=? AND reviewer=? AND action != 'flag' "
                        "ORDER BY id DESC LIMIT 1", (r["id"], IMAGE_REVIEWER)).fetchone()
        foreign = sum(db.execute(q, (r["id"],)).fetchone()[0] for q in (
            f"SELECT COUNT(*) FROM reviews WHERE string_id=? AND COALESCE(reviewer, '') != '{IMAGE_REVIEWER}'",
            f"SELECT COUNT(*) FROM reviews WHERE string_id=? AND reviewer = '{IMAGE_REVIEWER}' AND action = 'flag'",
            "SELECT COUNT(*) FROM candidates WHERE string_id=?",
            "SELECT COUNT(*) FROM scores WHERE string_id=?"))
        out[r["asset"], r["key"]] = {**dict(r), "et": et["text"] if et else None, "foreign": foreign}
    return out


@dataclass
class SyncResult:
    added: list[str] = field(default_factory=list)
    text: list[str] = field(default_factory=list)  # Estonian changed
    status: list[str] = field(default_factory=list)  # status, source, regions or reasons changed
    english: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    foreign: list[str] = field(default_factory=list)  # other reviews/drafts/scores dropped
    shipped_differs: list[str] = field(default_factory=list)  # in_pack areas whose DB text differs (before sync)
    bad_chars: list[str] = field(default_factory=list)  # areas whose text has characters outside ALLOWED
    counts: dict[str, int] = field(default_factory=dict)  # rows by status after the sync
    notes: list[str] = field(default_factory=list)
    dry_run: bool = False

    @property
    def changed(self) -> bool:
        return any((self.added, self.text, self.status, self.english, self.removed, self.foreign))

    def summary(self) -> dict:
        return {"dry_run": self.dry_run, "added": len(self.added), "text_changed": len(self.text),
                "status_changed": len(self.status), "english_changed": len(self.english),
                "removed": len(self.removed), "foreign_dropped": len(self.foreign),
                "shipped_differs": len(self.shipped_differs), "bad_chars": self.bad_chars,
                "rows": sum(self.counts.values()),
                "by_status": self.counts, "notes": self.notes}


def sync_rows(store: Store, want: dict[tuple[str, str], dict], dry_run: bool = False) -> SyncResult:
    """Make the image rows of ``store`` equal ``want`` (``expected_rows``). See the module doc."""
    db = store.db
    have = current_rows(store)
    res = SyncResult(dry_run=dry_run)
    clash = [f"{a}:{k}" for (a, k) in want if (a, k) not in have and db.execute(
        "SELECT 1 FROM strings WHERE asset=? AND key=?", (a, k)).fetchone()]
    if clash:
        raise SystemExit(f"error: game-text rows have the image areas' asset and key: {clash[:5]}")
    plan = []
    for ak, w in want.items():
        name = f"{w['asset']}:{w['key']}"
        h = have.get(ak)
        if h is None:
            res.added.append(name)
            plan.append(("add", w, None))
            continue
        if w["status"] == "in_pack" and h["et"] != w["et"]:
            res.shipped_differs.append(name)
        if h["et"] != w["et"]:
            res.text.append(name)
        if (h["status"], h["source"], h["regions"], h["why"]) != (w["status"], w["source"], w["regions"], w["why"]):
            res.status.append(name)
        if h["en"] != w["en"] or h["en_hash"] != _hash(w["en"]) or h["row_status"] != "reviewed":
            res.english.append(name)
        if h["foreign"]:
            res.foreign.append(name)
        plan.append(("update", w, h))
    for ak, h in have.items():
        if ak not in want:
            res.removed.append(f"{ak[0]}:{ak[1]}")
            plan.append(("remove", None, h))
    res.counts = dict(sorted(Counter(w["status"] for w in want.values()).items()))
    res.bad_chars = [f"{w['asset']}:{w['key']}: {' '.join(repr(c) for c in bad)}" for w in want.values()
                     if (bad := bad_chars(w["et"]))]
    if dry_run or not res.changed:
        return res
    with db:
        for op, w, h in plan:
            if op == "remove":
                for t in ("reviews", "candidates", "scores", "image_texts"):
                    db.execute(f"DELETE FROM {t} WHERE string_id=?", (h["id"],))
                db.execute("DELETE FROM strings WHERE id=?", (h["id"],))
                continue
            if op == "add":
                sid = db.execute("INSERT INTO strings (asset, key, en, en_hash, sources, grp, status) "
                                 "VALUES (?,?,?,?,'{}',?,'reviewed')",
                                 (w["asset"], w["key"], w["en"], _hash(w["en"]), IMAGE_GROUP)).lastrowid
                old_et = None
            else:
                sid, old_et = h["id"], h["et"]
                db.execute("UPDATE strings SET en=?, en_hash=?, status='reviewed' WHERE id=?",
                           (w["en"], _hash(w["en"]), sid))
                db.execute(f"DELETE FROM reviews WHERE string_id=? AND (COALESCE(reviewer, '') != '{IMAGE_REVIEWER}'"
                           " OR action = 'flag')", (sid,))
                db.execute("DELETE FROM scores WHERE string_id=?", (sid,))
                db.execute("DELETE FROM candidates WHERE string_id=?", (sid,))
            if w["et"] is None and old_et is not None:
                db.execute("DELETE FROM reviews WHERE string_id=? AND reviewer=?", (sid, IMAGE_REVIEWER))
            elif w["et"] is not None and w["et"] != old_et:
                db.execute("INSERT INTO reviews (string_id, action, text, reviewer) VALUES (?, 'edit', ?, ?)",
                           (sid, w["et"], IMAGE_REVIEWER))
            old = db.execute("SELECT status, source, regions, why FROM image_texts WHERE string_id=?",
                             (sid,)).fetchone()
            if old is None or tuple(old) != (w["status"], w["source"], w["regions"], w["why"]):
                db.execute("INSERT OR REPLACE INTO image_texts (string_id, status, source, regions, why, synced) "
                           "VALUES (?,?,?,?,?, CURRENT_TIMESTAMP)",
                           (sid, w["status"], w["source"], w["regions"], w["why"]))
    return res


def sync(store: Store, images, dry_run: bool = False, rec: Recipes | None = None) -> SyncResult:
    """Sync the image rows from an ``sdvet.review.images.Images`` (its cards, with the DB's feedback)."""
    cards = images.cards()
    if not cards:
        raise SystemExit("error: no image cards (no inventory.json/transcriptions.json in the image folder): "
                         "refusing to sync, it would remove every image row")
    rec = rec or load_recipes()
    res = sync_rows(store, expected_rows(cards, rec), dry_run)
    res.notes += rec.notes
    # textures.json older than the recipes: the status follows the recipes, the pack needs tools/make_textures.py
    res.notes += [n for n in images.set.load()["notes"] if "textures.json" in n and "make_textures" in n]
    return res


def image_rows(store: Store) -> list[dict]:
    """Every image row with its Estonian and status, for the export and the checks: dicts with id, asset, key, en,
    et, status, source, regions (list)."""
    out = []
    for (asset, key), r in sorted(current_rows(store).items()):
        out.append({"id": r["id"], "asset": asset, "key": key, "en": r["en"], "et": r["et"], "status": r["status"],
                    "source": r["source"], "regions": json.loads(r["regions"] or "[]")})
    return out


# --- CLI -------------------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    from sdvet.review.images import ImageSet, Images

    ap = argparse.ArgumentParser(prog="python -m sdvet.images_sync", description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, required=True, help="the translations DB (e.g. ~/sdvet/work/strings.db)")
    ap.add_argument("--images", type=Path, help="image folder with inventory.json (default ~/sdvet/images or "
                                                "~/sdvet/work/images)")
    ap.add_argument("--pages", type=Path, nargs="*", help="folders with the phase pages (default <images>/previews)")
    ap.add_argument("--textures", type=Path, help="the pack's textures.json (default src/sdvet/pack_assets)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="list the changes, write nothing")
    g.add_argument("--check", action="store_true", help="exit 1 when the DB differs from the image pipeline")
    a = ap.parse_args(argv)
    if not a.db.expanduser().is_file():
        raise SystemExit(f"error: no database at {a.db}")
    store = Store(a.db.expanduser())
    imageset = ImageSet(a.images, a.pages, a.textures)
    if imageset.images is None:
        raise SystemExit("error: no image folder found: give --images")
    imgs = Images(store.db, imageset, sync_decisions=False)
    res = sync(store, imgs, dry_run=a.dry_run or a.check)
    print(json.dumps(res.summary(), ensure_ascii=False, indent=1))
    if a.dry_run or a.check:
        for title, items in (("shipped area's text differs", res.shipped_differs), ("add", res.added),
                             ("text", res.text), ("status", res.status), ("english", res.english),
                             ("remove", res.removed), ("foreign reviews/drafts", res.foreign)):
            for x in items:
                print(f"{title}: {x}")
    for x in res.bad_chars:
        print(f"bad characters: {x}", file=sys.stderr)
    if a.check and res.changed:
        print("image rows differ from the image pipeline: run python -m sdvet.images_sync --db ...", file=sys.stderr)
        raise SystemExit(1)
    if a.check and res.bad_chars:
        print("image texts with characters that are not Estonian text (see ALLOWED)", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
