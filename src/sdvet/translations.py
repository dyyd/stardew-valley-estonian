"""The committed export of the shipped Estonian text (issue #64): ``data/translations/``.

The master database lives outside the repo because it also holds the game's English and the official de/ru/fr lines.
What the pack ships is Estonian we made, so it is committed here, one file per asset, without any game text:

``data/translations/text/<asset>.json``::

    {
      "asset": "Strings/UI",
      "rows": {"<key>": {"et": "<Estonian>", "source": "<engine or reviewer>", "en_hash": "<hash>"}, ...},
      "untranslated": {"<key>": "<hash>", ...}
    }

- ``rows``: every row the pack ships, with the text ``build.choose`` picks (before ``textmode.normalise`` and the
  credits fix, which the build applies again), where it came from (``claude-opus-5-5`` for the main engine's
  candidate, otherwise the reviewer whose review decides, ``Store.decision``: ``owner-review``, ``owner-feedback``,
  ``grok-review-auto``, ...) and ``en_hash``, the ``Store`` hash of the English source line (``db._hash``: the first
  16 hex digits of its SHA-256). The English itself is never stored.
- ``untranslated``: the hash of every other extracted row (not shipped: no candidate yet, identical to the English,
  a credits name ...), so ``sdvet.update_check`` can tell a new game line from one we chose not to ship.

Keys are in natural order (``#q2`` before ``#q10``), the JSON is indented and ends with a newline, so a review round
shows up in ``git diff`` as the changed lines only.

``data/translations/images.json``: the image areas' texts, exported from the DB's image rows (group ``image``, the
read-only mirror ``sdvet.images_sync`` keeps in step with the image pipeline; issue #76), so the text files and this
file come from one database: ``{"areas": {"<asset>@x,y,w,h": {"action": "translate"|"keep"|"pending", "status":
"in_pack"|"approved"|"wip"|"deferred"|"keep"|"todo", "et": ..., "source": ...}}}``. ``action``: translate (in the
pack or approved), keep (the English art stays), pending (not decided). ``et`` is the text drawn (or to be drawn);
an area shipped as a copy of an official variant's wordless art has none. ``source`` says where the Estonian comes
from (``sdvet.images_sync.SOURCES``), ``regions`` the area's other region ids (its copies on the seasonal sheets or
elsewhere; ``sdvet.update_check`` hashes them all). The English is never written. The image rows are never in ``text/``.

``import_export`` loads the files into a database made by ``sdvet.extract`` from your own game files, so
``sdvet.build`` then ships the same text: a row whose ``source`` is the main engine becomes that engine's candidate,
every other row a review by its ``source``. A row whose English hash no longer matches the game is imported as a
``stale`` candidate (engine ``import-stale``, problem ``stale-source``): never shipped, listed in the import report and
by the review tool's "stale" filter until someone reviews it.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from sdvet.db import IMAGE_GROUP, Store

ROOT = Path(__file__).resolve().parents[2]
EXPORT_DIR = ROOT / "data" / "translations"
TEXT = "text"
IMAGES_FILE = "images.json"
HASHES_FILE = "source-hashes.json"  # sdvet.update_check
FINGERPRINTS_FILE = "image-fingerprints.json"  # sdvet.image_fingerprints: approved pixels of the packaged images
PICKS_FILE = "image-picks.json"  # sdvet.pick_store: the owner's picked E2 renders that ship (tools/image_picks.py)
ENGINE = "claude-opus-5-5"  # same as build.ENGINE (not imported: build imports the whole pipeline)
STALE_ENGINE = "import-stale"
STALE_PROBLEM = "stale-source"
ROW_FIELDS = ("et", "source", "en_hash")
FILE_FIELDS = ("asset", "rows", "untranslated")
AREA_FIELDS = ("action", "status", "et", "source", "decided", "regions")
AREA_ACTIONS = {"translate", "keep", "pending"}
AREA_STATUSES = {"in_pack", "approved", "wip", "deferred", "keep", "todo"}
_HASH = re.compile(r"^[0-9a-f]{16}$")
_SOURCE = re.compile(r"^[a-z0-9][a-z0-9.-]*$")
_AREA_ID = re.compile(r"^[A-Za-z0-9_/.-]+@\d+,\d+,\d+,\d+$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# --- format ----------------------------------------------------------------------------------------------------


def natural_key(key: str) -> list:
    """Sort key that orders digit runs as numbers: ``a#q2`` < ``a#q10``; ties broken by the plain string."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", key) if p] + [(2, 0, key)]


def asset_path(out: Path, asset: str) -> Path:
    return out / TEXT / f"{asset}.json"


def dumps(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def file_data(asset: str, rows: dict[str, dict], untranslated: dict[str, str]) -> dict:
    return {"asset": asset,
            "rows": {k: {f: rows[k][f] for f in ROW_FIELDS} for k in sorted(rows, key=natural_key)},
            "untranslated": {k: untranslated[k] for k in sorted(untranslated, key=natural_key)}}


# --- export ----------------------------------------------------------------------------------------------------


def source_of(store: Store, string_id: int, reason: str) -> str:
    """Who made the shipped text: the deciding review's reviewer, or the main engine for a candidate."""
    if reason == "candidate":
        return ENGINE
    d = store.decision(string_id)
    return (d or {}).get("reviewer") or "owner-review"  # NULL = the first review tool, a person


def collect(store: Store) -> dict[str, dict]:
    """{asset: file data} for every asset with an extracted row (all groups)."""
    from sdvet.build import choose, shipped_text  # local: build imports most of the pipeline

    rows: dict[str, dict[str, dict]] = {}
    untranslated: dict[str, dict[str, str]] = {}
    for r in store.db.execute("SELECT id, asset, key, en, en_hash FROM strings WHERE COALESCE(grp, '') != ? "
                              "ORDER BY asset, id", (IMAGE_GROUP,)):  # image rows: images.json
        rows.setdefault(r["asset"], {})
        untranslated.setdefault(r["asset"], {})
        shipped, reason = shipped_text(store, r)
        if shipped is None:
            untranslated[r["asset"]][r["key"]] = r["en_hash"]
            continue
        text, _ = choose(store, r["id"])  # the text before normalise: the build normalises it again
        rows[r["asset"]][r["key"]] = {"et": text, "source": source_of(store, r["id"], reason), "en_hash": r["en_hash"]}
    return {a: file_data(a, rows[a], untranslated[a]) for a in sorted(rows)}


def image_data(store: Store) -> dict | None:
    """images.json from the DB's image rows (``sdvet.images_sync``), or None when the DB has none (not synced)."""
    from sdvet.images_sync import image_rows

    rows = image_rows(store)
    if not rows:
        return None
    areas = {}
    for r in sorted(rows, key=lambda r: natural_key(r["key"])):
        if not _AREA_ID.match(r["key"]):
            continue
        status = r["status"] or "todo"
        action = "keep" if status == "keep" else "translate" if status in ("in_pack", "approved") else "pending"
        out = {"action": action, "status": status}
        if r["et"]:
            out["et"] = r["et"]
        out["source"] = r["source"] or "none"
        if others := [g for g in r["regions"] if g != r["key"]]:
            out["regions"] = others  # the area's other copies (seasons, the same icon elsewhere): update_check
        areas[r["key"]] = out
    return {"areas": areas}


def write(out: Path, data: dict[str, dict], images: dict | None = None) -> tuple[int, int]:
    """Write the text files (removing those of assets no longer extracted) and images.json when given.
    Returns (files written or changed, files removed)."""
    changed = removed = 0
    keep = set()
    for asset, d in data.items():
        path = asset_path(out, asset)
        keep.add(path)
        text = dumps(d)
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            changed += 1
    text_dir = out / TEXT
    if text_dir.exists():
        for path in sorted(text_dir.rglob("*.json")):
            if path not in keep:
                path.unlink()
                removed += 1
        for d in sorted((p for p in text_dir.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
            if not any(d.iterdir()):
                d.rmdir()
    if images is not None:
        path = out / IMAGES_FILE
        text = dumps(images)
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
            changed += 1
    return changed, removed


# --- reading and validating ------------------------------------------------------------------------------------


def load(out: Path = EXPORT_DIR) -> dict[str, dict]:
    """{asset: file data} of every text file under ``out``."""
    data = {}
    for path in sorted((out / TEXT).rglob("*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        data[d["asset"]] = d
    return data


def validate_file(path: Path, base: Path) -> list[str]:
    """Schema problems of one text file: only the allowed fields, well-formed hashes and sources, Estonian present,
    no masking placeholder, the path matching the asset, canonical order and formatting."""
    rel = path.relative_to(base).as_posix()
    try:
        raw = path.read_text(encoding="utf-8")
        d = json.loads(raw)
    except (OSError, ValueError) as e:
        return [f"{rel}: not readable JSON ({e})"]
    if not isinstance(d, dict) or list(d) != list(FILE_FIELDS):
        return [f"{rel}: top-level fields must be exactly {list(FILE_FIELDS)}"]
    errs = []
    asset = d["asset"]
    if not isinstance(asset, str) or asset_path(base, asset) != path:
        errs.append(f"{rel}: asset {asset!r} does not match the file path")
    rows, untr = d["rows"], d["untranslated"]
    if not isinstance(rows, dict) or not isinstance(untr, dict):
        return errs + [f"{rel}: rows and untranslated must be objects"]
    for key, row in rows.items():
        where = f"{rel}: {key!r}"
        if not isinstance(row, dict) or list(row) != list(ROW_FIELDS):
            errs.append(f"{where}: fields must be exactly {list(ROW_FIELDS)}")
            continue
        if not isinstance(row["et"], str):  # may be empty: a few lines deliberately show nothing
            errs.append(f"{where}: et must be a string")
        elif "<x id=" in row["et"]:
            errs.append(f"{where}: et has a masking placeholder")
        if not isinstance(row["source"], str) or not _SOURCE.match(row["source"]):
            errs.append(f"{where}: bad source {row['source']!r}")
        if not isinstance(row["en_hash"], str) or not _HASH.match(row["en_hash"]):
            errs.append(f"{where}: en_hash must be 16 hex digits")
        if key in untr:
            errs.append(f"{where}: both in rows and untranslated")
    for key, h in untr.items():
        if not isinstance(h, str) or not _HASH.match(h):
            errs.append(f"{rel}: untranslated {key!r}: must map to a 16-hex-digit hash")
    if not errs and raw != dumps(file_data(asset, rows, untr)):
        errs.append(f"{rel}: not in canonical form (key order or formatting): re-run sdvet.export_translations")
    return errs


def validate_images(path: Path) -> list[str]:
    rel = path.name
    try:
        raw = path.read_text(encoding="utf-8")
        d = json.loads(raw)
    except (OSError, ValueError) as e:
        return [f"{rel}: not readable JSON ({e})"]
    if not isinstance(d, dict) or list(d) != ["areas"] or not isinstance(d["areas"], dict):
        return [f"{rel}: must be {{\"areas\": {{...}}}}"]
    errs = []
    for area_id, a in d["areas"].items():
        where = f"{rel}: {area_id!r}"
        if not _AREA_ID.match(area_id):
            errs.append(f"{where}: id must be <asset>@x,y,w,h")
        if not isinstance(a, dict) or set(a) - set(AREA_FIELDS) or list(a) != [f for f in AREA_FIELDS if f in a]:
            errs.append(f"{where}: fields must be (in order) a subset of {list(AREA_FIELDS)}")
            continue
        if a.get("action") not in AREA_ACTIONS:
            errs.append(f"{where}: action must be one of {sorted(AREA_ACTIONS)}")
        if "et" in a and (not isinstance(a["et"], str) or not a["et"].strip()):
            errs.append(f"{where}: et must be a non-empty string")
        if "status" in a and a["status"] not in AREA_STATUSES:
            errs.append(f"{where}: status must be one of {sorted(AREA_STATUSES)}")
        if a.get("action") == "translate" and "et" not in a and a.get("status") != "in_pack":
            errs.append(f"{where}: a translated area needs et (only wordless art in the pack has none)")
        if not isinstance(a.get("source"), str) or not _SOURCE.match(a["source"]):
            errs.append(f"{where}: bad source")
        if "regions" in a and not (isinstance(a["regions"], list) and all(
                isinstance(g, str) and _AREA_ID.match(g) for g in a["regions"])):
            errs.append(f"{where}: regions must be a list of <asset>@x,y,w,h")
        if "decided" in a and not (isinstance(a["decided"], str) and _DATE.match(a["decided"])):
            errs.append(f"{where}: decided must be YYYY-MM-DD")
    canonical = {"areas": {k: d["areas"][k] for k in sorted(d["areas"], key=natural_key)}}
    if not errs and raw != dumps(canonical):
        errs.append(f"{rel}: not in canonical form: re-run sdvet.export_translations")
    return errs


def validate(out: Path = EXPORT_DIR) -> list[str]:
    """Every problem in the committed export (empty = well-formed)."""
    errs = []
    files = sorted((out / TEXT).rglob("*.json"))
    if not files:
        errs.append(f"no text files under {out / TEXT}")
    for path in files:
        errs += validate_file(path, out)
    extra = [p for p in out.rglob("*") if p.is_file() and p.parent != out / TEXT and TEXT not in p.relative_to(out).parts
             and p.name not in (IMAGES_FILE, HASHES_FILE, FINGERPRINTS_FILE, PICKS_FILE)]
    errs += [f"{p.relative_to(out).as_posix()}: unexpected file in the export" for p in extra]
    if (out / IMAGES_FILE).exists():
        errs += validate_images(out / IMAGES_FILE)
    if (out / FINGERPRINTS_FILE).exists():
        from sdvet import image_fingerprints  # noqa: PLC0415

        errs += image_fingerprints.validate(out / FINGERPRINTS_FILE)
    if (out / PICKS_FILE).exists():
        from sdvet import pick_store  # noqa: PLC0415

        errs += pick_store.validate(out / PICKS_FILE)
    return errs


# --- import ----------------------------------------------------------------------------------------------------


@dataclass
class ImportReport:
    imported: Counter = field(default_factory=Counter)  # by source
    unchanged: int = 0  # already in the database (re-import)
    stale: list[tuple[str, str, str]] = field(default_factory=list)  # (asset, key, source)
    missing: list[tuple[str, str]] = field(default_factory=list)  # exported rows the game no longer has
    new: list[tuple[str, str]] = field(default_factory=list)  # extracted rows of exported assets the export lacks
    other_assets: Counter = field(default_factory=Counter)  # extracted rows of assets the export doesn't cover

    def summary(self) -> str:
        return (f"imported {sum(self.imported.values())} ({dict(sorted(self.imported.items()))}), "
                f"already there {self.unchanged}, stale {len(self.stale)}, missing from the game {len(self.missing)}, "
                f"new in the game {len(self.new)} (plus {sum(self.other_assets.values())} rows in "
                f"{len(self.other_assets)} assets the export doesn't cover)")

    def markdown(self) -> str:
        out = ["# Translation import report", "", self.summary(), ""]
        sections = [("Stale (the English changed: imported as `import-stale` candidates, not shipped)",
                     [f"`{a}` `{k}` (was {s})" for a, k, s in self.stale]),
                    ("Missing from the game (exported, but the game has no such line)",
                     [f"`{a}` `{k}`" for a, k in self.missing]),
                    ("New in the game (in an exported asset, not in the export: translate them)",
                     [f"`{a}` `{k}`" for a, k in self.new]),
                    ("Assets the export doesn't cover (out of scope so far)",
                     [f"`{a}`: {n} rows" for a, n in sorted(self.other_assets.items())])]
        for title, lines in sections:
            out += [f"## {title}: {len(lines)}", ""] + [f"- {x}" for x in lines] + [""]
        return "\n".join(out)


def import_export(store: Store, data: dict[str, dict]) -> ImportReport:
    """Load exported rows into ``store`` (made by ``sdvet.extract``), in one transaction. Idempotent: a row whose
    candidate or deciding review already has the exported text and source is left alone. A main-engine row replaces
    that engine's candidates (as ``Store.replace_candidate``); every other row adds an ``edit`` review by its source."""
    from sdvet.db import DECISION_SQL

    db = store.db
    rep = ImportReport()
    have = {(r["asset"], r["key"]): (r["id"], r["en_hash"])
            for r in db.execute("SELECT id, asset, key, en_hash FROM strings")}
    known = set()

    def set_candidate(sid, engine, text, problems):
        old = db.execute("SELECT id, text, problems FROM candidates WHERE string_id=? AND engine=? ORDER BY id",
                         (sid, engine)).fetchall()
        if len(old) == 1 and old[0]["text"] == text and json.loads(old[0]["problems"]) == problems:
            return False
        for o in old:
            db.execute("DELETE FROM scores WHERE string_id=? AND candidate_id=?", (sid, o["id"]))
            db.execute("DELETE FROM candidates WHERE id=?", (o["id"],))
        db.execute("INSERT INTO candidates (string_id, engine, source, text, problems) VALUES (?,?,?,?,?)",
                   (sid, engine, "multi", text, json.dumps(problems)))
        return True

    with db:
        for asset, d in sorted(data.items()):
            known.update((asset, k) for k in d.get("untranslated", {}))
            for key, row in d["rows"].items():
                known.add((asset, key))
                hit = have.get((asset, key))
                if hit is None:
                    rep.missing.append((asset, key))
                    continue
                sid, en_hash = hit
                et, source = row["et"], row["source"]
                if en_hash != row["en_hash"]:
                    set_candidate(sid, STALE_ENGINE, et, [STALE_PROBLEM, f"was:{source}"])
                    rep.stale.append((asset, key, source))
                    continue
                if source == ENGINE:
                    changed = set_candidate(sid, ENGINE, et, [])
                else:
                    dec = db.execute(f"SELECT r.text, r.reviewer FROM reviews r WHERE r.string_id=? AND {DECISION_SQL}",
                                     (sid,)).fetchone()
                    changed = not (dec and dec["text"] == et and (dec["reviewer"] or "owner-review") == source)
                    if changed:
                        db.execute("INSERT INTO reviews (string_id, action, text, reviewer) VALUES (?,?,?,?)",
                                   (sid, "edit", et, source))
                        db.execute("UPDATE strings SET status='reviewed' WHERE id=?", (sid,))
                if changed:
                    rep.imported[source] += 1
                else:
                    rep.unchanged += 1
    assets = set(data)
    rep.new = sorted(k for k in have if k not in known and k[0] in assets)
    rep.other_assets = Counter(a for a, _ in have if a not in assets)
    return rep
