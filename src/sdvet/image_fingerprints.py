"""Fingerprints of the packaged images (issue #81): what the owner approved, checked on every packaging run.

    uv run python -m sdvet.image_fingerprints check   [--assets src/sdvet/pack_assets] [--content ...]
    uv run python -m sdvet.image_fingerprints approve (--all | --card CARD ... | KEY ...) --by NAME [--assets ...]
                                                      [--db ~/sdvet/work/strings.db]
    uv run python -m sdvet.image_fingerprints show    [--assets ...]
    uv run python -m sdvet.image_fingerprints import  --db ~/sdvet/work/strings.db [--repo CHECKOUT | --approved FILE ...]
                                                      [--replace] [--dry-run]

A **piece** is one packaged image area: an ``EditImage`` patch (key ``<target>@x,y,w,h``, the patch's ``ToArea``), a
region of a whole-sheet ``Load`` (the regions of the images.json cards on that sheet, cropped from the loaded sheet:
the title buttons), or the language button (key ``LanguageButton``). Its **fingerprint** is a hash of its decoded
RGBA pixels and size (``update_check.pixel_hash``), never of the PNG bytes, so re-encoding does not change it.

``tools/make_textures.py`` rebuilds every piece from its clean base and recipe and writes ``fingerprints.json`` next
to the textures (``built``): per piece its fingerprint, its card (the images.json area it belongs to), and what it
was built from: ``recipe`` (the area's recipe module and tools/image_clean_inpack.py), ``engine`` (the rendering
code and the Pillow version), ``fonts`` (the glyph and font code and the game font sheets) and ``source`` (the
pixels of the target sheet and its official language variants).

The approved fingerprints live in the master DB (table ``image_fingerprints``, issue #83): the Images tab
(``sdvet.review.images``) stores them there when the owner approves or picks an image, and never writes a file in the
repo. ``sdvet.export_translations`` writes them to ``data/translations/image-fingerprints.json`` (``approved``) with the
text, and the coordinator commits that file, like the text export. ``import`` loads a file into the DB (once, and for a
copy holding approvals made before #83; keys the DB already has are kept unless ``--replace``). Without
``--approved`` it reads a checkout (``--repo``, default this one): the committed file (``git show HEAD:``) merged
with the working-tree file, which may hold uncommitted Images-tab approvals; the newer approval of a key wins. ``approve`` here writes
the DB with ``--db``, else the file (a machine without the DB). Packaging
(make_textures, ``sdvet.build``, ``sdvet.release``) compares every built piece with its approved fingerprint
(``compare``): a match ships; a difference fails the run with the pieces listed and the likely cause (``causes``:
the recipe, the fonts, the game art (cross-checked with ``source-hashes.json``), the rendering code, or nothing
known); a piece with no approved fingerprint is new. ``--allow-changed`` (make_textures) / ``--allow-changed-images``
(``sdvet.build``) build anyway, for local testing only; a release never does.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sdvet import paths, translations

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
FILE = translations.FINGERPRINTS_FILE
APPROVED = translations.EXPORT_DIR / FILE
BUILT = "fingerprints.json"  # next to textures.json in pack_assets
VERSION = 1
LANGUAGE_BUTTON = "LanguageButton"
FIELDS = ("card", "file", "fingerprint", "recipe", "engine", "fonts", "source")
ENGINE_FILES = ("image_text.py", "image_clean.py", "make_textures.py", "glyph_build.py")
FONT_FILES = ("game_fonts.py", "make_glyphs.py")
AREA_MODULES = ("image_areas_b", "image_areas_c", "image_areas_d", "image_areas_e")  # else image_areas


def _h(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def pixel_hash(img) -> str:
    from sdvet.update_check import pixel_hash as ph

    return ph(img)


def piece_key(target: str | None, area) -> str:
    if target is None:
        return LANGUAGE_BUTTON
    return f"{target}@{','.join(str(int(v)) for v in area)}"


def parse_key(key: str) -> tuple[str, tuple[int, int, int, int]] | None:
    if "@" not in key:
        return None
    asset, _, rect = key.rpartition("@")
    x, y, w, h = (int(v) for v in rect.split(","))
    return asset, (x, y, x + w, y + h)


def _overlap(a, b) -> bool:
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


# --- cards ----------------------------------------------------------------------------------------------------


def card_regions(images: dict | None = None) -> dict[str, list[str]]:
    """{card id: its regions} from data/translations/images.json (the id and its ``regions``)."""
    if images is None:
        p = translations.EXPORT_DIR / translations.IMAGES_FILE
        images = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"areas": {}}
    return {cid: [cid, *((e or {}).get("regions") or [])] for cid, e in images.get("areas", {}).items()}


def card_of(key: str, cards: dict[str, list[str]]) -> str | None:
    """The card whose regions a piece overlaps most (None: no card, e.g. the language button)."""
    pk = parse_key(key)
    if pk is None:
        return None
    asset, rect = pk
    best, area = None, 0
    for cid, regs in cards.items():
        for g in regs:
            gk = parse_key(g)
            if gk and gk[0] == asset and _overlap(gk[1], rect):
                ov = ((min(gk[1][2], rect[2]) - max(gk[1][0], rect[0]))
                      * (min(gk[1][3], rect[3]) - max(gk[1][1], rect[1])))
                if ov > area:
                    best, area = cid, ov
    return best


# --- what a piece was built from -------------------------------------------------------------------------------


def _files_hash(names, extra: bytes = b"") -> str:
    h = hashlib.sha256(extra)
    for n in names:
        p = TOOLS / n
        h.update(n.encode() + b"\0" + (p.read_bytes() if p.exists() else b"") + b"\0")
    return h.hexdigest()[:16]


def engine_version() -> str:
    try:
        import PIL
        pil = PIL.__version__
    except ImportError:  # pragma: no cover - make_textures needs Pillow anyway
        pil = "none"
    return _files_hash(ENGINE_FILES, f"pillow {pil}\0".encode())


def fonts_version(content: Path | None) -> str:
    from sdvet.update_check import FONT_IMAGES

    extra = b""
    if content is not None:
        from PIL import Image
        for f in FONT_IMAGES:
            p = content / f"{f}.png"
            if p.exists():
                extra += f"{f}={pixel_hash(Image.open(p))}\0".encode()
    return _files_hash(FONT_FILES, extra)


def recipe_module(file: str) -> str:
    """The tool module holding the recipe of a packaged file (``Text_<id>.png``: the area's module; ``Pick_*.png``:
    tools/image_picks.py; the title buttons, language button and variant copies: make_textures)."""
    if file.startswith("Pick_"):
        return "image_picks"
    if not file.startswith("Text_"):
        return "make_textures"
    area_id = file[len("Text_"):-len(".png")]
    _tools()
    import importlib
    for m in AREA_MODULES:
        mod = importlib.import_module(m)
        if any(getattr(a, "id", None) == area_id for a in getattr(mod, "AREAS", [])):
            return m
    return "image_areas"


def recipe_version(file: str) -> str:
    mod = recipe_module(file)
    if mod == "image_picks":  # the picked E2 recipe, drawn on the clean bases of tools/image_clean*.py
        return _files_hash(("image_picks.py", *pick_recipe_files(file)), f"{file}\0".encode())
    return _files_hash((f"{mod}.py", "image_clean_inpack.py"), f"{file}\0".encode())


def pick_recipe_files(file: str) -> tuple[str, ...]:
    """The tool files a picked E2 render (``Pick_*.png``) is built from besides tools/image_picks.py: its E2 group
    module and the clean-base modules."""
    _tools()
    import image_picks

    group = next((image_picks.group_of(p["pick"]) for p in image_picks.pieces() if p["file"] == file), None)
    return (*((f"{group}.py",) if group else ()), *sorted(p.name for p in TOOLS.glob("image_clean_*.py")))


def source_version(content: Path | None, target: str | None, cache: dict | None = None) -> str:
    """Hash of the pixels of the sheet a piece is drawn on and its official language variants."""
    if content is None:
        return ""
    from PIL import Image

    from sdvet.update_check import _variants
    asset = target or "LooseSprites/LanguageButtons"
    cache = {} if cache is None else cache
    if asset not in cache:
        parts = []
        for v in _variants(content, asset):
            parts.append(f"{v}={pixel_hash(Image.open(content / f'{v}.png'))}")
        cache[asset] = _h("\n".join(parts).encode())
    return cache[asset]


def _tools() -> None:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))


# --- building ---------------------------------------------------------------------------------------------------


def pieces(textures: list[dict], assets: Path, cards: dict[str, list[str]] | None = None) -> dict[str, dict]:
    """{key: {"file", "target", "area": [x, y, w, h], "fingerprint", "card"}} of the packaged textures in
    ``assets`` (textures.json entries)."""
    from PIL import Image

    cards = card_regions() if cards is None else cards
    out: dict[str, dict] = {}
    for t in textures:
        img = Image.open(assets / t["file"]).convert("RGBA")
        if t.get("action") == "EditImage" or t.get("target") is None:
            key = piece_key(t.get("target"), t.get("area") or [0, 0, *img.size])
            out[key] = {"file": t["file"], "target": t.get("target"), "area": t.get("area") or [0, 0, *img.size],
                        "fingerprint": pixel_hash(img)}
            continue
        regs = sorted({g for gs in cards.values() for g in gs if g.startswith(t["target"] + "@")},
                      key=translations.natural_key)
        for g in regs:  # a whole-sheet load: the card regions on it
            _, (x0, y0, x1, y1) = parse_key(g)
            out[g] = {"file": t["file"], "target": t["target"], "area": [x0, y0, x1 - x0, y1 - y0],
                      "fingerprint": pixel_hash(img.crop((x0, y0, x1, y1)))}
    for k, p in out.items():
        p["card"] = card_of(k, cards)
    return out


def built_records(textures: list[dict], assets: Path, content: Path | None,
                  cards: dict[str, list[str]] | None = None) -> dict[str, dict]:
    """Every piece with its fingerprint and what it was built from (the ``built`` file's ``areas``)."""
    engine, fonts, cache = engine_version(), fonts_version(content), {}
    out = {}
    for k, p in pieces(textures, assets, cards).items():
        out[k] = {"card": p["card"], "file": p["file"], "fingerprint": p["fingerprint"],
                  "recipe": recipe_version(p["file"]), "engine": engine, "fonts": fonts,
                  "source": source_version(content, p["target"], cache)}
    return out


# --- files ------------------------------------------------------------------------------------------------------


def load(path: Path = APPROVED) -> dict[str, dict]:
    """The ``areas`` of a fingerprint file (approved or built); {} when there is none."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d.get("areas", {}) if isinstance(d, dict) else {}


def dumps(areas: dict[str, dict]) -> str:
    return translations.dumps({"version": VERSION, "areas": {
        k: {f: areas[k][f] for f in (*FIELDS, "approved", "by") if f in areas[k]}
        for k in sorted(areas, key=translations.natural_key)}})


def save(areas: dict[str, dict], path: Path = APPROVED) -> bool:
    text = dumps(areas)
    path = Path(path)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return True


# --- the database (the source of truth, issue #83) --------------------------------------------------------------

DB_COLUMNS = ("card", "file", "fingerprint", "recipe", "engine", "fonts", "source", "approved", "approved_by")


def db_has_table(db) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='image_fingerprints'").fetchone() \
        is not None


def db_load(db) -> dict[str, dict]:
    """The approved fingerprints in the DB, in the file's record format (``by`` for ``approved_by``); {} when the
    table is missing or empty."""
    if not db_has_table(db):
        return {}
    out = {}
    for r in db.execute(f"SELECT key, {', '.join(DB_COLUMNS)} FROM image_fingerprints"):
        rec = {}
        for i, c in enumerate(DB_COLUMNS):
            v = r[i + 1]
            if c == "card" or v is not None:  # card null = the language button, kept as in the file
                rec["by" if c == "approved_by" else c] = v
        out[r[0]] = rec
    return out


def db_store(db, areas: dict[str, dict], keys=None) -> int:
    """Upsert the records of ``keys`` (default: all of ``areas``) into the DB; returns how many were written."""
    keys = list(areas) if keys is None else list(keys)
    with db:
        for k in keys:
            a = areas[k]
            vals = [a.get("by") if c == "approved_by" else a.get(c) for c in DB_COLUMNS]
            db.execute(f"INSERT INTO image_fingerprints (key, {', '.join(DB_COLUMNS)}) VALUES "
                       f"(?{', ?' * len(DB_COLUMNS)}) ON CONFLICT(key) DO UPDATE SET "
                       + ", ".join(f"{c}=excluded.{c}" for c in DB_COLUMNS), (k, *vals))
    return len(keys)


def merge(*sources: dict[str, dict]) -> dict[str, dict]:
    """Approved-fingerprint records from several files merged per key: the newest ``approved`` date wins, a tie goes
    to the later source (list the committed file first and a working-tree copy with newer approvals after it)."""
    out: dict[str, dict] = {}
    for src in sources:
        for k, rec in src.items():
            if k not in out or str(rec.get("approved") or "") >= str(out[k].get("approved") or ""):
                out[k] = rec
    return out


def git_file(repo: Path, rev: str = "HEAD", rel: str | None = None) -> dict[str, dict]:
    """The ``areas`` of the approved-fingerprints file as committed at ``rev`` in ``repo`` ({} when not there)."""
    import subprocess

    rel = rel or f"data/translations/{FILE}"
    r = subprocess.run(["git", "-C", str(repo), "show", f"{rev}:{rel}"], capture_output=True, text=True, check=False)
    if r.returncode != 0:
        return {}
    try:
        d = json.loads(r.stdout)
    except ValueError:
        return {}
    return d.get("areas", {}) if isinstance(d, dict) else {}


def import_json(db, path: Path | dict = APPROVED, replace: bool = False) -> dict[str, int]:
    """Load approved fingerprints (a file, or records already merged with ``merge``) into the DB. A key already in
    the DB keeps the DB's record unless ``replace``; idempotent. Returns counts."""
    areas = path if isinstance(path, dict) else load(path)
    have = db_load(db)
    add = [k for k in areas if k not in have]
    rep = [k for k in areas if k in have and replace and have[k] != areas[k]]
    db_store(db, areas, add + rep)
    return {"in_file": len(areas), "added": len(add), "replaced": len(rep),
            "kept": len([k for k in areas if k in have]) - len(rep)}


def export_json(db, path: Path = APPROVED) -> bool | None:
    """Write the DB's approved fingerprints to ``path`` (canonical form); None when the DB has none (the file is
    left as it is), else whether the file changed."""
    areas = db_load(db)
    if not areas:
        return None
    return save(areas, path)


def validate(path: Path) -> list[str]:
    """Problems in a committed fingerprint file (format and canonical form)."""
    import re
    rel = path.name
    try:
        raw = path.read_text(encoding="utf-8")
        d = json.loads(raw)
    except (OSError, ValueError) as e:
        return [f"{rel}: {e}"]
    errs = []
    if not isinstance(d, dict) or d.get("version") != VERSION or not isinstance(d.get("areas"), dict):
        return [f"{rel}: expected {{\"version\": {VERSION}, \"areas\": {{...}}}}"]
    hx = re.compile(r"^[0-9a-f]{16}$")
    for k, a in d["areas"].items():
        if not isinstance(a, dict) or not isinstance(a.get("fingerprint"), str) or not hx.match(a["fingerprint"]):
            errs.append(f"{rel}: {k}: bad fingerprint")
        elif set(a) - {*FIELDS, "approved", "by"}:
            errs.append(f"{rel}: {k}: unknown fields {sorted(set(a) - {*FIELDS, 'approved', 'by'})}")
    if not errs and raw != dumps(d["areas"]):
        errs.append(f"{rel}: not in canonical form (written by sdvet.image_fingerprints)")
    return errs


def approve(approved: dict[str, dict], built: dict[str, dict], keys, by: str, day: str | None = None) -> list[str]:
    """Copy the built records of ``keys`` into ``approved`` (in place) with the date and who approved; returns the
    keys whose approved fingerprint changed."""
    day = day or date.today().isoformat()
    changed = []
    for k in keys:
        rec = {f: built[k][f] for f in FIELDS if f in built[k]}
        old = approved.get(k)
        if old is None or old.get("fingerprint") != rec["fingerprint"]:
            changed.append(k)
            approved[k] = {**rec, "approved": day, "by": by}
    return changed


def approve_fingerprint(approved: dict[str, dict], key: str, fingerprint: str, by: str, card: str | None = None,
                        day: str | None = None, **built_from) -> bool:
    """Record one approved fingerprint (an E2 render picked in the Images tab before it ships)."""
    old = approved.get(key)
    if old and old.get("fingerprint") == fingerprint:
        return False
    approved[key] = {"card": card, "fingerprint": fingerprint, **{k: v for k, v in built_from.items() if k in FIELDS},
                     "approved": day or date.today().isoformat(), "by": by}
    return True


# --- comparing --------------------------------------------------------------------------------------------------


@dataclass
class Mismatch:
    key: str
    card: str | None
    built: str
    approved: str | None
    causes: list[str] = field(default_factory=list)

    def line(self) -> str:
        what = "new (no approved fingerprint)" if self.approved is None else f"{self.approved} -> {self.built}"
        return f"{self.key}{f' (card {self.card})' if self.card and self.card != self.key else ''}: {what}: " \
               + "; ".join(self.causes)


def source_hash_changes(key: str, content: Path | None, committed: dict | None = None) -> list[str]:
    """The entries of the committed source-hashes.json for a piece's sheet (and its variants and area) that differ
    in ``content``: what changed in the game art."""
    if content is None:
        return []
    from PIL import Image

    from sdvet.update_check import HASHES_FILE, _variants
    if committed is None:
        p = translations.EXPORT_DIR / HASHES_FILE
        committed = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    pk = parse_key(key)
    asset = pk[0] if pk else "LooseSprites/LanguageButtons"
    out = []
    imgs = committed.get("images", {})
    for v in sorted({*_variants(content, asset), *(k for k in imgs if k == asset or k.startswith(asset + "."))}):
        old = imgs.get(v)
        path = content / f"{v}.png"
        if not path.exists():
            out.append(f"{v} is gone")
            continue
        img = Image.open(path)
        new = {"size": [img.width, img.height], "hash": pixel_hash(img)}
        if old is None:
            out.append(f"{v} is new")
        elif old != new:
            out.append(f"{v} {'size' if old.get('size') != new['size'] else 'pixels'} changed")
    if pk and key in committed.get("areas", {}):
        x0, y0, x1, y1 = pk[1]
        p = content / f"{asset}.png"
        if p.exists():
            h = pixel_hash(Image.open(p).convert("RGBA").crop((x0, y0, x1, y1)))
            if committed["areas"][key] != h:
                out.insert(0, f"the English pixels under {key} changed")
    return out


def causes(built: dict, approved: dict | None, content: Path | None = None, committed: dict | None = None) -> list[str]:
    """Why a piece's pixels differ from the approved ones, most likely first."""
    if approved is None:
        return ["not approved yet: a new image area"]
    out = []
    if approved.get("recipe") and built.get("recipe") and approved["recipe"] != built["recipe"]:
        out.append("recipe change (tools/" + (recipe_module(built.get("file", "")) + ".py" if built.get("file")
                                               else "image_areas*.py") + " or tools/image_clean_inpack.py)")
    if approved.get("fonts") and built.get("fonts") and approved["fonts"] != built["fonts"]:
        out.append("font change (the glyph/font tools or the game's font sheets)")
    art = source_hash_changes(built.get("key", ""), content, committed) if built.get("key") else []
    if (approved.get("source") and built.get("source") and approved["source"] != built["source"]) or art:
        out.append("new game art" + (f" (source-hashes.json: {', '.join(art[:4])})" if art else
                                     " (the sheet or its variants differ from when it was approved)"))
    if approved.get("engine") and built.get("engine") and approved["engine"] != built["engine"]:
        out.append("rendering code change (tools/image_text.py, image_clean.py, make_textures.py, glyph_build.py "
                   "or Pillow)")
    return out or ["unknown: the same recipe, fonts and art gave other pixels (look at the render)"]


def compare(built: dict[str, dict], approved: dict[str, dict], content: Path | None = None) -> list[Mismatch]:
    """Every built piece whose fingerprint is not the approved one (or that has none)."""
    committed = None
    if content is not None:
        from sdvet.update_check import HASHES_FILE
        p = translations.EXPORT_DIR / HASHES_FILE
        committed = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    out = []
    for k in sorted(built, key=translations.natural_key):
        b, a = built[k], approved.get(k)
        if a is not None and a.get("fingerprint") == b["fingerprint"]:
            continue
        out.append(Mismatch(k, b.get("card"), b["fingerprint"], a and a.get("fingerprint"),
                            causes({**b, "key": k}, a, content, committed)))
    return out


def report(mismatches: list[Mismatch]) -> str:
    lines = [f"{len(mismatches)} packaged image area(s) differ from their approved fingerprint "
             "(they need review in the Images tab: approve or pick them again):"]
    lines += ["  " + m.line() for m in mismatches]
    return "\n".join(lines)


# --- built file -------------------------------------------------------------------------------------------------


def write_built(assets: Path, records: dict[str, dict], mismatches: list[Mismatch]) -> Path:
    path = assets / BUILT
    bad = {m.key: m for m in mismatches}
    data = {"version": VERSION, "areas": {
        k: {**records[k], **({"status": "changed", "approved_fingerprint": bad[k].approved, "causes": bad[k].causes}
                             if k in bad else {"status": "approved"})}
        for k in sorted(records, key=translations.natural_key)}}
    path.write_text(translations.dumps(data), encoding="utf-8")
    return path


def verify_assets(assets: Path, approved: dict[str, dict] | None = None) -> list[Mismatch]:
    """Fingerprints of the textures in ``assets`` against the approved ones, from the PNGs themselves (a file
    copied by hand or left from an older run is caught too)."""
    textures = json.loads((assets / "textures.json").read_text(encoding="utf-8"))
    approved = load() if approved is None else approved
    built = load(assets / BUILT)
    now = pieces(textures, assets)
    for k, p in now.items():  # what it was built from, when make_textures recorded it for these very pixels
        if built.get(k, {}).get("fingerprint") == p["fingerprint"]:
            p.update({f: built[k][f] for f in ("recipe", "engine", "fonts", "source") if f in built[k]})
    return compare(now, approved)


def main(argv: list[str] | None = None) -> None:
    from sdvet.build import PACK_ASSETS

    ap = argparse.ArgumentParser(prog="python -m sdvet.image_fingerprints")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "approve", "show", "import"):
        p = sub.add_parser(name)
        p.add_argument("--assets", type=Path, default=PACK_ASSETS, help="textures made by tools/make_textures.py")
        p.add_argument("--approved", type=Path, nargs="*" if name == "import" else None,
                       default=None if name == "import" else APPROVED)
        if name in ("approve", "import"):
            p.add_argument("--db", type=Path, required=name == "import",
                           help="master DB (table image_fingerprints); approve: write here instead of --approved")
        if name == "import":
            p.add_argument("--replace", action="store_true", help="the file wins over the DB for keys in both")
            p.add_argument("--repo", type=Path, default=ROOT,
                           help="checkout whose committed and working-tree files are merged (default: this one)")
            p.add_argument("--dry-run", action="store_true", help="only print what would be imported")
        if name == "approve":
            p.add_argument("keys", nargs="*", help="piece keys (<target>@x,y,w,h or LanguageButton)")
            p.add_argument("--card", action="append", default=[], help="every piece of this images.json card")
            p.add_argument("--all", action="store_true", help="every built piece (seeding)")
            p.add_argument("--by", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "import":
        from sdvet.db import Store

        if a.approved:
            missing = [p for p in a.approved if not p.is_file()]
            if missing:
                raise SystemExit(f"error: no {missing}")
            parts = [(str(p), load(p)) for p in a.approved]
        else:
            repo = a.repo.expanduser().resolve()
            parts = [(f"{repo} HEAD", git_file(repo)), (f"{repo} working tree", load(repo / "data" / "translations" / FILE))]
        for name, recs in parts:
            print(f"{name}: {len(recs)} fingerprints")
        merged = merge(*(recs for _, recs in parts))
        if not merged:
            raise SystemExit("error: nothing to import")
        if a.dry_run:
            from sdvet.db import Store

            have = db_load(Store(a.db.expanduser(), readonly=True).db) if a.db.expanduser().is_file() else {}
            print(f"dry run: {len(merged)} merged; {len([k for k in merged if k not in have])} not in {a.db} yet")
            return
        res = import_json(Store(a.db.expanduser()).db, merged, a.replace)
        print(f"{res['in_file']} merged fingerprints: added {res['added']}, replaced {res['replaced']}, "
              f"kept the DB's {res['kept']} (in {a.db})")
        return
    built = load(a.assets / BUILT)
    if not built:
        raise SystemExit(f"error: no {a.assets / BUILT}: run tools/make_textures.py first")
    store = None
    if getattr(a, "db", None):
        from sdvet.db import Store

        store = Store(a.db.expanduser())
    approved = db_load(store.db) if store else load(a.approved)
    if a.cmd == "show":
        for k, r in built.items():
            print(f"{r.get('status', '?'):<9}{k}  {r['fingerprint']}  card={r.get('card')}")
        return
    if a.cmd == "check":
        mm = verify_assets(a.assets, approved)
        if mm:
            print(report(mm))
            raise SystemExit(1)
        print(f"{len(built)} packaged image areas match their approved fingerprints")
        return
    keys = list(built) if a.all else [*a.keys, *(k for k, r in built.items() if r.get("card") in a.card)]
    unknown = [k for k in keys if k not in built]
    if unknown:
        raise SystemExit(f"error: not built: {unknown}")
    changed = approve(approved, built, keys, a.by)
    if store:
        db_store(store.db, approved, changed)
    else:
        save(approved, a.approved)
    print(f"approved {len(keys)} pieces ({len(changed)} changed) in {a.db or a.approved}"
          + (" (run sdvet.export_translations to write the file)" if store else ""))


if __name__ == "__main__":
    main()
