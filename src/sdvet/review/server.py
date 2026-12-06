"""Proofreading tool: read and fix the Estonian text outside the game.

    uv run python -m sdvet.review.server ~/sdvet/work/strings.db [--port 8770] [--content <unpacked dir>] [--host 127.0.0.1]

Then open http://127.0.0.1:8770 (from WSL, the Windows browser reaches it on the same address). ``--content`` is the
unpacked game content with ``Fonts/``, for the font check; without it a known set of forbidden characters is used.

API (all JSON; the page in ``review.html`` is the only client):

- ``GET /api/meta``: groups, characters, score signals, font-check source.
- ``GET /api/tree``: reviewed/total per group, asset and character.
- ``GET /api/list?mode=browse|queue&offset=&limit=&group=&asset=&speaker=&q=&unreviewed=1&flagged=1&grok=1&low=signal:value``:
  a page of rows (game order, or worst first for ``queue``).
- ``GET /api/row/<id>``: one row in full: sources, shipped Estonian, checks, Grok suggestion, scores, context.
- ``POST /api/review`` ``{"id", "action": "approve"|"edit"|"grok"|"flag", "text"?, "note"?}``: saved as reviewer
  "owner-review" after the checks pass (422 with the problems otherwise).
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from sdvet.build import DEFAULT_IMAGES
from sdvet.db import Store
from sdvet.review.api import PAGE, Review, dumps

FILTERS = ("group", "asset", "speaker", "q", "unreviewed", "flagged", "grok", "low")


def make_handler(review: Review):
    page = resources.files("sdvet.review").joinpath("review.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, body: bytes, ctype: str, status: int = 200):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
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
                elif path == "/favicon.ico":
                    self._send(b"", "image/x-icon", 204)
                elif path == "/api/meta":
                    self._json(review.meta())
                elif path == "/api/tree":
                    self._json(review.tree())
                elif path == "/api/list":
                    f = {k: qs[k] for k in FILTERS if qs.get(k) not in (None, "", "0")}
                    self._json(review.list(qs.get("mode", "browse"), int(qs.get("offset", 0)),
                                           min(int(qs.get("limit", PAGE)), 500), **f))
                elif path.startswith("/api/row/") and path[9:].isdigit():
                    row = review.row(int(path[9:]))
                    self._json(row if row else {"error": "not found"}, 200 if row else 404)
                else:
                    self._json({"error": "not found"}, 404)
            except ValueError as e:
                self._json({"error": str(e)}, 400)

        def do_POST(self):
            if urlsplit(self.path).path != "/api/review":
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


def make_server(db: str | Path, host: str = "127.0.0.1", port: int = 8770, content: Path | None = None) -> HTTPServer:
    # One thread: the SQLite connection is not shared between threads, and one person uses the tool.
    return HTTPServer((host, port), make_handler(Review(Store(db), content)))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m sdvet.review.server")
    ap.add_argument("db", type=Path)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--content", type=Path, default=DEFAULT_IMAGES, help="unpacked game content with Fonts/")
    a = ap.parse_args(argv)
    if not a.db.expanduser().exists():
        raise SystemExit(f"{a.db} not found")
    review = Review(Store(a.db.expanduser()), a.content.expanduser())
    server = HTTPServer((a.host, a.port), make_handler(review))
    print("font check:", review.meta()["fonts"] or review.meta()["fonts_note"])
    print(f"Review tool on http://{a.host}:{a.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
