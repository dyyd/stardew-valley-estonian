"""Proofreading tool: read and fix the Estonian text outside the game.

    uv run python -m sdvet.review.server ~/sdvet/work/strings.db [--port 8770] [--content <unpacked dir>] [--host 127.0.0.1]
                                         [--glyphs src/sdvet/pack_assets/glyphs]

The master copy runs next to the master DB as a systemd user unit with ``--host 0.0.0.0``, so browsers on the home
network open it on port 8770; the default host 127.0.0.1 keeps a private copy local. ``--content`` is the unpacked
game content with ``Fonts/``, for the font check (default: ``$SDVET_CONTENT`` or the first usual place,
``sdvet.paths``); without it a known set of forbidden characters is used.
When the glyph bundle (``--glyphs``, made by tools/make_glyphs.py) exists, the pack ships š ž „ “ ” … – for Font
Smasher players, so the check accepts them (``sdvet.textmode.allowed_chars``).

API (all JSON; the page in ``review.html`` is the only client):

- ``GET /api/nav``: open work per tab for the tab bar every page shows (``nav.js``, issue #112): ``text`` (lines
  not proofread), ``images`` (WIP and deferred areas, null without an image folder), ``consistency`` (groups to
  decide, null until the check has run for the current DB).
- ``GET /api/meta``: groups, characters, score signals, font-check source.
- ``GET /api/tree``: reviewed/total per group, asset and character.
- ``GET /api/list?mode=browse|queue&offset=&limit=&group=&asset=&speaker=&q=&unreviewed=1&flagged=1&grok=1&low=signal:value
  &inconsistent=1&grok_auto=1&stale=1&grouped=1``: a page of rows (game order, or worst first for ``queue``).
  ``stale``: imported translations whose English changed (``sdvet.translations``). ``grok_auto``:
  rows whose shipped text is an automatic Grok edit (each row has ``grok_auto``). ``inconsistent``: rows the
  consistency check (``sdvet.consistency``) reports. ``grouped``: rows with the same masked English (identical
  lines, issue #30) are listed once, with ``copies`` (how many) and ``differ`` (their shipped Estonian differs);
  without it every row is listed, as before.
- ``GET /api/row/<id>``: one row in full: sources, shipped Estonian, checks, Grok suggestion, scores, context,
  ``history`` (every version: engine drafts and review rows, oldest first, who/action/text/when, the shipped one
  marked), ``copies`` (every copy of an identical line, else empty) and ``consistency`` (the row's consistency findings from
  the last check run, or null before one).
- ``GET /api/list?mode=rate``: the calibration sample (issue #12, ``sdvet.review.calibration``; drawn and stored in
  ``calibration_sample`` on first use), in rating order, each row with ``pos``, ``proofread_before`` and ``rating``
  (its newest naturalness/needed_edit, or null). The other filters apply too.
- ``GET /api/calibration``: progress through the sample (``rated`` of ``size``, per group) and the report: per signal
  the mean per naturalness rating and per approve/edit, Spearman against naturalness, ``auc_edit`` (how well sorting by
  the signal lowest first puts needed edits first) and quartiles with edit rates.
- ``GET /api/group/<id>``: every copy of the row's line (asset/key, speaker, shipped Estonian).
- ``GET /api/consistency``: runs the consistency check (cached until the DB changes): summary and row count.

Consistency tab (``sdvet.review.consistency_tab``; page ``/consistency``):

- ``GET /api/consistency/groups?kind=identical|segment&category=&explained=1&dialogue=1&q=``: the inconsistent
  groups (identical lines and recurring segments, ``sdvet.segments``), each with its variants (most common first) and
  places; ``counts`` per category; ``near`` (near duplicates, ranked) and ``candidates`` (recurring phrases).
- ``POST /api/consistency/decide`` ``{"gid", "action": "canonical"|"accept"|"phrase"|"reopen", "text"?, "source"?,
  "reason"?, "dry"?}``: stored in ``consistency_decisions``; ``canonical`` edits every text place as the owner
  (``owner-review``, the usual checks) and asks for an image change on every image place that differs.
- ``POST /api/review`` ``{"id", "action": "approve"|"edit"|"grok"|"revert"|"flag", "text"?, "note"?,
  "review_id"?|"candidate_id"?, "dry"?, "ids"?, "apply_to_group"?}``: saved as reviewer "owner-review" after the
  checks pass (422 with the problems otherwise). ``revert`` stores an earlier version from ``history`` (by its
  review or candidate id) again as an owner edit; history is never deleted.
  ``ids`` (copies of the row's line) or ``apply_to_group: true`` (all copies) saves the same review on each copy as
  its own review row, the text carried over by placeholder id and checked per copy (``copies`` in the answer).
  ``naturalness`` (1-5, not with ``flag``) is a calibration rating, stored on row ``id``'s review with
  ``needed_edit`` (approve 0, edit/Grok/revert 1).

Images tab (issue #73, ``sdvet.review.images``; page ``/images``, ``--images`` folder with inventory.json,
``--pages`` folders with the phase pages, ``--textures`` the pack's textures.json):

- ``GET /api/images?status=&sheet=&phase=&open=1&q=``: ``counts`` per status (all cards), ``cards`` (filtered).
- ``GET /api/images/feedback[?open=1]``: feedback per area (open items only with ``open``), for the image agents.
- ``GET /api/images/decisions``: the decisions.json the image tools read, as the DB has it.
- ``POST /api/images/feedback`` ``{"area", "action": "approve"|"changes"|"keep"|"defer"|"comment", "text"?,
  "choice"?: {"page", "file", "label"}, "parent"?}``: stored as ``owner-review``; approve/keep rewrite decisions.json.
- ``POST /api/images/resolve`` ``{"id", "by", "note"?}`` and ``POST /api/images/reply`` ``{"area", "text", "by"}``.
- Image rows (issue #76): at start, and after every saved Images-tab decision, the image areas' texts are synced
  into the DB as read-only rows of group ``image`` (``sdvet.images_sync``; ``--no-image-sync`` skips it). The
  review API refuses every save on them (403).
- ``GET /img/crops/<file>``, ``/img/pack/<file>``, ``/img/page/<page>/<file>``: the PNGs (and the old pages'
  HTML) from those folders; nothing outside them is served.
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from sdvet import paths
from sdvet.build import GLYPHS, GLYPHS_FILE
from sdvet.db import Store
from sdvet.review.api import PAGE, Review, dumps
from sdvet.review.consistency_tab import ConsistencyTab
from sdvet.review.images import ImageSet, Images
from sdvet.review.images import counts as image_counts

STATIC = {".png": "image/png", ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8"}
IMAGE_FILTERS = ("status", "sheet", "phase", "open", "q", "since")

FILTERS = ("group", "asset", "speaker", "q", "unreviewed", "flagged", "grok", "low", "inconsistent", "grok_auto",
           "stale")


def nav_counts(review: Review, images: Images | None, tab: ConsistencyTab) -> dict:
    """Open work per tab for the tab bar on every page (``nav.js``): text lines not proofread (image rows are
    proofread in the Images tab), image areas that wait for the owner (WIP) and the deferred ones, consistency groups
    to decide (null while the check's cached result is stale: the bar never waits for a fresh check)."""
    t = review.tree()
    out = {"text": {"todo": t["text_total"] - t["text_done"], "total": t["text_total"]}, "images": None,
           "consistency": {"open": tab.open_count()}}
    if images is not None:
        c = image_counts(images.cards())
        out["images"] = {"wip": c["wip"], "deferred": c["deferred"], "total": sum(c.values())}
    return out


def make_handler(review: Review, images: Images | None = None):
    page = resources.files("sdvet.review").joinpath("review.html").read_bytes()
    images_page = resources.files("sdvet.review").joinpath("images.html").read_bytes()
    consistency_page = resources.files("sdvet.review").joinpath("consistency.html").read_bytes()
    nav_js = resources.files("sdvet.review").joinpath("nav.js").read_bytes()
    tab = ConsistencyTab(review)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, body: bytes, ctype: str, status: int = 200, cache: str = "no-store"):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status=200):
            self._send(dumps(obj), "application/json; charset=utf-8", status)

        def do_GET(self):
            url = urlsplit(self.path)
            qs = {k: v[-1] for k, v in parse_qs(url.query).items()}
            path = url.path
            try:
                if path in ("/", "/index.html"):
                    self._send(page, "text/html; charset=utf-8")
                elif path in ("/images/", "/consistency/"):  # the pages use relative URLs: one level only
                    self.send_response(302)
                    self.send_header("Location", ".." + path.rstrip("/"))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif path == "/images":
                    self._send(images_page, "text/html; charset=utf-8")
                elif path == "/consistency":
                    self._send(consistency_page, "text/html; charset=utf-8")
                elif path == "/api/consistency/groups":
                    self._json(tab.groups(qs.get("kind") or None, qs.get("category") or None,
                                          qs.get("explained") not in (None, "", "0"),
                                          qs.get("dialogue") not in (None, "", "0"), qs.get("q") or None))
                elif path.startswith("/api/images") or path.startswith("/img/"):
                    self._images_get(path, qs)
                elif path == "/favicon.ico":
                    self._send(b"", "image/x-icon", 204)
                elif path == "/api/nav":
                    self._json(nav_counts(review, images, tab))
                elif path == "/nav.js":
                    self._send(nav_js, "text/javascript; charset=utf-8")
                elif path == "/api/meta":
                    self._json(review.meta())
                elif path == "/api/tree":
                    self._json(review.tree())
                elif path == "/api/list":
                    f = {k: qs[k] for k in FILTERS if qs.get(k) not in (None, "", "0")}
                    self._json(review.list(qs.get("mode", "browse"), int(qs.get("offset", 0)),
                                           min(int(qs.get("limit", PAGE)), 500),
                                           grouped=qs.get("grouped") not in (None, "", "0"), **f))
                elif path.startswith("/api/group/") and path[11:].isdigit():
                    rows = review.group(int(path[11:]))
                    self._json({"rows": rows} if rows else {"error": "not found"}, 200 if rows else 404)
                elif path == "/api/calibration":
                    self._json(review.calibration())
                elif path == "/api/consistency":
                    summary, by_row = review.consistency()
                    self._json({"summary": summary, "rows": len(by_row)})
                elif path.startswith("/api/row/") and path[9:].isdigit():
                    row = review.row(int(path[9:]))
                    self._json(row if row else {"error": "not found"}, 200 if row else 404)
                else:
                    self._json({"error": "not found"}, 404)
            except ValueError as e:
                self._json({"error": str(e)}, 400)

        def _images_get(self, path, qs):
            if images is None:
                return self._json({"error": "no Images tab: the server has no image folder"}, 404)
            if path == "/api/images":
                f = {k: qs[k] for k in IMAGE_FILTERS if qs.get(k) not in (None, "", "0")}
                res = images.listing(**f)
                if qs.get("limit") == "0":
                    res["cards"] = []
                return self._json(res)
            if path == "/api/images/feedback":
                if qs.get("open") not in (None, "", "0"):
                    return self._json({"areas": images.open_feedback()})
                return self._json({"areas": [{"area": c["id"], "status": c["status"], "feedback": c["feedback"]}
                                             for c in images.cards() if c["feedback"]]})
            if path == "/api/images/decisions":
                return self._json(images.decisions())
            if path.startswith("/img/"):
                file = images.static(path[5:])
                if file is None:
                    return self._json({"error": "not found"}, 404)
                return self._send(file.read_bytes(), STATIC[file.suffix], cache="max-age=60")
            return self._json({"error": "not found"}, 404)

        def do_POST(self):
            url = urlsplit(self.path).path
            if url in ("/api/images/feedback", "/api/images/resolve", "/api/images/reply"):
                if images is None:
                    return self._json({"error": "no Images tab"}, 404)
                try:
                    data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                except ValueError:
                    return self._json({"error": "bad JSON"}, 400)
                if not isinstance(data, dict):
                    return self._json({"error": "bad JSON"}, 400)
                fn = {"/api/images/feedback": images.save, "/api/images/resolve": images.resolve,
                      "/api/images/reply": images.reply}[url]
                status, body = fn(data)
                return self._json(body, status)
            if url == "/api/consistency/decide":
                try:
                    data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                except ValueError:
                    return self._json({"error": "bad JSON"}, 400)
                if not isinstance(data, dict):
                    return self._json({"error": "bad JSON"}, 400)
                status, body = tab.decide(data)
                return self._json(body, status)
            if url != "/api/review":
                return self._json({"error": "not found"}, 404)
            try:
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                return self._json({"error": "bad JSON"}, 400)
            if not isinstance(data, dict):
                return self._json({"error": "bad JSON"}, 400)
            status, body = review.save(data)
            self._json(body, status)

        def log_message(self, *args):
            pass

    return Handler


def start_image_sync(store: Store, images: Images) -> dict:
    """Sync the image rows (``sdvet.images_sync``) now and after every Images-tab decision; returns the first
    sync's summary (or {"error": ...}: the server still starts, with the rows as they were)."""
    from sdvet import images_sync

    def run():
        return images_sync.sync(store, images).summary()

    images.after_save = run
    try:
        return run()
    except (Exception, SystemExit) as e:  # noqa: BLE001 - an image tool mid-edit must not keep the server down
        return {"error": str(e)}


def make_server(db: str | Path, host: str = "127.0.0.1", port: int = 8770, content: Path | None = None,
                imageset: ImageSet | None = None, image_sync: bool = False) -> HTTPServer:
    # One thread: the SQLite connection is not shared between threads, and one person uses the tool.
    store = Store(db)
    images = Images(store.db, imageset) if imageset is not None else None
    if images is not None and image_sync:
        start_image_sync(store, images)
    return HTTPServer((host, port), make_handler(Review(store, content), images))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m sdvet.review.server")
    ap.add_argument("db", type=Path)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--content", type=Path,
                    help=f"unpacked game content with Fonts/ (default: ${paths.ENV} or ~/sdvet/content-unpacked, ...)")
    ap.add_argument("--glyphs", type=Path, default=GLYPHS, help="glyph bundle made by tools/make_glyphs.py")
    ap.add_argument("--images", type=Path, help="image folder with inventory.json, crops/ and decisions.json "
                                                "(default ~/sdvet/images or ~/sdvet/work/images)")
    ap.add_argument("--pages", type=Path, nargs="*", help="folders holding the phase pages (default <images>/previews)")
    ap.add_argument("--textures", type=Path, help="the pack's textures.json (default src/sdvet/pack_assets)")
    ap.add_argument("--no-image-sync", action="store_true",
                    help="don't sync the image texts into the DB (sdvet.images_sync) at start and after decisions")
    a = ap.parse_args(argv)
    if not a.db.expanduser().exists():
        raise SystemExit(f"{a.db} not found")
    full_mode = (a.glyphs.expanduser() / GLYPHS_FILE).exists()
    store = Store(a.db.expanduser())
    review = Review(store, paths.find_content(a.content), full_mode)
    imageset = ImageSet(a.images, a.pages, a.textures)
    images = Images(store.db, imageset) if imageset.images else None
    server = HTTPServer((a.host, a.port), make_handler(review, images))
    if images:
        print(f"Images tab: {imageset.images}, pages {[str(p) for p in imageset.page_roots]}, "
              f"{images.imported} decisions imported")
        if not a.no_image_sync:
            res = start_image_sync(store, images)
            print("image rows:", res.get("error") or f"{res['rows']} synced {res['by_status']} (added "
                  f"{res['added']}, text changed {res['text_changed']}, removed {res['removed']})")
    else:
        print("Images tab off: no image folder (give --images)")
    print("font check:", review.meta()["fonts"] or review.meta()["fonts_note"],
          "(š ž „ “ ” … – allowed: glyph bundle found)" if full_mode else "(sh/zh only: no glyph bundle)")
    print(f"Review tool on http://{a.host}:{a.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
