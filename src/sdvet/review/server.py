"""Local proofreading web tool: `uv run python -m sdvet.review.server strings.db [--port 8765]`."""

from __future__ import annotations

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources

from sdvet.db import Store


def make_handler(store: Store):
    page = resources.files("sdvet.review").joinpath("review.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def _json(self, obj, status=200):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
            elif m := re.fullmatch(r"/api/queue(?:\?limit=(\d+))?", self.path):
                self._json(store.queue(limit=int(m.group(1) or 100)))
            elif m := re.fullmatch(r"/api/row/(\d+)", self.path):
                self._json(store.row(int(m.group(1))))
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            if self.path != "/api/review":
                return self._json({"error": "not found"}, 404)
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if data.get("action") not in {"accept", "pick", "edit", "flag"}:
                return self._json({"error": "bad action"}, 400)
            store.add_review(int(data["id"]), data["action"], data.get("text"),
                             data.get("needed_edit"), data.get("naturalness"))
            self._json({"ok": True})

        def log_message(self, *args):
            pass

    return Handler


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    server = ThreadingHTTPServer((a.host, a.port), make_handler(Store(a.db)))
    print(f"Review tool on http://{a.host}:{a.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
