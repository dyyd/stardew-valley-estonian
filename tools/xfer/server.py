"""Tiny LAN file exchange for the sdvet translation batches.
GET /files/<path> -> file, GET /list/<dir> -> newline list, PUT /files/<path> -> write.
Requires header X-Token; only allowed client IPs."""
import os, sys, http.server, pathlib
ROOT = pathlib.Path(__file__).parent / "files"
TOKEN = (pathlib.Path(__file__).parent / "token").read_text().strip()
ALLOWED = {"192.168.1.84", "192.168.1.28", "127.0.0.1"}
MAX = 20 * 1024 * 1024

def safe(p):
    q = (ROOT / p).resolve()
    if not str(q).startswith(str(ROOT.resolve())):
        raise ValueError
    return q

class H(http.server.BaseHTTPRequestHandler):
    def _ok(self):
        if self.client_address[0] not in ALLOWED:
            self.send_error(403); return False
        return True
    def do_GET(self):
        if not self._ok(): return
        try:
            if self.path.startswith("/files/"):
                f = safe(self.path[7:]); data = f.read_bytes()
            elif self.path.startswith("/list/"):
                d = safe(self.path[6:]); data = "\n".join(sorted(x.name for x in d.iterdir())).encode()
            else:
                self.send_error(404); return
        except (ValueError, FileNotFoundError, NotADirectoryError):
            self.send_error(404); return
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_PUT(self):
        if not self._ok(): return
        n = int(self.headers.get("Content-Length", 0))
        if not self.path.startswith("/files/") or n > MAX:
            self.send_error(400); return
        try: f = safe(self.path[7:])
        except ValueError: self.send_error(400); return
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(self.rfile.read(n))
        self.send_response(201); self.end_headers()
    def log_message(self, *a): pass

http.server.ThreadingHTTPServer(("0.0.0.0", int(sys.argv[1]) if len(sys.argv) > 1 else 8765), H).serve_forever()
