"""Images tab of the review tool (issue #73, part of #8): one card per text-bearing image area, its status in the
pack, every render made for it, and the owner's feedback, stored in the master DB.

    uv run python -m sdvet.review.images export --open [--db ~/sdvet/work/strings.db | --url http://HOST:8770]
    uv run python -m sdvet.review.images status          [--db ... | --url ...]   # counts per status
    uv run python -m sdvet.review.images resolve ID --by AGENT [--note "done in #NN"] [--db ... | --url ...]
    uv run python -m sdvet.review.images reply AREA "text" --by AGENT [--db ... | --url ...]
    uv run python -m sdvet.review.images import-decisions --images ~/sdvet/images --db ...
    uv run python -m sdvet.review.images decisions-json --images ~/sdvet/images --db ...
    uv run python -m sdvet.review.images backfill-fingerprints --db ... [--content DIR] [--dry-run]
    uv run python -m sdvet.review.images resolve-picks --db ... [--old-pages DIR] [--dry-run]
    uv run python -m sdvet.review.images sync-picks --db ... [--refresh] [--dry-run]
    uv run python -m sdvet.review.images import-e2-approvals --db ... [--content DIR] [--dry-run]

Cards. Every row of ``tools/image_sheet.build_rows`` (inventory regions with identical transcriptions: the same
sign on the four seasonal sheets, the same panel for each controller) that is not decorative is one card; its id
is the inventory id of its first region (``Asset/Name@x,y,w,h``, the key decisions.json and the phase E reports
use). Every render on the phase pages (``<previews>/<page>/index.html``) of any of the card's regions joins it, so
alternative bases and option renders are side by side.

Layout (issue: owner review of #75). Families → cards → source areas. ``assign_families`` puts cards that are
variants of one thing together (the label without its qualifiers: coin icons, weekday names, hint panels; or the
same place on the seasonal sheets). A card is one decision. ``source_areas`` gives each of its regions in reading
order: ``original`` → ``clean`` (the clean page's base, else ``<images>/clean/<region>.png`` from
tools/image_clean.py; ``clean_missing`` when no region has one) → ``alternatives`` (every Estonian render, each
pickable) with ``active``: what is in the pack (the patch PNG; for a whole-sheet load such as TitleButtons.png,
the region cut from the sheet with ``crop``/``sheet``; without a built pack, the newest shipped render), else
what the owner picked. The page shows only the clean base and the active image until the card is expanded;
"Pick" is an ``approve`` with a ``choice``, so it is stored in the DB and written to decisions.json. Options of an
older round, and the unpicked options of a card that is already settled, are ``superseded`` (``mark_superseded``):
hidden unless "Include old rounds" is on, and archived by ``sdvet.images_prune``. The older pages keep listing an
archived file, so every page image is checked on disk (``PageFiles``): a missing one has no ``src`` (the API never
links it) and is shown as "archived". A pick stores a fingerprint for every piece its card covers
(``pick_fingerprints``); ``backfill-fingerprints`` does it for the open picks made before. A pick of an E2 render
ships: every save keeps the table ``image_picks`` (``sync_picks``, ``sdvet.pick_store``) to the cards whose newest
decision is such a pick, resolved to the E2 recipe option of each source area (``pick_sources``); the export writes it
to data/translations/image-picks.json, which tools/image_picks.py builds. ``import-e2-approvals`` turns the old E2
report's approvals (``Review.approved``, "approved on E2") into such picks (reviewer ``e2-report-import``).

Pages. The phase pages are looked for in ``--pages``, else ``$SDVET_IMAGE_PAGES`` (folders separated by ``:``),
else ``<images>/previews`` and ``~/sdvet/work/export/images/previews``; a page found in several folders is read from
the newest ``index.html``. ``sdvet.images_sync`` and this module's CLI use the same defaults as the server.
Cards the owner restarted (``tools/image_superseded.py``): every option on the pages listed there
(``SUPERSEDED_PAGES``) is superseded like an older round's (hidden unless "Include old rounds" is on, archived by
``sdvet.images_prune``), those pages never count as the card's current round, and the card is flagged.

Pages. A page's areas are read from ``manifest.json`` next to its ``index.html`` when there is one, else parsed
from the HTML (``<div class=area>`` blocks with ``<figure><img><figcaption>``). Manifest format (version 1)::

    {"version": 1, "page": "E2", "areas": [
      {"anchor": "r-Maps/fall_town@279,249,39,68", "regions": ["Maps/fall_town@279,249,39,68"],
       "boxes": [], "title": "...", "status": "fits", "classes": ["st-fits"],
       "images": [{"file": "g05a00.en.png", "role": "en", "label": "English", "fits": null},
                  {"file": "g05a00.c0.png", "role": "candidate", "label": "<the option text>", "fits": true}]}]}

``role`` is en | clean | candidate | official | shipped | before | diff; ``boxes`` are ``[asset, x0, y0, x1, y1]``
for areas named without a region id; ``file`` is relative to the page. A manifest older than its ``index.html`` is
ignored. ``tools/image_manifest.py`` writes the file for any page (from its HTML); a page writer can instead write
it directly in this format.

Status (``derive_status``), from the real sources, in this order:

1. ``in_pack``: a patch the build ships covers one of the card's regions, or the transcription says ``done``.
   The patches are always worked out from the recipes in git (``tools/image_areas.py``,
   ``make_textures.VARIANT_PATCHES`` and the picked E2 renders of ``tools/image_picks.py``: what
   ``tools/make_textures.py`` writes), never from the generated
   ``pack_assets/textures.json``, which exists on some machines only and can be older than the recipes, so every
   machine derives the same status (issue #76). A textures.json that differs from the recipes is reported in the
   notes ("stale: run tools/make_textures.py"). Whole-sheet loads (the title buttons) cover no particular area:
   their areas are ``done`` in the transcriptions, and the rest of the sheet (the logo) stays as drawn;
2. ``keep``: the newest decision is "keep English", or the area is a brand / marked keep;
3. ``deferred``: the newest decision is "defer", or the E2 report defers it;
4. ``approved``: the newest decision approves a candidate or a text that fits (not shipped yet);
5. ``wip``: candidates wait for a pick, the decided text does not fit (image_areas_e ``DECIDED_NOT_FITTING``, E2
   "owner"/"shorter"), the decision is pending, or a change request is open;
6. ``todo``: nothing yet.

Feedback (table ``image_feedback``, ``sdvet.db``). Actions: approve (a candidate, or a text), changes (a comment),
keep, defer, comment; agents add ``reply`` rows and close items with ``resolve``. A new decision (approve, keep,
defer) closes the area's earlier open decisions ("superseded"). Open feedback is every unresolved row except
replies; ``export --open`` lists it per area as JSON for the image agents.

Decisions. The DB is the source of truth. ``decisions.json`` (read by tools/image_sheet.py, image_candidates.py,
image_e2.py) stays a file those tools read: ``import_decisions`` copies its entries into the DB (idempotent; the
server does it at start, so hand edits are not lost) and ``write_decisions`` writes it back from the DB after every
approve or keep in the tool (keys and fields as before; entries are never dropped; a dated backup first).
"""

from __future__ import annotations

import argparse
import ast
import html.parser
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "tools"
DEFAULT_IMAGES = (Path("~/sdvet/images"), Path("~/sdvet/work/images"))
PAGES_ENV = "SDVET_IMAGE_PAGES"
DEFAULT_PAGES = (Path("~/sdvet/work/export/images/previews"),)  # besides <images>/previews
REVIEWER = "owner-review"
IMPORTED = "decisions.json"
STATUSES = ("in_pack", "approved", "wip", "deferred", "keep", "todo")
STATUS_TEXT = {"in_pack": "in pack", "approved": "approved, not shipped", "wip": "WIP / needs owner",
               "deferred": "deferred", "keep": "keep English", "todo": "not started"}
ACTIONS = ("approve", "changes", "keep", "defer", "comment")  # what the page may post
DECISIONS = ("approve", "keep", "defer", "pending")
# page precedence for "the current candidates": newest page first
PAGE_ORDER = ("E2", "E", "clean", "D", "C", "B", "phase-a")
SKIP_KINDS = ("decorative",)
REGION_RE = re.compile(r"((?:[A-Za-z0-9_]+/)+[A-Za-z0-9_.\-]+)@(\d+),(\d+),(\d+),(\d+)")
BOX_RE = re.compile(r"((?:[A-Za-z0-9_]+/)+[A-Za-z0-9_.\-]+) \[(\d+), (\d+), (\d+), (\d+)\]")
LANG_FILE = re.compile(r"\.([a-z]{2}-[A-Z]{2}|international)\.png$")
Rect = tuple[int, int, int, int]  # x0, y0, x1, y1


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def parse_region(rid: str) -> tuple[str, Rect] | None:
    m = REGION_RE.fullmatch(rid)
    if not m:
        return None
    x, y, w, h = (int(v) for v in m.groups()[1:])
    return m[1], (x, y, x + w, y + h)


def overlap(a: Rect, b: Rect) -> int:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0


def _load_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# --- phase pages ---------------------------------------------------------------------------------------------


class _PageParser(html.parser.HTMLParser):
    """The ``<div class=area>`` blocks of a phase page: id, text, span classes and figures."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.areas: list[dict] = []
        self.cur: dict | None = None
        self.depth = 0
        self.h2 = ""
        self.fig: dict | None = None
        self.cap = False
        self.bold: list[str] | None = None  # text of the current <b>

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag in ("h2", "h3", "section") and a.get("id") and self.cur is None:
            self.h2 = a["id"]
        if self.cur is not None:
            self.cur["text"].append(" ")
        if self.cur is None:
            if tag == "div" and "area" in cls:
                self.cur = {"anchor": a.get("id") or "", "section": self.h2, "text": [], "classes": [],
                            "bolds": [], "figures": []}
                self.depth = 1
            return
        if tag == "div":
            self.depth += 1
        if cls and tag == "span":
            self.cur["classes"].extend(cls)
            if self.fig is not None and self.cap:
                self.fig["classes"].extend(cls)
        if tag == "figure":
            self.fig = {"file": "", "caption": [], "bold": "", "classes": []}
        elif tag == "img" and self.fig is not None:
            self.fig["file"] = a.get("src") or ""
        elif tag == "figcaption":
            self.cap = True
        elif tag == "br" and self.fig is not None and self.cap:
            self.fig["caption"].append("\n")
        elif tag == "b":
            self.bold = []

    def handle_endtag(self, tag):
        if self.cur is None:
            return
        self.cur["text"].append(" ")
        if tag == "b" and self.bold is not None:
            text = "".join(self.bold).strip()
            if self.fig is not None and self.cap:
                self.fig["bold"] = self.fig["bold"] or text
            else:
                self.cur["bolds"].append(text)
            self.bold = None
        elif tag == "figcaption":
            self.cap = False
        elif tag == "figure" and self.fig is not None:
            self.cur["figures"].append(self.fig)
            self.fig = None
        elif tag == "div":
            self.depth -= 1
            if self.depth == 0:
                self.areas.append(self.cur)
                self.cur = None

    def handle_data(self, data):
        if self.cur is None:
            return
        self.cur["text"].append(data)
        if self.bold is not None:
            self.bold.append(data)
        if self.fig is not None and self.cap:
            self.fig["caption"].append(data)


def image_role(file: str, caption: str) -> str:
    c = caption.strip().lower()
    if file.endswith(".diff.png") or c.startswith("changed"):
        return "diff"
    if file.endswith(".clean.png") or c.startswith("clean base") or c.startswith("english cleared"):
        return "clean"
    if file.endswith(".en.png") or c.startswith("english"):
        return "en"
    if c.startswith("official") or LANG_FILE.search(file):
        return "official"
    if file.endswith(".before.png") or c.startswith("before"):
        return "before"
    if file.endswith((".et.png", ".after.png")) or "shipped" in c or c.startswith("after"):
        return "shipped"
    return "candidate"


def parse_page(text: str, page: str = "") -> dict:
    """A page manifest (see the module doc) parsed from a phase page's HTML."""
    p = _PageParser()
    p.feed(text)
    areas = []
    for a in p.areas:
        body = "".join(a["text"])
        regions = list(dict.fromkeys(m[0] for m in REGION_RE.finditer(body)))
        boxes = [[m[1], *(int(v) for v in m.groups()[1:])] for m in BOX_RE.finditer(body)]
        status = next((c[3:] for c in a["classes"] if c.startswith("st-") and c != "st-revised"), "")
        images = []
        for f in a["figures"]:
            if not f["file"]:
                continue
            cap = "".join(f["caption"]).strip()
            role = image_role(f["file"], cap)
            label = f["bold"] or re.split(r"\n| \(| — ", cap)[0].strip()
            low = cap.lower()
            fits = (False if ("does not fit" in low or "doesn't fit" in low) else
                    True if "ok" in f["classes"] or re.search(r"(^|\W)fits(\W|$)", low) else None)
            images.append({"file": f["file"], "role": role, "label": label, "caption": cap, "fits": fits})
        areas.append({"anchor": a["anchor"] or a["section"], "regions": regions, "boxes": boxes,
                      "title": a["bolds"][0] if a["bolds"] else "", "status": status,
                      "classes": sorted(set(a["classes"])), "images": images})
    return {"version": 1, "page": page, "areas": areas}


def find_pages(roots: list[Path]) -> dict[str, Path]:
    """Phase pages: ``<root>/<name>/index.html`` and ``<root>/<name>.html`` (its PNGs in ``<root>/<name>/``). A page
    found under several roots is taken from the newest file (an old copy of the previews must not hide a new one)."""
    pages: dict[str, Path] = {}
    for root in roots:
        if not root.is_dir():
            continue
        for d in sorted(root.iterdir()):
            if d.is_dir() and (d / "index.html").exists():
                name, path = d.name, d / "index.html"
            elif d.suffix == ".html" and d.stem != "index":
                name, path = d.stem, d
            else:
                continue
            if name not in pages or path.stat().st_mtime > pages[name].stat().st_mtime:
                pages[name] = path
    return pages


def default_page_roots(images: Path | None) -> list[Path]:
    """Where the phase pages are when ``--pages`` is not given (see the module doc)."""
    env = os.environ.get(PAGES_ENV)
    if env:
        return [Path(p).expanduser() for p in env.split(os.pathsep) if p]
    return [*([images / "previews"] if images else []), *(p.expanduser() for p in DEFAULT_PAGES)]


def page_dir(html_path: Path) -> Path:
    """Where a page's image paths are relative to."""
    return html_path.parent


def page_manifest(name: str, html_path: Path) -> dict:
    """The page's manifest.json when present, readable and not older than the page, else the parsed HTML."""
    mpath = html_path.parent / "manifest.json"
    fresh = html_path.name == "index.html" and mpath.exists() and mpath.stat().st_mtime >= html_path.stat().st_mtime
    m = _load_json(mpath) if fresh else None
    if isinstance(m, dict) and isinstance(m.get("areas"), list):
        return {"version": m.get("version", 1), "page": name, "areas": m["areas"]}
    return parse_page(html_path.read_text(encoding="utf-8", errors="replace"), name)


# --- the tools' lists ---------------------------------------------------------------------------------------


def module_dicts(path: Path, names: tuple[str, ...]) -> dict[str, dict]:
    """Module-level literal dicts of a tool, read without importing it (the tools need Pillow and game content)."""
    out: dict[str, dict] = {n: {} for n in names}
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return out
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Name) and t.id in names and node.value is not None:
                    try:
                        out[t.id] = ast.literal_eval(node.value)
                    except ValueError:
                        pass
    return out


def _tool_modules():
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))


def recipe_patches() -> tuple[list[dict], str]:
    """Patches the build would make, from the recipes, when there is no textures.json: (entries, note)."""
    try:
        _tool_modules()
        import image_areas  # noqa: PLC0415
        import make_textures  # noqa: PLC0415
    except Exception as e:  # noqa: BLE001 - a tool mid-edit must not take the review tool down
        return [], f"cannot read the image recipes: {e}"
    out = []
    for area in image_areas.AREAS:
        if getattr(area, "owner", ()):
            continue
        for b in area.boxes():
            out.append({"file": f"Text_{area.id}.png", "target": area.asset, "action": "EditImage",
                        "area": [b[0], b[1], b[2] - b[0], b[3] - b[1]], "id": area.id})
    for name, asset, _variant, w in make_textures.VARIANT_PATCHES:
        out.append({"file": name, "target": asset, "action": "EditImage", "area": [w[0], w[1], w[2] - w[0], w[3] - w[1]]})
    try:
        import image_picks  # noqa: PLC0415 - the picked E2 renders (they import every E2 recipe)

        picks = image_picks.pieces()
    except Exception as e:  # noqa: BLE001
        return [], f"cannot read the picked E2 recipes (tools/image_picks.py): {e}"
    for p in picks:
        out.append({k: p[k] for k in ("file", "target", "action", "area", "id")})
    from sdvet.update_check import WHOLE_SHEETS  # noqa: PLC0415 - the sheets make_textures.py replaces whole

    for asset in WHOLE_SHEETS:  # make_textures.py saves each as <name>.png (TitleButtons.png)
        out.append({"file": asset.split("/")[-1] + ".png", "target": asset, "action": "Load", "area": None})
    return out, ("shipped patches from the recipes (tools/image_areas*.py, make_textures.VARIANT_PATCHES, "
                 "tools/image_picks.py)")


def textures_drift(patches: list[dict], textures: list[dict], path: Path) -> list[str]:
    """Notes when the generated textures.json does not ship what the recipes say (made before a recipe changed)."""
    want = {(p["file"], p["target"]) for p in patches if p.get("area")}
    have = {(t["file"], t["target"]) for t in textures if t.get("target") and t.get("area")}
    out = []
    if missing := sorted(f for f, _ in want - have):
        out.append(f"{path} is stale: it lacks {', '.join(missing)} (run tools/make_textures.py before building)")
    if extra := sorted(f for f, _ in have - want):
        out.append(f"{path} ships patches no recipe makes: {', '.join(extra)} (run tools/make_textures.py)")
    return out


def sheet_rows(inventory: dict, transcriptions: dict) -> list[dict]:
    """tools/image_sheet.build_rows without importing it: regions with identical entries form one row."""
    rows: dict[str, dict] = {}
    for r in inventory.get("regions", []):
        e = transcriptions.get(r["id"])
        if e is None:
            continue
        key = json.dumps(e, sort_keys=True, ensure_ascii=False)
        rows.setdefault(key, {"entry": e, "regions": []})["regions"].append(r)
    return list(rows.values())


def row_label(e: dict) -> str:
    return (e.get("what") or "").split(":")[0].strip()


# --- status ---------------------------------------------------------------------------------------------------


def derive_status(f: dict) -> tuple[str, list[str]]:
    """(status, reasons) of one card from its facts: ``shipped`` (patch files), ``kind``, ``fit``, ``decision``
    (newest decision row: action, text, choice, reviewer, created; or None), ``e2`` (worst E2 report status of its
    regions), ``e2_approved`` (the text the E2 report says the owner approved), ``not_fitting`` (image_areas_e
    DECIDED_NOT_FITTING), ``candidates`` (pages with candidates), ``open_changes`` (open change requests).

    Precedence: what ships; then the review tool's own decisions (the newest source); then the E2 report (owner
    review rounds on that page); then decisions.json; then the transcription and the pages."""
    d = f.get("decision") or None
    act = d["action"] if d else None
    by = f" ({d.get('reviewer') or 'review tool'}, {str(d.get('created') or '')[:10]})" if d else ""
    if f.get("shipped") and f.get("fp_changed"):
        return "wip", ["rebuild differs from the approved image (needs review: approve or pick again): "
                       + "; ".join(f["fp_changed"])]
    if f.get("shipped"):
        return "in_pack", ["shipped patch: " + ", ".join(sorted(set(f["shipped"])))]
    if f.get("kind") == "done":
        return "in_pack", ["transcriptions: done (translated in the pack)"]
    tool = bool(d) and d.get("reviewer") != IMPORTED
    if tool:
        if act == "keep":
            return "keep", ["decision: keep English" + by]
        if act == "defer":
            return "deferred", ["decision: deferred" + by]
        if f.get("open_changes"):
            return "wip", ["changes requested"]
        if act == "approve" and d.get("choice"):
            return "approved", ["approved render" + by]
        if act == "approve" and not f.get("not_fitting") and f.get("e2") not in ("owner", "shorter"):
            return "approved", ["approved text" + by]
        if act == "approve":
            return "wip", ["approved text" + by, "that text does not fit yet"]
        return "wip", ["decision pending" + by]
    if act == "keep":
        return "keep", ["decision: keep English" + by]
    if f.get("open_changes"):
        return "wip", ["changes requested"]
    if f.get("e2") == "deferred":
        return "deferred", ["E2 report: deferred"]
    if f.get("e2_approved"):
        return "approved", ["E2 report: owner approved a render"]
    if act == "defer":
        return "deferred", ["decision: deferred" + by]
    if act == "approve":
        if f.get("not_fitting") or f.get("e2") in ("owner", "shorter"):
            why = "image_areas_e: decided text does not fit" if f.get("not_fitting") else f"E2 report: {f['e2']}"
            return "wip", ["decided text" + by, why]
        return "approved", ["decided text" + by]
    if act == "pending":
        return "wip", ["decision pending a confirmation" + by]
    if f.get("kind") in ("keep", "brand"):
        return "keep", [f"transcriptions: {f['kind']}"]
    if f.get("candidates"):
        return "wip", ["candidates on " + ", ".join(f["candidates"])]
    if f.get("fit") == "owner":
        return "wip", ["transcriptions: needs the owner's choice"]
    return "todo", ["no candidate, decision or patch"]


# --- feedback store -------------------------------------------------------------------------------------------


def _row(r) -> dict:
    d = dict(r)
    d["choice"] = json.loads(d["choice"]) if d.get("choice") else None
    d["meta"] = json.loads(d["meta"]) if d.get("meta") else None
    d["open"] = d["resolved"] is None and d["action"] != "reply"
    return d


class Feedback:
    """The ``image_feedback`` table of the master DB (``sdvet.db.SCHEMA`` creates it)."""

    def __init__(self, db):
        self.db = db

    def all(self) -> list[dict]:
        return [_row(r) for r in self.db.execute("SELECT * FROM image_feedback ORDER BY id")]

    def by_area(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for r in self.all():
            out.setdefault(r["area"], []).append(r)
        return out

    def add(self, area: str, action: str, text: str | None = None, choice: dict | None = None,
            reviewer: str | None = REVIEWER, parent: int | None = None, meta: dict | None = None,
            created: str | None = None, resolved: str | None = None, resolved_by: str | None = None,
            resolution: str | None = None) -> int:
        with self.db:
            if action in ("approve", "keep", "defer") and resolved is None:
                # a new decision answers the area's earlier decisions and change requests
                self.db.execute(
                    "UPDATE image_feedback SET resolved=?, resolved_by=?, resolution=? WHERE area=? AND "
                    "resolved IS NULL AND action IN ('approve','keep','defer','pending','changes')",
                    (now(), reviewer, f"superseded by {action}", area))
            cur = self.db.execute(
                "INSERT INTO image_feedback (area, action, choice, text, parent, reviewer, meta, created, resolved, "
                "resolved_by, resolution) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (area, action, json.dumps(choice, ensure_ascii=False) if choice else None, text, parent, reviewer,
                 json.dumps(meta, ensure_ascii=False) if meta else None, created or now(), resolved, resolved_by,
                 resolution))
        return cur.lastrowid

    def get(self, fid: int) -> dict | None:
        r = self.db.execute("SELECT * FROM image_feedback WHERE id=?", (fid,)).fetchone()
        return _row(r) if r else None

    def resolve(self, fid: int, by: str, note: str | None = None) -> bool:
        with self.db:
            cur = self.db.execute("UPDATE image_feedback SET resolved=?, resolved_by=?, resolution=? "
                                  "WHERE id=? AND resolved IS NULL", (now(), by, note, fid))
        return cur.rowcount > 0


def latest_decision(rows: list[dict]) -> dict | None:
    """The newest decision row (approve, keep, defer, pending) of an area, by time then id."""
    ds = [r for r in rows if r["action"] in DECISIONS]
    return max(ds, key=lambda r: (str(r["created"]), r["id"])) if ds else None


# --- sources and cards ----------------------------------------------------------------------------------------


def find_images(images: Path | None) -> Path | None:
    if images:
        return images.expanduser()
    for p in DEFAULT_IMAGES:
        if (p.expanduser() / "inventory.json").exists():
            return p.expanduser()
    return None


class ImageSet:
    """Everything the Images tab reads from disk, re-read when a file changes. ``images``: the folder with
    inventory.json, transcriptions.json, decisions.json and crops/ (tools/image_inventory.py); ``pages``: folders
    holding the phase pages (default ``<images>/previews``); ``textures``: pack_assets/textures.json."""

    def __init__(self, images: Path | None, pages: list[Path] | None = None, textures: Path | None = None,
                 pack: Path | None = None, approved: Path | None = None, releases: Path | None = None):
        from sdvet import image_fingerprints, image_release  # noqa: PLC0415

        self.approved = (approved or image_fingerprints.APPROVED).expanduser()
        self.releases = (releases or image_release.RELEASES).expanduser()
        self.images = find_images(images)
        roots = [p.expanduser() for p in pages or []]
        self.page_roots = roots or default_page_roots(self.images)
        self.textures = (textures or ROOT / "src" / "sdvet" / "pack_assets" / "textures.json").expanduser()
        self.pack = (pack or self.textures.parent).expanduser()
        # a rebuild tools/make_textures.py did not install (it differs from an approved fingerprint): make_textures.
        # staging_dir
        self.staging = self.pack.parent / f".{self.pack.name}.staging"
        self._cache: dict = {}

    # files the page may load: root name -> folder
    def roots(self) -> dict[str, Path]:
        out = {"pack": self.pack, "staging": self.staging}
        if self.images:
            out["crops"] = self.images / "crops"
            out["clean"] = self.images / "clean"
            out["release"] = self.images / "releases"  # the PNGs of earlier releases (sdvet.image_release.archive)
        return out

    def page_paths(self) -> dict[str, Path]:
        return find_pages(self.page_roots)

    def _stamp(self) -> tuple:
        files = []
        if self.images:
            files += [self.images / n for n in ("inventory.json", "transcriptions.json", "decisions.json")]
        files += [self.textures, TOOLS / "image_areas_e.py", self.pack / "fingerprints.json", self.approved,
                  self.staging / "fingerprints.json"]
        if self.releases.is_dir():
            files += sorted(self.releases.iterdir())
        pages = self.page_paths()
        for p in pages.values():
            files += [p, p.parent / "manifest.json", p.parent / "report.json"]
        return tuple((str(f), f.stat().st_mtime if f.exists() else 0) for f in files)

    def load(self) -> dict:
        stamp = self._stamp()
        if self._cache.get("stamp") == stamp:
            return self._cache["data"]
        notes = []
        inv = tx = {}
        decisions = {}
        if self.images is None:
            notes.append("no image folder (inventory.json) found: give --images")
        else:
            inv = _load_json(self.images / "inventory.json", {}) or {}
            tx = _load_json(self.images / "transcriptions.json", {}) or {}
            decisions = (_load_json(self.images / "decisions.json", {}) or {}).get("decisions", {})
            if not inv:
                notes.append(f"no inventory.json in {self.images}")
        patches, note = recipe_patches()
        notes.append(note)
        tex = _load_json(self.textures)
        if isinstance(tex, list) and patches:
            notes += textures_drift(patches, tex, self.textures)
        lists = module_dicts(TOOLS / "image_areas_e.py", ("UNUSABLE", "NOTHING_FITS", "DECIDED_NOT_FITTING"))
        sup = module_dicts(TOOLS / "image_superseded.py", ("SUPERSEDED", "SUPERSEDED_PAGES"))
        pages = {}
        for name, path in self.page_paths().items():
            try:
                pages[name] = {"path": path, "manifest": page_manifest(name, path),
                               "report": _load_json(path.parent / "report.json") if path.name == "index.html" else None}
            except OSError as e:
                notes.append(f"cannot read page {name}: {e}")
        from sdvet import image_fingerprints, image_release  # noqa: PLC0415

        built = image_fingerprints.load(self.pack / image_fingerprints.BUILT)
        if not built:
            notes.append(f"no {self.pack / image_fingerprints.BUILT}: run tools/make_textures.py to check the packaged "
                         "images against their approved fingerprints")
        since = image_release.since_last_release(built, self.releases) if built else {"previous": None, "areas": {}}
        prev_dir = (self.images / "releases" / since["previous"]) if self.images and since["previous"] else None
        data = {"pack": self.pack, "clean": self.images / "clean" if self.images else None, "inventory": inv,
                "transcriptions": tx, "decisions": decisions, "patches": patches, "lists": lists,
                "superseded": sup,
                "pages": pages, "notes": notes, "built_fps": built, "approved_fps": image_fingerprints.load(self.approved),
                "since": since, "release_dir": prev_dir, "staging": self.staging,
                "staged_fps": image_fingerprints.load(self.staging / image_fingerprints.BUILT)}
        self._cache = {"stamp": stamp, "data": data}
        return data


def _norm(t: str | None, loose: bool = False) -> str:
    """Text compared case- and space-insensitively; ``loose`` also ignores the line breaks (" / ")."""
    t = (t or "").lower()
    return re.sub(r"[\s/]+", "", t) if loose else re.sub(r"\s+", " ", t).strip()


def _img(root: str, file: str, label: str, scale: int = 1, **kw) -> dict:
    from urllib.parse import quote  # noqa: PLC0415

    return {"src": f"/img/{root}/{quote(file or '', safe='/')}", "file": file, "label": label, "scale": scale, **kw}


def superseded_by(region_ids, sup: dict | None) -> tuple[str, tuple] | None:
    """(why, the pages whose options it supersedes) when a card with these regions was restarted (tools/image_superseded.py), else None."""
    table = (sup or {}).get("SUPERSEDED") or {}
    why = next((table[r] for r in region_ids if r in table), "")
    return (why, tuple((sup or {}).get("SUPERSEDED_PAGES") or ())) if why else None


class PageFiles:
    """Whether a phase page's image is still on disk: ``sdvet.images_prune`` archives superseded renders, while the
    older pages keep listing them (their index.html, manifest.json and report.json are not rewritten). One directory
    listing per folder, so checking every image of every card stays cheap."""

    def __init__(self, pages: dict[str, dict]):
        self.pages = pages
        self._dirs: dict[Path, frozenset[str]] = {}

    def path(self, page: str | None, rel: str | None) -> Path | None:
        from urllib.parse import unquote  # noqa: PLC0415

        pg = self.pages.get(page or "")
        if not pg or not rel:
            return None
        return page_dir(pg["path"]) / unquote(rel)

    def exists(self, page: str | None, rel: str | None) -> bool:
        p = self.path(page, rel)
        if p is None:
            return False
        d = p.parent
        if d not in self._dirs:
            try:
                self._dirs[d] = frozenset(e.name for e in os.scandir(d) if e.is_file())
            except OSError:
                self._dirs[d] = frozenset()
        return p.name in self._dirs[d]


def page_img(files: PageFiles, page: str | None, file: str | None, label: str, **kw) -> dict:
    """``_img`` of a page's image; a file no longer on disk (archived) gets no ``src`` and ``archived``: the API
    never links a missing file, and the page shows it as archived."""
    img = _img(f"page/{page}", file or "", label, **kw)
    if not files.exists(page, file):
        img.update(src=None, archived=True)
    return img


def build_cards(data: dict, feedback: dict[str, list[dict]] | None = None) -> list[dict]:
    """One card per text-bearing area (see the module doc), with its status and feedback."""
    feedback = feedback or {}
    files = PageFiles(data["pages"])
    rows = [r for r in sheet_rows(data["inventory"], data["transcriptions"])
            if r["entry"].get("kind") not in SKIP_KINDS]
    region_card: dict[str, str] = {}
    by_asset: dict[str, list[tuple[Rect, str, str]]] = {}  # asset -> (rect, region id, card id)
    for r in rows:
        cid = r["regions"][0]["id"]
        for g in r["regions"]:
            region_card[g["id"]] = cid
            pr = parse_region(g["id"])
            if pr:
                by_asset.setdefault(pr[0], []).append((pr[1], g["id"], cid))

    def cards_at(asset: str, rect: Rect) -> set[str]:
        return {cid for rr, _g, cid in by_asset.get(asset, []) if overlap(rr, rect)}

    def regions_at(asset: str, rect: Rect) -> set[str]:
        return {g for rr, g, _cid in by_asset.get(asset, []) if overlap(rr, rect)}

    # shipped patches per card; patch id -> (asset, rect) for pages naming areas by recipe id
    shipped: dict[str, list[str]] = {}
    patch_at: dict[str, list[tuple[str, Rect]]] = {}
    region_patch: dict[str, list[str]] = {}  # region id -> the patch files that cover it
    sheet_load: dict[str, str] = {}  # asset -> the file that replaces the whole sheet
    for p in data["patches"]:
        if p.get("action") not in ("EditImage", "Load"):
            continue
        asset = p["target"]
        if not p.get("area"):  # a whole-sheet load: its areas are "done" in the transcriptions (module doc)
            if asset:
                sheet_load[asset] = p["file"]
            continue
        x, y, w, h = p["area"]
        rect = (x, y, x + w, y + h)
        for cid in cards_at(asset, rect):
            shipped.setdefault(cid, []).append(p["file"])
        for g in regions_at(asset, rect):
            region_patch.setdefault(g, []).append(p["file"])
        pid = p.get("id") or re.sub(r"^Text_|\.png$", "", p["file"])
        patch_at.setdefault(pid, []).append((asset, rect))

    # page areas per card
    on_page: dict[str, dict[str, list[dict]]] = {}  # card -> page -> areas
    page_regions: dict[tuple[str, int], set[str]] = {}  # (page, id of the area dict) -> the card regions it shows
    e2_status: dict[str, str] = {}
    e2_approved: dict[str, list[str]] = {}
    # card -> E2 anchor -> the approved option: its page file (two areas of one region share an anchor), else its index
    e2_pick: dict[str, dict[str, list]] = {}
    worst = ("fits", "shorter", "owner", "deferred")
    for name, pg in data["pages"].items():
        for a in pg["manifest"]["areas"]:
            rs = {g for g in a.get("regions", []) if g in region_card}
            if not rs:
                for b in a.get("boxes", []):
                    rs |= regions_at(b[0], tuple(b[1:5]))
            if not rs and a.get("title") in patch_at:
                for asset, rect in patch_at[a["title"]]:
                    rs |= regions_at(asset, rect)
            cids = {region_card[g] for g in rs}
            page_regions[(name, id(a))] = rs
            for cid in cids:
                on_page.setdefault(cid, {}).setdefault(name, []).append(a)
        rep = pg.get("report") or {}
        if name == "E2":
            for a in rep.get("areas", []):
                cid = region_card.get(a.get("region"))
                if cid and a.get("status") in worst:
                    old = e2_status.get(cid, "fits")
                    e2_status[cid] = max(old, a["status"], key=worst.index)
                if cid and a.get("approved"):
                    # the approved text's render; one that drew nothing is never "approved" (no render to show)
                    opts = a.get("options", [])
                    k = e2_approved_option(a)
                    idx = [] if k is None else [k]
                    if idx or not opts:
                        e2_approved.setdefault(cid, []).append(a["approved"])
                    e2_pick.setdefault(cid, {}).setdefault("r-" + a["region"], []).extend(
                        opts[k].get("file") or k for k in idx)
    # the options of every page report by file: superseded options and blank renders (issue: a render that failed
    # drew no letters but was still marked approved / picked)
    report_options = {name: {o["file"]: o for a in (pg.get("report") or {}).get("areas", [])
                             for o in a.get("options", []) if o.get("file")}
                      for name, pg in data["pages"].items()}
    not_fitting = set(data["lists"].get("DECIDED_NOT_FITTING", {}))
    unusable = set(data["lists"].get("UNUSABLE", {}))
    nothing = set(data["lists"].get("NOTHING_FITS", {}))

    cards = []
    for r in rows:
        e = r["entry"]
        cid = r["regions"][0]["id"]
        rids = [g["id"] for g in r["regions"]]
        fb = feedback.get(cid, [])
        dec = latest_decision(fb)
        if dec is None:  # decisions.json not imported yet (no DB, or a new entry): read it directly
            fd = next((data["decisions"][k] for k in [*rids, row_label(e)] if k in data["decisions"]), None)
            if fd:
                act = {"translate": "approve", "keep": "keep", "pending": "pending"}.get(fd.get("action"), "approve")
                dec = {"action": act, "text": fd.get("text"), "choice": None, "reviewer": IMPORTED,
                       "created": fd.get("decided"), "text_note": fd.get("note")}
        pages = on_page.get(cid, {})
        gone = superseded_by(rids, data.get("superseded"))
        restarted = gone[1] if gone else ()  # restarted by the owner: these pages are old rounds of the card
        cand_pages = [p for p in PAGE_ORDER if any(i["role"] == "candidate" for a in pages.get(p, [])
                                                   for i in a.get("images", []))]
        cand_pages += sorted(p for p in pages if p not in PAGE_ORDER and any(
            i["role"] == "candidate" for a in pages[p] for i in a.get("images", [])))
        open_rows = [x for x in fb if x["open"]]
        fps = card_fingerprints(cid, data)
        facts = {"fp_changed": [f"{x['key']}: {'; '.join(x['causes']) or 'differs'}" for x in fps
                                if x["status"] != "approved"],
                 # a region of a sheet loaded whole (TitleButtons.png) ships its vanilla pixels when the English
                 # is kept there (a keep decision, or a keep/brand transcription: the title logo): that is "keep",
                 # not "in the pack"
                 "shipped": shipped.get(cid, []) or (
                     [] if (dec and dec["action"] == "keep") or e.get("kind") in ("keep", "brand") else
                     [x["file"] for x in fps if x.get("file")]),
                 "kind": e.get("kind"), "fit": e.get("fit"), "decision": dec,
                 "e2": e2_status.get(cid),
                 "e2_approved": e2_approved.get(cid, []), "not_fitting": any(g in not_fitting for g in rids),
                 "candidates": cand_pages, "open_changes": any(x["action"] == "changes" for x in open_rows)}
        status, why = derive_status(facts)
        flags = []
        if any(g in unusable for g in rids):
            flags.append("automatic render unusable")
        if any(g in nothing for g in rids):
            flags.append("nothing fits")
        if facts["not_fitting"]:
            flags.append("decided text does not fit")
        if gone:
            flags.append(f"earlier renders superseded: {gone[0]}")

        # images
        en = []
        official = []
        one_asset = len({g["asset"] for g in r["regions"]}) == 1
        for g in r["regions"]:
            if "en" not in g.get("crops", {}):
                continue
            label = ("English" if len(r["regions"]) == 1 else
                     f"at {g['rect'][0]},{g['rect'][1]}" if one_asset else g["asset"].split("/")[-1])
            en.append(_img("crops", g["crops"]["en"], label, region=g["id"]))
        g0 = r["regions"][0]
        for lang, f in g0.get("crops", {}).items():
            if lang != "en":
                official.append(_img("crops", f, lang, scale=4))
        groups = []  # every page area of the card: page, anchor, images by role
        for p in [*PAGE_ORDER, *sorted(pages)]:
            if p not in pages or any(gr["page"] == p for gr in groups):
                continue
            opts = report_options.get(p, {})
            for a in pages[p]:
                imgs = [page_img(files, p, i["file"], i.get("label") or i.get("role"), role=i["role"],
                                 fits=False if _blank(opts.get(i["file"])) else i.get("fits"),
                                 caption=i.get("caption", ""),
                                 replaced=_replaced(opts.get(i["file"])),
                                 blank=_blank(opts.get(i["file"])))
                        for i in a.get("images", [])]
                groups.append({"page": p, "anchor": a.get("anchor") or "", "title": a.get("title") or "",
                               "status": a.get("status") or "", "images": imgs,
                               "regions": [g for g in rids if g in page_regions.get((p, id(a)), ())],
                               "alt": "alt" in (a.get("classes") or [])})
        raw = dec.get("choice") if dec and dec.get("reviewer") != IMPORTED else None
        choice, pick_note = resolve_choice(raw, groups, data) if raw else (None, None)
        if pick_note:
            flags.append(pick_note)
        current = []
        if status == "in_pack":
            pack = data.get("pack")
            for f in dict.fromkeys(shipped.get(cid, [])):
                if pack and (pack / f).is_file():
                    current.append(_img("pack", f, f"in the pack: {f}", scale=4, native=True))
            for gr in groups:
                current += [dict(i, label=f"{gr['page']}: {i['label']}") for i in gr["images"]
                            if i["role"] == "shipped" and i["src"]]
        elif choice:
            ch = choice
            if not _blank(report_options.get(ch.get("page"), {}).get(ch.get("file"))):
                img = page_img(files, ch.get("page"), ch.get("file"), ch.get("label") or "approved")
                if img["src"]:
                    current.append(img)
        elif facts["e2_approved"]:
            picks = e2_pick.get(cid, {})
            approved_files = {k for ks in picks.values() for k in ks if isinstance(k, str)}
            for gr in groups:
                if gr["page"] != "E2":
                    continue
                cands = [i for i in gr["images"] if i["role"] == "candidate"]
                # by file (a second area of one region has the anchor "<region>-2"), else by index (old reports)
                hit = [i for i in cands if i["file"] in approved_files]
                hit += [cands[k] for k in picks.get(gr["anchor"], []) if isinstance(k, int) and k < len(cands)]
                for i in hit:
                    i["approved"] = True
                    if i["src"]:
                        current.append(dict(i, label=f"approved on E2: {i['label']}"))
        if choice and _blank(report_options.get(choice.get("page"), {}).get(choice.get("file"))):
            choice = None  # a pick of a render that drew nothing (it errored when the page was made) shows nothing
            why = why + ["the picked render is blank (no letters drawn): pick again"]
            status = "wip" if status == "approved" else status
        elif choice and _replaced(report_options.get(choice.get("page"), {}).get(choice.get("file"))):
            # the owner asked for a change after this pick: its recipe now marks it replaced, so the card is open
            # again and its new options are shown (the old pick stays, marked picked)
            why = why + ["the picked render was replaced by newer options after the owner's review: pick again"]
            status = "wip" if status == "approved" else status
        areas = source_areas(r["regions"], groups, in_pack=status == "in_pack", pack=data.get("pack"),
                             clean_dir=data.get("clean"), region_patch=region_patch, sheet_load=sheet_load,
                             choice=choice, files=files)
        reopened = bool(choice) and _replaced(report_options.get(choice.get("page"), {}).get(choice.get("file")))
        mark_after_pick(areas, choice, dec, files)
        mark_superseded(areas, settled=(bool(choice) and not reopened) or status == "in_pack"
                        or bool(facts["e2_approved"]), restarted=restarted)
        texts = {"en": e.get("en"), "proposal": e.get("et"), "alternatives": e.get("alternatives") or [],
                 "decided": dec.get("text") if dec and dec["action"] != "keep" else None,
                 "decision": dec["action"] if dec else None, "note": e.get("note"),
                 "approved": " | ".join(dict.fromkeys(facts["e2_approved"])) or None}
        cards.append({
            "id": cid, "title": e.get("what") or cid, "label": row_label(e), "kind": e.get("kind"),
            "fit": e.get("fit"), "phase": e.get("phase"), "regions": rids,
            "assets": sorted({g["asset"] for g in r["regions"]}),
            "sheet": r["regions"][0]["asset"], "phases": sorted({*([e["phase"]] if e.get("phase") else []), *pages}),
            "status": status, "why": why, "flags": flags, "texts": texts, "decision": dec,
            "choice": choice, "pick_lost": bool(pick_note),
            "patches": list(dict.fromkeys(shipped.get(cid, []))),
            "images": {"en": en, "official": official, "current": current, "groups": groups},
            "areas": areas, "clean_missing": not any(a["clean"] for a in areas),
            "superseded": sum(1 for a in areas for i in a["alternatives"] if i["superseded"]),
            "current_page": current_page(groups, restarted),
            "feedback": fb, "open": sum(1 for x in fb if x["open"] and x["reviewer"] != IMPORTED),
            "fingerprints": fps, "release": card_release(cid, data),
        })
    cards.sort(key=lambda c: (c["sheet"], c["id"]))
    assign_families(cards)
    return cards


RELEASE_ORDER = ("changed", "upstream", "new", "removed", "unchanged")  # the card's category: the first one any
# of its pieces has


def _piece_img(root: str, base: Path | None, file: str | None, key: str, label: str) -> dict | None:
    """A packaged piece's image: the patch file, or its region of a sheet loaded whole (``crop``)."""
    if not base or not file or not (base / file).is_file():
        return None
    size = png_size(base / file)
    pr = parse_region(key)
    if size and pr and size != (pr[1][2] - pr[1][0], pr[1][3] - pr[1][1]):
        x0, y0, x1, y1 = pr[1]
        return _img(root, file, label, scale=4, native=True, crop=[x0, y0, x1 - x0, y1 - y0], sheet=list(size))
    return _img(root, file, label, scale=4, native=True)


def card_fingerprints(cid: str, data: dict) -> list[dict]:
    """The packaged pieces of a card (pack_assets/fingerprints.json, sdvet.image_fingerprints) with their built and
    approved fingerprints: ``status`` approved | changed | new, ``causes`` from make_textures' check. A rebuild that
    make_textures left in its staging folder (it differed, so the pack was not replaced) wins for its pieces:
    ``staged``, with ``img`` (the rebuild) and ``approved_img`` (the pack's, when it is the approved one)."""
    built, approved = data.get("built_fps") or {}, data.get("approved_fps") or {}
    staged = data.get("staged_fps") or {}
    out = []
    for k, b in {**built, **{k: v for k, v in staged.items() if v.get("card") == cid}}.items():
        if b.get("card") != cid:
            continue
        a = approved.get(k, {}).get("fingerprint")
        status = "approved" if a == b["fingerprint"] else ("new" if a is None else "changed")
        x = {"key": k, "file": b.get("file"), "fingerprint": b["fingerprint"], "approved": a,
             "status": status, "causes": b.get("causes", []) if status != "approved" else []}
        if k in staged and staged[k] is b:
            if status == "approved":  # approved, waiting for the next make_textures run to install it
                out.append(dict(x, pending_install=True))
                continue
            x["staged"] = True
            x["img"] = _piece_img("staging", data.get("staging"), b.get("file"), k, "staged rebuild")
            ok = built.get(k, {}).get("fingerprint") == a and a is not None
            x["approved_img"] = _piece_img("pack", data.get("pack"), b.get("file"), k, "approved") if ok else None
        out.append(x)
    return out


def card_release(cid: str, data: dict) -> dict | None:
    """The card against the last release (sdvet.image_release.since_last_release): its category and, per piece,
    the fingerprints before and after, the previous image when the release's PNGs are kept locally
    (``<images>/releases/<version>/``) and the current one."""
    since = data.get("since") or {}
    pieces = [dict(v, key=k) for k, v in (since.get("areas") or {}).items() if v.get("card") == cid]
    if not pieces:
        return None
    prev_dir, pack, pv = data.get("release_dir"), data.get("pack"), since.get("previous")
    for x in pieces:
        f = x.get("file")
        x["before_img"] = (_img("release", f"{pv}/{f}", f"release {pv}", scale=4, native=True)
                           if f and prev_dir and (prev_dir / f).is_file() else None)
        x["after_img"] = (_img("pack", f, "this build", scale=4, native=True)
                          if f and pack and (pack / f).is_file() else None)
    cat = next(c for c in RELEASE_ORDER if any(x["category"] == c for x in pieces))
    return {"previous": pv, "category": cat, "pieces": pieces}


def _replaced(option: dict | None) -> str:
    """Why an E2 option was replaced by its recipe (``Option.superseded``: the owner asked for a change and newer
    options follow), else ""."""
    return (option or {}).get("superseded") or ""


def _blank(option: dict | None) -> bool:
    """A page report option that drew no letters: the render errored or equals its base (tools/image_e2.py marks
    it ``blank``; older reports only carry the ``error``)."""
    return bool(option) and bool(option.get("blank") or option.get("error"))


# --- picks: a stable identity (VM run of #86) --------------------------------------------------------------------


def report_fps(data: dict, page: str | None) -> dict[str, dict]:
    """{option file: its fingerprints} of a page's report.json (E2: every option's pieces)."""
    rep = (data["pages"].get(page or "") or {}).get("report") or {}
    return {o["file"]: o.get("fingerprints") or {} for a in rep.get("areas", []) for o in a.get("options", [])
            if isinstance(o, dict) and o.get("file")}


def resolve_choice(choice: dict, groups: list[dict], data: dict) -> tuple[dict, str | None]:
    """The render a pick means on the page as it is now: (the choice with its current ``file``, ``anchor`` and
    ``region``; a note when it cannot be found). A page's file names can change when it is rebuilt (E2 named its
    renders by position until the VM run of #86), so a pick is its identity, not its file: the option whose report
    fingerprints are the pick's (``fingerprints``), else the same file if it still shows the same text (``label``)
    on the same source area (``region``) of this card, else the option of this card with that text on that source
    area (exactly, then ignoring case, spaces and line breaks). Picks of the pack or a staged rebuild are kept."""
    page = choice.get("page")
    if page in ("pack", "staging") or not page:
        return choice, None
    cands = [(gr, i) for gr in groups if gr["page"] == page for i in gr["images"] if i.get("role") in PICK_ROLES]
    fps = report_fps(data, page)
    rep = (data["pages"].get(page or "") or {}).get("report") or {}
    replaced = {o["file"] for a in rep.get("areas", []) for o in a.get("options", [])
                if isinstance(o, dict) and o.get("file") and _replaced(o)}
    want_fp, region, label = choice.get("fingerprints") or None, choice.get("region"), choice.get("label") or ""

    def here(gr) -> bool:
        return not region or region in gr["regions"] or not gr["regions"]

    # Two options can draw the very same pixels (a replaced option and its newer copy): the picked file itself wins
    # when it still draws them, then an option that is not replaced, so a pick never jumps to a replaced twin.
    tests = [
        lambda gr, i: bool(want_fp) and i["file"] == choice.get("file") and fps.get(i["file"]) == want_fp,
        lambda gr, i: bool(want_fp) and fps.get(i["file"]) == want_fp and i["file"] not in replaced,
        lambda gr, i: bool(want_fp) and fps.get(i["file"]) == want_fp,
        lambda gr, i: i["file"] == choice.get("file") and here(gr) and (not label or i.get("label") == label),
        lambda gr, i: bool(label) and here(gr) and i.get("label") == label,
        lambda gr, i: bool(label) and here(gr) and _norm(i.get("label"), True) == _norm(label, True),
    ]
    for t in tests:
        hit = next(((gr, i) for gr, i in cands if t(gr, i)), None)
        if hit:
            gr, i = hit
            out = dict(choice, file=i["file"], anchor=gr["anchor"],
                       region=region if region and region in gr["regions"] else (gr["regions"] or [region])[0])
            if out.get("region") is None:
                out.pop("region")
            if i["file"] != choice.get("file"):
                out["was"] = choice.get("file")
            return out, None
    return choice, f"pick lost: the picked render is no longer on the {page} page (pick again)"


def choice_identity(card: dict, choice: dict, data: dict) -> dict:
    """A new pick with what identifies it beyond its file name: the source area (``region``), the page area
    (``anchor``) and the report's fingerprints of the option (``fingerprints``, E2)."""
    out = dict(choice)
    for a in card.get("areas") or []:
        for i in a["alternatives"]:
            if i["page"] == choice.get("page") and i["file"] == choice.get("file"):
                out.update(region=a["region"], anchor=i.get("anchor") or "")
                break
        if "region" in out:
            break
    f = report_fps(data, choice.get("page")).get(choice.get("file") or "")
    if f:
        out["fingerprints"] = f
    return out


# --- the fingerprints of a pick (issue #81, #83) ----------------------------------------------------------------

MAGENTA = (255, 0, 255, 255)  # the page renders' background (tools/image_clean.magnify)
MAX_SCALE = 16


def card_piece_keys(card: dict, data: dict) -> list[str]:
    """The packaged pieces a card covers (``sdvet.image_fingerprints`` keys): its built pieces, the recipes' patches
    over any of its regions (``<target>@ToArea``) and, on a sheet loaded whole, the region itself."""
    keys = [x["key"] for x in card.get("fingerprints") or []]
    regs = [(g, parse_region(g)) for g in card.get("regions") or []]
    for p in data.get("patches") or []:
        if p.get("action") not in ("EditImage", "Load") or not p.get("target"):
            continue
        for g, pr in regs:
            if not pr or pr[0] != p["target"]:
                continue
            if not p.get("area"):  # a whole-sheet load: the card's region of it
                keys.append(g)
                continue
            x, y, w, h = p["area"]
            if overlap(pr[1], (x, y, x + w, y + h)):
                keys.append(f"{p['target']}@{x},{y},{w},{h}")
    return list(dict.fromkeys(keys))


def pick_siblings(card: dict, choice: dict) -> list[dict]:
    """The picked option and its counterpart on each of the card's other source areas (the same sign on the other
    seasonal sheets has its own render on the page): per source area, the option on the picked page with the same
    label, else the one at the same position among that area's options there. Dicts: region, asset, page, file,
    anchor."""
    page, file = choice.get("page"), choice.get("file")
    areas = card.get("areas") or []
    own = next(((a, [i for i in a["alternatives"] if i["page"] == page]) for a in areas
                if any(i["page"] == page and i["file"] == file for i in a["alternatives"])), None)
    out = [{"region": own[0]["region"] if own else (card.get("regions") or [""])[0],
            "asset": own[0]["asset"] if own else "", "page": page, "file": file,
            "anchor": next((i["anchor"] for i in own[1] if i["file"] == file), "") if own else ""}]
    if own is None:
        out[0]["asset"] = out[0]["region"].split("@")[0]
        return out
    pos = [i["file"] for i in own[1]].index(file)
    label = next(i["label"] for i in own[1] if i["file"] == file)
    for a in areas:
        if a is own[0]:
            continue
        opts = [i for i in a["alternatives"] if i["page"] == page]
        hit = next((i for i in opts if label and i["label"] == label), None) or (opts[pos] if pos < len(opts) else None)
        if hit is not None:
            out.append({"region": a["region"], "asset": a["asset"], "page": page, "file": hit["file"],
                        "anchor": hit.get("anchor", "")})
    return out


def render_fingerprint(key: str, render: Path, content: Path | None) -> str | None:
    """The fingerprint of piece ``key`` worked out from a page render (a phase page's option, magnified with
    ``image_clean.magnify``: cropped to a view box, composited on magenta, scaled by a whole number) and the English
    sheet: the scale is the largest at which the render is made of square blocks, the view box is the place on the
    sheet (holding the whole piece) whose rows match the render's best (the unchanged context around the text). A
    pixel equal to the English one composited on magenta is taken from the English sheet (its exact alpha), a
    magenta one is transparent, any other is the render's (opaque). None when Pillow, the sheet or a match is
    missing. Exact for opaque art; for translucent letter pixels it is a close guess: a build that differs shows up
    in the packaging check (``sdvet.image_fingerprints``) for the owner to review again."""
    try:
        from PIL import Image  # noqa: PLC0415
    except ImportError:
        return None
    from sdvet.image_fingerprints import parse_key, pixel_hash  # noqa: PLC0415

    pk = parse_key(key)
    if pk is None or content is None or not (content / f"{pk[0]}.png").is_file() or not render.is_file():
        return None
    x0, y0, x1, y1 = pk[1]
    try:
        big = Image.open(render).convert("RGBA")
        sheet = Image.open(content / f"{pk[0]}.png").convert("RGBA")
    except OSError:
        return None
    W, H = big.size
    for k in range(min(MAX_SCALE, W, H), 0, -1):
        if W % k or H % k:
            continue
        w, h = W // k, H // k
        if w < x1 - x0 or h < y1 - y0:
            continue
        small = big.resize((w, h), Image.NEAREST)
        if small.resize((W, H), Image.NEAREST).tobytes() != big.tobytes():
            continue  # not blocks of k pixels
        pad = max(w, h)
        comp = Image.new("RGBA", (sheet.width + 2 * pad, sheet.height + 2 * pad), MAGENTA)
        on = Image.new("RGBA", sheet.size, MAGENTA)
        on.alpha_composite(sheet)
        comp.paste(on, (pad, pad))
        cb, cw = comp.tobytes(), comp.width * 4
        sb = small.tobytes()
        rows = [sb[j * w * 4:(j + 1) * w * 4] for j in range(h)]
        best, at = 0, None
        for vy in range(y1 - h, y0 + 1):
            for vx in range(x1 - w, x0 + 1):
                o = (vy + pad) * cw + (vx + pad) * 4
                score = sum(cb[o + j * cw:o + j * cw + w * 4] == rows[j] for j in range(h))
                if score > best:
                    best, at = score, (vx, vy)
        if at is None:
            continue
        vx, vy = at
        piece = Image.new("RGBA", (x1 - x0, y1 - y0))
        rp, sp, cp, pp = small.load(), sheet.load(), on.load(), piece.load()
        for y in range(y0, y1):
            for x in range(x0, x1):
                r = rp[x - vx, y - vy]
                inside = 0 <= x < sheet.width and 0 <= y < sheet.height
                if inside and r == cp[x, y]:
                    pp[x - x0, y - y0] = sp[x, y]
                elif r == MAGENTA or (not inside and r == MAGENTA):
                    pp[x - x0, y - y0] = (0, 0, 0, 0)
                else:
                    pp[x - x0, y - y0] = r
        return pixel_hash(piece)
    return None


def pick_fingerprints(card: dict, choice: dict, data: dict, content: Path | None = None) -> tuple[dict[str, str],
                                                                                                   list[str]]:
    """({piece key: fingerprint}, keys it could not work out) of a pick of a page render: every piece the card
    covers. From the page's report.json (E2 renders carry the fingerprints of every box their patch covers) for the
    picked option and its counterparts on the card's other source areas (``pick_siblings``: the other seasons) and,
    for an E2 pick, every other option it ships (``pick_sources``: a second text on the same region);
    a piece still without one (an older page's option carries none, or a report lacks a copy) is worked out from the
    counterpart's render (``render_fingerprint``). The pieces: ``card_piece_keys``, and each region of the card that
    none of them covers (an area not in the pack yet), keyed by itself."""
    files = PageFiles(data["pages"])
    sibs = pick_siblings(card, choice)
    rep = (data["pages"].get(choice.get("page") or "") or {}).get("report") or {}
    by_file = {o["file"]: o.get("fingerprints") or {} for a in rep.get("areas", []) for o in a.get("options", [])
               if isinstance(o, dict) and o.get("file")}
    out: dict[str, str] = {}
    for sb in sibs:
        out.update(by_file.get(sb["file"]) or {})
    if choice.get("page") == "E2":  # the card's other text on the same region ships too (pick_sources)
        where = {(r, n, j): f for f, (r, n, j, _o) in e2_locations(data).items()}
        for src in pick_sources(card, choice, data)[0]:
            out.update(by_file.get(where.get((src["region"], src["recipe"], src["option"]), "")) or {})
    wanted = card_piece_keys(card, data)
    for g in card.get("regions") or []:
        pr = parse_region(g)
        if pr and not any((pk := parse_region(k)) and pk[0] == pr[0] and overlap(pk[1], pr[1])
                          for k in [*wanted, *out]):
            wanted.append(g)
    missing = []
    for k in wanted:
        if k in out:
            continue
        asset = k.rpartition("@")[0]
        got = None
        for sb in sibs:
            if sb["asset"] == asset and files.exists(sb["page"], sb["file"]):
                got = render_fingerprint(k, files.path(sb["page"], sb["file"]), content)
                if got:
                    break
        if got:
            out[k] = got
        else:
            missing.append(k)
    return out, missing


# --- the picks that ship (sdvet.pick_store, tools/image_picks.py) -----------------------------------------------------

E2_IMPORT = "e2-report-import"  # reviewer of the picks made from the old E2 report's approvals (import-e2-approvals)


def e2_locations(data: dict) -> dict[str, tuple[str, int, int, dict]]:
    """{E2 page file: (recipe region, which recipe of that region, option position, the report's option)}. The E2
    report lists the recipes in ``image_e2.recipes()`` order and every option of each (an ``Auto``: its renders), so
    the positions are the recipe's own."""
    rep = (data["pages"].get("E2") or {}).get("report") or {}
    out, seen = {}, {}
    for a in rep.get("areas", []):
        n = seen.get(a.get("region"), 0)
        seen[a.get("region")] = n + 1
        for j, o in enumerate(a.get("options", [])):
            if isinstance(o, dict) and o.get("file"):
                out[o["file"]] = (a["region"], n, j, o)
    return out


def e2_approved_option(area: dict) -> int | None:
    """The position of the option the old E2 report approved in a report area (``Review.approved``): the first one
    with that text (exactly, then ignoring case, spaces and line breaks) that is neither blank nor replaced."""
    if not area.get("approved"):
        return None
    opts = list(enumerate(area.get("options", [])))
    idx = [k for k, o in opts if o.get("text") == area["approved"]]
    idx = idx or [k for k, o in opts if _norm(o.get("text"), True) == _norm(area["approved"], True)]
    idx = [k for k in idx if not _blank(opts[k][1]) and not _replaced(opts[k][1])]
    return idx[0] if idx else None


def _unshippable(o: dict) -> str:
    return ("blank render" if _blank(o) else "replaced by newer options: pick again" if _replaced(o)
            else "keeps the English" if str(o.get("text") or "").lower().startswith("keep") else "")


def recipe_problems(sources: list[dict]) -> str:
    """Why picked E2 options cannot ship by their recipes in git (tools/image_picks.py ``problem``: no clean base, the
    option's text changed, replaced, keeps the English); "" when they can."""
    _tool_modules()
    import image_picks  # noqa: PLC0415

    whys = [f"{s['region']}: {w}" for s in sources
            if (w := image_picks.problem(image_picks.Pick(s["region"], s["option"], s["text"], s["recipe"])))]
    return "; ".join(whys)


def pick_sources(card: dict, choice: dict, data: dict) -> tuple[list[dict], str | None]:
    """(the E2 recipe options a pick ships: ``{"region", "recipe", "option", "text"}`` per E2 recipe of the card, a
    note when it cannot ship). The picked option and its counterpart on each other source area (``pick_siblings``:
    the other seasons and controllers). A region lettered by two recipes (a sign and its label) is one card and one
    pick: the other recipe ships the option the old E2 report approved (``e2_approved_option``), else the card does
    not ship. Only E2 renders ship (their recipes rebuild them); a blank, replaced or keep-the-English option does
    not."""
    if choice.get("page") != "E2":
        return [], f"a pick on the {choice.get('page')} page: only E2 renders have a recipe that ships"
    loc = e2_locations(data)
    out = []
    for sb in pick_siblings(card, choice):
        hit = loc.get(sb["file"])
        if hit is None:
            return [], f"{sb['file']} is not in the E2 report"
        region, n, j, o = hit
        if why := _unshippable(o):
            return [], f"{sb['file']}: {why}"
        src = {"region": region, "recipe": n, "option": j, "text": o.get("text") or ""}
        if src not in out:
            out.append(src)
    # the other recipes of the same regions
    regions = {s["region"] for s in out}
    have = {(s["region"], s["recipe"]) for s in out}
    seen: dict[str, int] = {}
    for a in ((data["pages"].get("E2") or {}).get("report") or {}).get("areas", []):
        n = seen.get(a.get("region"), 0)
        seen[a.get("region")] = n + 1
        if a.get("region") not in regions or (a["region"], n) in have:
            continue
        j = e2_approved_option(a)
        if j is None:
            return [], f"{a['region']} has a second text (recipe {n}) with no picked or approved option"
        o = a["options"][j]
        if why := _unshippable(o):
            return [], f"{a['region']} recipe {n}: {why}"
        out.append({"region": a["region"], "recipe": n, "option": j, "text": o.get("text") or ""})
    return out, None


def png_size(path: Path) -> tuple[int, int] | None:
    """Width and height from a PNG's header (no Pillow: the review tool runs without it)."""
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


SEASON_RE = re.compile(r"(?<=/)(spring|summer|fall|winter)_")
PICK_ROLES = ("candidate", "shipped")  # the Estonian renders an owner can pick from


def region_label(g: dict, regs: list[dict]) -> str:
    """How a source area is told apart from the card's other copies: its season, its sheet, or its place."""
    if len(regs) == 1:
        return "source area"
    m = SEASON_RE.search(g["asset"])
    if m and len({x["asset"] for x in regs}) > 1:
        return m[1]
    if len({x["asset"] for x in regs}) > 1:
        return g["asset"].split("/")[-1]
    return f"at {g['rect'][0]},{g['rect'][1]}"


def source_areas(regs: list[dict], groups: list[dict], *, in_pack: bool, pack: Path | None, clean_dir: Path | None,
                 region_patch: dict[str, list[str]], sheet_load: dict[str, str], choice: dict | None,
                 files: PageFiles | None = None) -> list[dict]:
    """One entry per source area (inventory region) of a card, in the order the owner reads them: ``original``
    (the English crop), ``clean`` (clean bases: the clean page's main base first, then alternative bases; else
    ``<images>/clean/<region>.png``), ``alternatives`` (every Estonian render of it on the phase pages, newest
    page first, with ``state``: in pack | picked | approved on E2) and ``active`` (what is in the pack, else what
    the owner picked)."""
    out = []
    first = regs[0]["id"]
    for g in regs:
        gid = g["id"]
        mine = [gr for gr in groups if gid in gr["regions"] or (not gr["regions"] and gid == first)]
        original = _img("crops", g["crops"]["en"], "English", scale=4) if g.get("crops", {}).get("en") else None
        clean = []
        for gr in sorted(mine, key=lambda gr: (gr["page"] != "clean", gr["alt"])):
            for i in gr["images"]:
                if i["role"] == "clean" and i["src"] and not any(c["src"] == i["src"] for c in clean):
                    label = ("alternative base" if gr["alt"] else "clean base" if gr["page"] == "clean" else
                             f"base used on {gr['page']}")
                    clean.append(dict(i, label=label, page=gr["page"]))
        stem = gid.replace("/", "_")
        if not clean and clean_dir and (clean_dir / f"{stem}.png").is_file():
            clean.append(_img("clean", f"{stem}.png", "clean base", scale=4))
        alts = []
        for gr in mine:
            for i in gr["images"]:
                if i["role"] not in PICK_ROLES or any(a["page"] == gr["page"] and a["file"] == i["file"] for a in alts):
                    continue
                picked = (bool(choice) and choice.get("page") == gr["page"] and choice.get("file") == i["file"]
                          and not i.get("blank"))
                state = ("picked" if picked else "archived" if i.get("archived") else
                         "approved on E2" if i.get("approved") else "shipped render" if i["role"] == "shipped" else "")
                alts.append(dict(i, page=gr["page"], anchor=gr["anchor"], state=state, picked=picked))
        active = []
        if in_pack:
            for f in dict.fromkeys(region_patch.get(gid, [])):
                if pack and (pack / f).is_file():
                    active.append(_img("pack", f, "in pack", scale=4, native=True, state="in pack"))
            load = sheet_load.get(g["asset"])
            size = png_size(pack / load) if pack and load else None
            if size and g.get("rect"):
                active.append(_img("pack", load, "in pack", scale=4, native=True, state="in pack",
                                   crop=list(g["rect"]), sheet=list(size)))
            if not active:  # the pack is not built on this machine: the newest render of what shipped
                shipped = [a for a in alts if a["role"] == "shipped" and a["src"]]
                if shipped:
                    shipped[0]["state"] = "in pack"
                    active.append(dict(shipped[0], label="in pack (shipped render)"))
        if not active:
            active = [dict(a, label=a["state"]) for a in alts if a["picked"] and a["src"]] or \
                     [dict(a, label=a["state"]) for a in alts if a["state"] == "approved on E2" and a["src"]]
        if not active and choice and gid == first and not any(a["picked"] for a in alts):
            img = (page_img(files, choice.get("page"), choice.get("file"), "picked", state="picked") if files else
                   _img(f"page/{choice.get('page')}", choice.get("file"), "picked", state="picked"))
            if img["src"]:
                active.append(img)
        out.append({"region": gid, "asset": g["asset"], "label": region_label(g, regs), "original": original,
                    "clean": clean, "active": active, "alternatives": alts})
    return out


def page_rank(page: str) -> int | None:
    """How old a phase page's round is (0: the newest, ``PAGE_ORDER``); None for a page not in the list (never
    superseded by, and never superseding, another page)."""
    return PAGE_ORDER.index(page) if page in PAGE_ORDER else None


def current_page(groups: list[dict], restarted: tuple = ()) -> str | None:
    """The newest round of a card: the newest known page with an Estonian render of it, else the newest page that
    shows it at all. The ``restarted`` pages (a card the owner restarted, see ``superseded_by``) never count."""
    for want in (lambda g: any(i.get("role") in PICK_ROLES for i in g["images"]), lambda g: True):
        ranked = sorted((page_rank(g["page"]), g["page"]) for g in groups
                        if page_rank(g["page"]) is not None and g["page"] not in restarted and want(g))
        if ranked:
            return ranked[0][1]
    return None


def mark_after_pick(areas: list[dict], choice: dict | None, dec: dict | None, files: "PageFiles") -> None:
    """Set ``after_pick`` on every alternative whose file was written after the owner's pick (``dec["created"]``,
    UTC): options made later, e.g. on a new clean base, that the owner has not chosen against."""
    if not choice or not dec or not dec.get("created"):
        return
    from datetime import datetime, timezone  # noqa: PLC0415

    try:
        at = datetime.fromisoformat(str(dec["created"]).replace(" ", "T")).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return
    for a in areas:
        for i in a["alternatives"]:
            p = files.path(i.get("page"), i.get("file")) if i.get("src") else None
            try:
                i["after_pick"] = p is not None and int(p.stat().st_mtime) > at  # created: whole seconds
            except OSError:
                i["after_pick"] = False


def mark_superseded(areas: list[dict], settled: bool, restarted: tuple = ()) -> None:
    """Set ``superseded`` on every alternative of a card's source areas (the Images tab hides them unless "Include
    old rounds" is on; ``sdvet.images_prune`` archives their files). An option is superseded when it belongs to an
    older round (page) than the newest round with a render of that source area, or when the card is already
    settled (picked, approved on E2 or in the pack) and it is not the picked, approved or shipped one (an option of a
    round newer than the settling one that was made after the pick, ``after_pick`` from ``mark_after_pick``, stays
    pickable: a new clean base or new options the owner has not seen yet), or when its
    recipe replaced it (``replaced``: the owner asked for a change; a pick of a replaced option does not settle the
    card). Pages not in ``PAGE_ORDER`` are never superseded by round. For a card the owner restarted, every option on
    the ``restarted`` pages is superseded too, and those pages do not count as the newest round. Blank renders are
    never pickable either way. An option whose file is archived (``archived``, no ``src``) is always superseded
    unless it is the pick."""
    for a in areas:
        ranks = [page_rank(i["page"]) for i in a["alternatives"]]
        newest = min((r for i, r in zip(a["alternatives"], ranks)
                      if r is not None and i["page"] not in restarted and not i.get("archived")), default=None)
        # the round that settled the card (its picked, approved or shipped option): options of a NEWER round were
        # made after it (the owner asked for more, or a clean base was redone) and stay pickable
        settled_at = min((r for i, r in zip(a["alternatives"], ranks) if r is not None and i.get("state")),
                         default=None)
        for i, r in zip(a["alternatives"], ranks):
            older = i["page"] in restarted or (r is not None and newest is not None and r > newest)
            newer_than_pick = r is not None and settled_at is not None and r < settled_at and i.get("after_pick")
            i["superseded"] = ((older or (settled and not newer_than_pick) or bool(i.get("replaced")))
                               and not i.get("state")) or \
                (bool(i.get("archived")) and not i.get("picked"))


def family_key(label: str) -> str:
    """The label without its qualifiers: "Gold letter on coin icon (small)" and "... (MobileAtlas)" are one thing,
    "SquidFest sign, word 1" and "word 2" too."""
    k = re.sub(r"\s*\(.*$", "", label or "").strip().lower()
    k = re.sub(r",\s*word \d+$", "", k)
    return re.sub(r"-[a-z0-9]$", "", k)


def assign_families(cards: list[dict]) -> None:
    """Cards that are variants of one thing get one ``family`` (the first card's id) and ``family_label``: the
    same label without its qualifiers (duplicates and parts: coin icons, weekday names, hint panels), or the same
    place on the seasonal sheets (spring/summer/fall/winter)."""
    parent = {c["id"]: c["id"] for c in cards}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    seen: dict[str, str] = {}
    for c in cards:
        keys = [f"label:{family_key(c['label'])}"] if family_key(c["label"]) else []
        keys += [f"place:{SEASON_RE.sub('', g)}" for g in c["regions"] if SEASON_RE.search(g)]
        for k in keys:
            if k in seen:
                parent[find(c["id"])] = find(seen[k])
            else:
                seen[k] = c["id"]
    order = {c["id"]: i for i, c in enumerate(cards)}
    members: dict[str, list[dict]] = {}
    for c in cards:
        members.setdefault(find(c["id"]), []).append(c)
    for ms in members.values():
        fid = min(ms, key=lambda c: order[c["id"]])["id"]
        lbl = (ms[0]["label"] or ms[0]["title"]) if len(ms) == 1 else (
            re.sub(r"\s*\(.*$", "", ms[0]["label"] or "").strip() or ms[0]["title"])
        for c in ms:
            c["family"], c["family_label"], c["family_size"] = fid, lbl, len(ms)


def counts(cards: list[dict]) -> dict:
    c = Counter(card["status"] for card in cards)
    return {s: c.get(s, 0) for s in STATUSES}


# --- decisions.json -------------------------------------------------------------------------------------------


def _card_for_key(key: str, cards: list[dict]) -> str | None:
    for c in cards:
        if key == c["id"] or key in c["regions"] or (c["label"] and key == c["label"]):
            return c["id"]
    return None


def import_decisions(fb: Feedback, path: Path, cards: list[dict]) -> int:
    """Copy decisions.json entries into the DB as closed decision rows (reviewer ``decisions.json``); an entry
    already imported with the same content, or written by ``write_decisions``, is skipped. Returns how many."""
    data = _load_json(path, {}) or {}
    seen = {json.dumps(r["meta"], sort_keys=True, ensure_ascii=False) for r in fb.all()
            if r["reviewer"] == IMPORTED and r["meta"]}
    n = 0
    for key, d in (data.get("decisions") or {}).items():
        if not isinstance(d, dict) or d.get("feedback_id"):
            continue
        meta = {"key": key, "entry": d}
        if json.dumps(meta, sort_keys=True, ensure_ascii=False) in seen:
            continue
        area = _card_for_key(key, cards)
        if area is None:
            continue
        action = {"translate": "approve", "keep": "keep", "pending": "pending"}.get(d.get("action"), "approve")
        created = str(d.get("decided") or "")[:10] or now()
        fb.add(area, action, text=d.get("text") if action != "keep" else d.get("note"), reviewer=IMPORTED,
               meta=meta, created=created, resolved=now(), resolved_by=IMPORTED, resolution="in decisions.json")
        n += 1
    return n


def write_decisions(fb: Feedback, path: Path, cards: list[dict]) -> int:
    """Write the review tool's newest approve/keep per area into decisions.json (the image tools read it): keyed
    like the area's existing entry (else its card id), with label, text, action (translate|keep), note, decided,
    and ``feedback_id``. Entries are never removed; a backup ``decisions.json.bak-<date>`` is made first each day.
    Returns the number of entries changed."""
    data = _load_json(path, None)
    if data is None:
        data = {"_doc": "Owner decisions per image area (see tools/image_sheet.py); written by sdvet.review.images "
                        "from the review tool's DB.", "decisions": {}}
    decs = data.setdefault("decisions", {})
    by_area = fb.by_area()
    changed = 0
    for c in cards:
        d = latest_decision(by_area.get(c["id"], []))
        if not d or d["reviewer"] == IMPORTED or d["action"] not in ("approve", "keep"):
            continue
        key = next((k for k in [c["id"], *c["regions"], c["label"]] if k in decs), c["id"])
        old = decs.get(key) or {}
        if old.get("feedback_id") == d["id"]:
            continue
        entry = {"label": old.get("label") or c["label"] or c["title"],
                 "text": (d["text"] or "") if d["action"] == "approve" else old.get("text", ""),
                 "action": "translate" if d["action"] == "approve" else "keep",
                 "note": ("review tool" + (f": approved {d['choice'].get('page')} {d['choice'].get('file')}"
                                           if d.get("choice") else "")
                          + (f"; {d['meta'].get('comment')}" if d.get("meta") and d["meta"].get("comment") else "")),
                 "decided": str(d["created"])[:10], "feedback_id": d["id"]}
        decs[key] = entry
        changed += 1
    if changed:
        if path.exists():
            bak = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%d')}")
            if not bak.exists():
                shutil.copy2(path, bak)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    return changed


# --- the service the server calls -----------------------------------------------------------------------------


class Images:
    """The Images tab's API over one DB connection (``sdvet.db.Store.db``) and an ``ImageSet``."""

    def __init__(self, db, imageset: ImageSet, sync_decisions: bool = True, content: Path | None = None):
        self.fb = Feedback(db)
        self.content_dir = content  # the unpacked game content (default: sdvet.paths.find_content)
        self.set = imageset
        self.sync = sync_decisions and imageset.images is not None
        self.imported = 0
        # called after every saved feedback that can change an area's status (the server re-syncs the image rows of
        # the translations DB, sdvet.images_sync); its result is returned as ``synced``
        self.after_save = None
        # approved fingerprints live in the DB (issue #83); a DB without them is seeded once from the committed file,
        # so the first approval does not drop the rest from the next export
        from sdvet import image_fingerprints as fp  # noqa: PLC0415

        self.fps_imported = 0
        if not fp.db_load(db) and imageset.approved.is_file():
            self.fps_imported = fp.import_json(db, imageset.approved)["added"]
        if self.sync:
            try:
                self.imported = import_decisions(self.fb, imageset.images / "decisions.json", self.cards(raw=True))
            except OSError:
                pass

    def data(self) -> dict:
        """The image set's files with the approved fingerprints from the DB (never the repo's file)."""
        from sdvet import image_fingerprints as fp  # noqa: PLC0415

        return dict(self.set.load(), approved_fps=fp.db_load(self.fb.db))

    def cards(self, raw: bool = False) -> list[dict]:
        return build_cards(self.data(), {} if raw else self.fb.by_area())

    def listing(self, **filters) -> dict:
        data = self.data()
        cards = self.cards()
        out = filter_cards(cards, **filters)
        return {"counts": counts(cards), "total": len(cards), "status_text": STATUS_TEXT, "notes": data["notes"],
                "pages": sorted(data["pages"], key=lambda p: (PAGE_ORDER.index(p) if p in PAGE_ORDER else 99, p)),
                "page_files": {n: pg["path"].name for n, pg in data["pages"].items()},
                "cards": out}

    def open_feedback(self) -> list[dict]:
        return open_items(self.cards())

    def decisions(self) -> dict:
        """decisions.json as the image tools read it (the server keeps it in step with the DB)."""
        if self.set.images is None:
            return {"decisions": {}}
        return _load_json(self.set.images / "decisions.json", {"decisions": {}})

    def static(self, rel: str) -> Path | None:
        """The file under ``/img/<rel>``: ``crops/<f>``, ``pack/<f>`` or ``page/<page>/<f>``; None when it is
        not a PNG/HTML/JSON file inside one of those folders."""
        parts = rel.split("/", 2)
        if parts[0] == "page" and len(parts) == 3:
            html_path = self.set.page_paths().get(parts[1])
            base, name = (page_dir(html_path) if html_path else None), parts[2]
        elif len(parts) >= 2 and parts[0] in self.set.roots():
            base, name = self.set.roots()[parts[0]], rel.split("/", 1)[1]
        else:
            return None
        if base is None or Path(name).suffix not in (".png", ".html", ".json"):
            return None
        from urllib.parse import unquote  # noqa: PLC0415

        path = (base / unquote(name)).resolve()
        try:
            path.relative_to(base.resolve())
        except ValueError:
            return None
        return path if path.is_file() else None

    def save(self, body: dict) -> tuple[int, dict]:
        area, action = body.get("area"), body.get("action")
        if action not in ACTIONS:
            return 400, {"error": f"action must be one of {', '.join(ACTIONS)}"}
        card = next((c for c in self.cards() if c["id"] == area), None)
        if card is None:
            return 404, {"error": f"no image area {area!r}"}
        text = (body.get("text") or "").strip() or None
        choice = body.get("choice")
        if choice is not None and not (isinstance(choice, dict) and choice.get("file")):
            return 400, {"error": "choice must be {page, file, label}"}
        if choice and action == "approve":
            rep = (self.set.load()["pages"].get(str(choice.get("page") or "")) or {}).get("report") or {}
            if any(_blank(o) for a in rep.get("areas", []) for o in a.get("options", [])
                   if o.get("file") == choice.get("file")):
                return 400, {"error": "that render drew no letters (blank): it cannot be picked"}
        if action == "changes" and not text:
            return 400, {"error": "say what to change"}
        if action == "comment" and not text:
            return 400, {"error": "empty comment"}
        meta = None
        if action == "approve":
            if choice:
                choice = choice_identity(card, {k: str(choice.get(k) or "") for k in ("page", "file", "label")},
                                         self.data())
                meta = {"comment": text} if text else None
                text = choice["label"] or text
            elif not text and not card["texts"].get("decided"):
                return 400, {"error": "approve a candidate or give the text"}
            elif not text:
                text = card["texts"]["decided"]
        parent = body.get("parent")
        fid = self.fb.add(area, action, text=text, choice=choice, parent=int(parent) if parent else None,
                          meta=meta, reviewer=str(body.get("reviewer") or REVIEWER))
        fingerprinted = self.record_fingerprints(card, choice, str(body.get("reviewer") or REVIEWER)) \
            if action == "approve" else {"changed": [], "missing": []}
        picks = None
        if action not in ("comment", "reply"):
            try:  # the picks that ship follow the newest decision (sdvet.pick_store)
                picks = self.sync_picks()
            except Exception as e:  # noqa: BLE001 - the feedback is saved; `sync-picks` catches up
                picks = {"error": f"picks not synced: {e}"}
        written = 0
        if self.sync and action in ("approve", "keep"):
            written = write_decisions(self.fb, self.set.images / "decisions.json", self.cards())
        synced = None
        if self.after_save is not None and action != "comment":
            try:
                synced = self.after_save()
            except Exception as e:  # noqa: BLE001 - the feedback is saved; the mirror catches up at the next sync
                synced = {"error": f"image rows not synced: {e}"}
        card = next(c for c in self.cards() if c["id"] == area)
        return 200, {"saved": fid, "decisions_written": written, "card": card, "synced": synced, "picks": picks,
                     "fingerprints_approved": fingerprinted["changed"], "fingerprints_missing": fingerprinted["missing"]}

    def record_fingerprints(self, card: dict, choice: dict | None, by: str, day: str | None = None,
                            only_missing: bool = False, write: bool = True) -> dict[str, list[str]]:
        """Store the approved fingerprints of what the owner approved or picked (issue #81) in the DB (table
        ``image_fingerprints``, issue #83; ``sdvet.export_translations`` writes the file): the card's packaged pieces
        when the approval is of the image in the pack (no choice, or a pick of a packaged file), else one fingerprint
        for every piece the card covers, from the picked page render (``pick_fingerprints``: the report's, or worked
        out from the render; the other seasons' copies too). Returns ``changed`` (the piece keys whose approved
        fingerprint changed) and ``missing`` (pieces it could not work out). ``only_missing`` (the backfill): a key
        the DB already has is only replaced when its approval is older than ``day`` (the pick's)."""
        from sdvet import image_fingerprints as fp  # noqa: PLC0415

        data = self.set.load()
        approved = fp.db_load(self.fb.db)
        built = data.get("built_fps") or {}
        files = {x["file"] for x in card.get("fingerprints") or []}
        changed: list[str] = []
        missing: list[str] = []

        def newer(k: str) -> bool:
            old = approved.get(k)
            return not only_missing or old is None or (day is not None and str(old.get("approved") or "") < day)

        if choice is not None and choice.get("page") == "staging":  # approve the staged rebuild (make_textures)
            staged = data.get("staged_fps") or {}
            keys = [x["key"] for x in card.get("fingerprints") or [] if x.get("staged") and x["key"] in staged
                    and (not choice.get("file") or x["file"] == choice["file"]) and newer(x["key"])]
            changed = fp.approve(approved, staged, keys, by, day)
        elif choice is None or choice.get("file") in files or choice.get("page") == "pack":
            keys = [x["key"] for x in card.get("fingerprints") or [] if x["key"] in built and newer(x["key"])]
            changed = fp.approve(approved, built, keys, by, day)
        elif choice.get("page"):
            got, missing = pick_fingerprints(card, choice, data, self.content())
            for k, v in got.items():
                if newer(k) and fp.approve_fingerprint(approved, k, v, by, card=card["id"], day=day):
                    changed.append(k)
        if changed and write:
            fp.db_store(self.fb.db, approved, changed)
        return {"changed": changed, "missing": missing}

    def content(self) -> Path | None:
        """The unpacked game content (the English sheets ``render_fingerprint`` needs), or None."""
        from sdvet import paths  # noqa: PLC0415

        c = paths.find_content(self.content_dir)
        return c if c is not None and c.is_dir() else None

    def backfill_fingerprints(self, dry_run: bool = False) -> dict:
        """Store the fingerprints the open picks should have stored (a pick made before every piece of a card got
        one: an older page's option, the other seasons' copies). Every card whose newest decision is an open pick of
        a render is run through ``record_fingerprints`` again with the pick's date: only keys the DB lacks, or holds
        from an older approval, are written. ``dry_run`` writes nothing."""
        out = {"picks": 0, "changed": {}, "missing": {}}
        for c in self.cards():
            d = latest_decision(c["feedback"])
            if not d or not d["open"] or d["action"] != "approve" or not d.get("choice") \
                    or d.get("reviewer") == IMPORTED:
                continue
            out["picks"] += 1
            res = self.record_fingerprints(c, d["choice"], d.get("reviewer") or REVIEWER,
                                           day=str(d["created"])[:10], only_missing=True, write=not dry_run)
            if res["changed"]:
                out["changed"][c["id"]] = res["changed"]
            if res["missing"]:
                out["missing"][c["id"]] = res["missing"]
        return out

    def resolve_picks(self, old_pages: Path | None = None, dry_run: bool = False) -> list[dict]:
        """Re-resolve every card's newest pick against the pages as they are now and store what it resolves to
        (``resolve_choice``), with its identity (source area, page area, the report's fingerprints), so later page
        rebuilds cannot move it. ``old_pages``: the folder of the pages the picks were made on (the previews folder
        holding ``<page>/index.html``, or that page folder itself); the old file's page area gives the true source
        area and text, and its report the fingerprints, of a pick stored with a file name only. Returns one row per
        pick: card, page, old and new file, ``check`` (same | differs: the new render's fingerprints against the old
        one's; unknown without them), ``stored`` (the DB row was updated)."""
        data = self.data()
        rows = []
        for c in self.cards():
            d = latest_decision(c["feedback"])
            ch = d.get("choice") if d and d.get("reviewer") != IMPORTED else None
            if not ch or ch.get("page") in ("pack", "staging") or not ch.get("page"):
                continue
            ident, note = dict(ch), ""
            old_fp = ch.get("fingerprints")
            if old_pages is not None:
                root = old_pages.expanduser()
                html_path = root / "index.html" if (root / "index.html").is_file() else root / ch["page"] / "index.html"
                if html_path.is_file():
                    man = page_manifest(ch["page"], html_path)
                    area = next((a for a in man["areas"] if any(i.get("file") == ch.get("file")
                                                               for i in a.get("images", []))), None)
                    if area is None:
                        note = f"{ch.get('file')} is not on the old page"
                    else:
                        img = next(i for i in area["images"] if i.get("file") == ch.get("file"))
                        regs = [g for g in area.get("regions", []) if g in c["regions"]]
                        if area.get("regions") and not regs:
                            note = "the old file belonged to another card"
                        ident["label"] = img.get("label") or ident.get("label")
                        if regs:
                            ident["region"] = regs[0]
                    rep = _load_json(html_path.parent / "report.json", {}) or {}
                    old_fp = next((o.get("fingerprints") for a in rep.get("areas", []) for o in a.get("options", [])
                                   if isinstance(o, dict) and o.get("file") == ch.get("file")), None) or old_fp
                    if old_fp:
                        ident["fingerprints"] = old_fp
                else:
                    note = f"no old page at {html_path}"
            if ident.get("region"):  # known source area: resolve by fingerprints, then its text there (a file name
                ident.pop("file", None)  # from an older numbering may now be another option)
            new, lost = resolve_choice(ident, c["images"]["groups"], data)
            new.pop("was", None)
            new_fp = report_fps(data, ch["page"]).get(new.get("file") or "") or None
            check = ("unknown" if not (old_fp and new_fp) else "same" if old_fp == new_fp else "differs")
            if new_fp:
                new["fingerprints"] = new_fp
            row = {"card": c["id"], "feedback": d["id"], "page": ch["page"], "old": ch.get("file"),
                   "new": None if lost else new.get("file"), "region": new.get("region"), "label": new.get("label"),
                   "check": check, "note": lost or note, "stored": False}
            if not lost and new != ch and not dry_run:
                with self.fb.db:
                    self.fb.db.execute("UPDATE image_feedback SET choice=? WHERE id=?",
                                       (json.dumps(new, ensure_ascii=False), d["id"]))
                row["stored"] = True
            rows.append(row)
        return rows

    def sync_picks(self, dry_run: bool = False, refresh: bool = False) -> dict:
        """Keep the table ``image_picks`` (sdvet.pick_store) to the cards whose newest decision is a pick of an E2
        render, with no open change request, whose options the recipes in git can ship (``recipe_problems``): each
        card's row holds the recipe options its pick resolves to (``pick_sources``). A card whose row was made from its
        newest decision keeps it (a later page rebuild cannot move it) unless ``refresh`` or its recipe changed; every
        other card's row is (re)made, or dropped when the card no longer has such a pick. Returns {"stored", "kept", "dropped", "skipped": {card: why}}; ``dry_run`` writes nothing."""
        from sdvet import pick_store  # noqa: PLC0415

        db = self.fb.db
        have = pick_store.db_load(db)
        data = self.data()
        out: dict = {"stored": [], "kept": [], "dropped": [], "skipped": {}}
        want = set()
        for c in self.cards():
            d = latest_decision(c["feedback"])
            ch = d.get("choice") if d and d["action"] == "approve" else None
            if not ch or ch.get("page") in ("pack", "staging") or not ch.get("page"):
                continue
            if any(x["action"] == "changes" and x["open"] for x in c["feedback"]):
                out["skipped"][c["id"]] = "an open change request"
                continue
            if c["id"] in have and have[c["id"]].get("feedback") == d["id"] and not refresh \
                    and not recipe_problems(have[c["id"]]["sources"]):
                want.add(c["id"])
                out["kept"].append(c["id"])
                continue
            ch, lost = resolve_choice(ch, c["images"]["groups"], data)
            sources, why = ([], lost) if lost else pick_sources(c, ch, data)
            if sources and (why := recipe_problems(sources)):
                sources = []
            if not sources:
                out["skipped"][c["id"]] = why
                continue
            want.add(c["id"])
            out["stored"].append({"card": c["id"], "sources": sources})
            if not dry_run:
                pick_store.db_store(db, c["id"], sources, d["id"], str(d["created"])[:10], d.get("reviewer"))
        for card in sorted(set(have) - want):
            out["dropped"].append(card)
            if not dry_run:
                pick_store.db_delete(db, card)
        return out

    def import_e2_approvals(self, dry_run: bool = False) -> dict:
        """Make a pick of every card approved only through the old E2 report (``Review.approved`` in the E2 recipes:
        the Images tab shows that render as "approved on E2"): an ``approve`` with the approved render as its
        ``choice`` (reviewer ``E2_IMPORT``), stored like a pick in the tab (fingerprints included), so it ships. A
        card whose regions name different approved renders, or none, is ambiguous and left alone. Returns
        {"picked": [{card, file, label}], "ambiguous": {card: why}}; ``dry_run`` writes nothing."""
        out: dict = {"picked": [], "ambiguous": {}}
        for c in self.cards():
            d = latest_decision(c["feedback"])
            if c["status"] != "approved" or (d and d.get("choice")) or not c["texts"].get("approved"):
                continue
            hits = [(a, i) for a in c.get("areas") or [] for i in a["alternatives"]
                    if i.get("page") == "E2" and i.get("state") == "approved on E2"]
            # one approved render per page area (a region lettered by two recipes has two areas: both ship)
            per_area = Counter((id(a), i.get("anchor")) for a, i in hits)
            if not hits:
                out["ambiguous"][c["id"]] = "no approved render on the E2 page"
                continue
            if any(n > 1 for n in per_area.values()):
                out["ambiguous"][c["id"]] = ("several approved renders: "
                                             + "; ".join(f"{a['region']}: {i['label']} ({i['file']})" for a, i in hits))
                continue
            _a, i = hits[0]
            out["picked"].append({"card": c["id"], "file": i["file"], "label": i["label"]})
            if not dry_run:
                code, res = self.save({"area": c["id"], "action": "approve", "reviewer": E2_IMPORT,
                                       "choice": {"page": "E2", "file": i["file"], "label": i["label"]}})
                if code != 200:
                    out["ambiguous"][c["id"]] = f"not saved: {res.get('error')}"
                    out["picked"].pop()
        return out

    def resolve(self, body: dict) -> tuple[int, dict]:
        try:
            fid = int(body.get("id"))
        except (TypeError, ValueError):
            return 400, {"error": "id must be a number"}
        by = str(body.get("by") or "").strip()
        if not by:
            return 400, {"error": "by: who resolves it"}
        if not self.fb.resolve(fid, by, body.get("note")):
            return 404, {"error": f"no open feedback {fid}"}
        return 200, {"resolved": fid}

    def reply(self, body: dict) -> tuple[int, dict]:
        area, text, by = body.get("area"), (body.get("text") or "").strip(), str(body.get("by") or "").strip()
        if not text or not by:
            return 400, {"error": "text and by are needed"}
        if not any(c["id"] == area for c in self.cards()):
            return 404, {"error": f"no image area {area!r}"}
        fid = self.fb.add(area, "reply", text=text, reviewer=by, parent=body.get("parent"))
        return 200, {"saved": fid}


def filter_cards(cards: list[dict], status: str = "", sheet: str = "", phase: str = "", open: str = "",
                 q: str = "", since: str = "") -> list[dict]:
    """``since``: only cards that are new, changed, changed upstream or removed since the last release."""
    q = q.lower().strip()
    out = []
    for c in cards:
        if since and (not c.get("release") or c["release"]["category"] == "unchanged"):
            continue
        if status and c["status"] not in status.split(","):
            continue
        if sheet and sheet not in c["assets"]:
            continue
        if phase and phase not in c["phases"]:
            continue
        if open and not c["open"]:
            continue
        if q:
            hay = " ".join([c["id"], c["title"], *c["regions"], *(str(v) for v in c["texts"].values() if v),
                            *(str(a) for a in c["texts"]["alternatives"]),
                            *(x.get("text") or "" for x in c["feedback"])]).lower()
            if q not in hay:
                continue
        out.append(c)
    return out


def open_items(cards: list[dict]) -> list[dict]:
    """Open feedback per area, for the image agents."""
    out = []
    for c in cards:
        items = [x for x in c["feedback"] if x["open"] and x["reviewer"] != IMPORTED]
        if not items:
            continue
        out.append({"area": c["id"], "title": c["title"], "regions": c["regions"], "status": c["status"],
                    "texts": c["texts"],
                    "pages": [{"page": g["page"], "anchor": g["anchor"]} for g in c["images"]["groups"]],
                    "items": [{k: x[k] for k in ("id", "action", "text", "choice", "reviewer", "created", "parent")}
                              for x in items],
                    "thread": [{k: x[k] for k in ("id", "action", "text", "reviewer", "created", "resolved",
                                                  "resolution")} for x in c["feedback"]]})
    return out


# --- CLI ------------------------------------------------------------------------------------------------------


def _remote(url: str, path: str, body: dict | None = None):
    req = urllib.request.Request(url.rstrip("/") + path, json.dumps(body).encode() if body is not None else None,
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.review.images", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--db", type=Path, help="master DB (default: ask the server at --url)")
        p.add_argument("--url", default=os.environ.get("SDVET_REVIEW_URL"),
                       help="review tool URL (default $SDVET_REVIEW_URL)")
        p.add_argument("--images", type=Path, help="image folder with inventory.json (default ~/sdvet/images or "
                                                   "~/sdvet/work/images)")
        p.add_argument("--pages", type=Path, nargs="*", help="folders with the phase pages (default <images>/previews)")
        p.add_argument("--textures", type=Path, help="pack_assets/textures.json")
        return p

    ex = common(sub.add_parser("export", help="feedback per area as JSON"))
    ex.add_argument("--open", action="store_true", help="only areas with open feedback (default: every card)")
    common(sub.add_parser("status", help="counts per status"))
    rs = common(sub.add_parser("resolve", help="close a feedback item"))
    rs.add_argument("id", type=int)
    rs.add_argument("--by", required=True)
    rs.add_argument("--note")
    rp = common(sub.add_parser("reply", help="answer in an area's thread"))
    rp.add_argument("area")
    rp.add_argument("text")
    rp.add_argument("--by", required=True)
    common(sub.add_parser("import-decisions", help="copy decisions.json into the DB"))
    common(sub.add_parser("decisions-json", help="write the DB's decisions into decisions.json"))
    rp2 = common(sub.add_parser("resolve-picks", help="re-resolve the picks after a page rebuild and store them"))
    rp2.add_argument("--old-pages", type=Path, help="the pages the picks were made on (previews folder or page folder)")
    rp2.add_argument("--dry-run", action="store_true", help="only list what each pick resolves to")
    sp = common(sub.add_parser("sync-picks", help="keep the table of picks that ship (image_picks) to the decisions"))
    sp.add_argument("--refresh", action="store_true", help="resolve every pick again, also the stored ones")
    sp.add_argument("--dry-run", action="store_true", help="only list what would be stored or dropped")
    ie = common(sub.add_parser("import-e2-approvals",
                               help="make a pick of every card approved only through the old E2 report"))
    ie.add_argument("--content", type=Path, help="unpacked game content (default $SDVET_CONTENT or a usual place)")
    ie.add_argument("--dry-run", action="store_true", help="only list the picks it would make and the ambiguous cards")
    bf = common(sub.add_parser("backfill-fingerprints", help="store the fingerprints the open picks lack"))
    bf.add_argument("--content", type=Path, help="unpacked game content (default $SDVET_CONTENT or a usual place)")
    bf.add_argument("--dry-run", action="store_true", help="only list what would be stored")
    a = ap.parse_args(argv)

    if a.db is None:
        if not a.url:
            raise SystemExit("give --db or --url (or set SDVET_REVIEW_URL)")
        if a.cmd == "export":
            res = _remote(a.url, "/api/images/feedback" + ("?open=1" if a.open else ""))
        elif a.cmd == "status":
            res = _remote(a.url, "/api/images?limit=0")["counts"]
        elif a.cmd == "resolve":
            res = _remote(a.url, "/api/images/resolve", {"id": a.id, "by": a.by, "note": a.note})
        elif a.cmd == "reply":
            res = _remote(a.url, "/api/images/reply", {"area": a.area, "text": a.text, "by": a.by})
        else:
            raise SystemExit(f"{a.cmd} needs --db")
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return

    from sdvet.db import Store  # noqa: PLC0415

    store = Store(a.db.expanduser())
    imgs = Images(store.db, ImageSet(a.images, a.pages, a.textures), sync_decisions=False,
                  content=getattr(a, "content", None))
    cards = imgs.cards()
    dpath = imgs.set.images / "decisions.json" if imgs.set.images else None
    if a.cmd == "export":
        res = open_items(cards) if a.open else [
            {k: c[k] for k in ("id", "title", "regions", "status", "why", "texts", "feedback")} for c in cards]
    elif a.cmd == "status":
        res = counts(cards)
    elif a.cmd == "resolve":
        res = imgs.resolve({"id": a.id, "by": a.by, "note": a.note})[1]
    elif a.cmd == "reply":
        res = imgs.reply({"area": a.area, "text": a.text, "by": a.by})[1]
    elif a.cmd == "resolve-picks":
        res = imgs.resolve_picks(a.old_pages, dry_run=a.dry_run)
    elif a.cmd == "sync-picks":
        res = imgs.sync_picks(dry_run=a.dry_run, refresh=a.refresh)
    elif a.cmd == "import-e2-approvals":
        res = imgs.import_e2_approvals(dry_run=a.dry_run)
        if not a.dry_run:
            res["sync_picks"] = imgs.sync_picks()
    elif a.cmd == "backfill-fingerprints":
        res = imgs.backfill_fingerprints(dry_run=a.dry_run)
        res["content"] = str(imgs.content()) if imgs.content() else None
        if res["content"] is None:
            res["note"] = "no game content: pieces without a report fingerprint cannot be worked out (give --content)"
    elif dpath is None:
        raise SystemExit("no image folder: give --images")
    elif a.cmd == "import-decisions":
        res = {"imported": import_decisions(imgs.fb, dpath, imgs.cards(raw=True))}
    else:
        import_decisions(imgs.fb, dpath, imgs.cards(raw=True))
        res = {"written": write_decisions(imgs.fb, dpath, imgs.cards()), "file": str(dpath)}
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
