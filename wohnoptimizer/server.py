"""Lokaler Server (nur 127.0.0.1) zwischen Oberfläche und Engine."""
import json, pathlib, secrets, threading, webbrowser, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .api import api

STATIC = pathlib.Path(__file__).parent/"static"
TYPES = {".html":"text/html", ".js":"text/javascript", ".css":"text/css"}

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype+"; charset=utf-8"); self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)
    def local(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")
    def do_GET(self):
        if not self.local(): return self.send(403, b"{}")
        name = self.path.split("?")[0].lstrip("/") or "index.html"
        f = STATIC/name
        if f.parent != STATIC or not f.is_file(): return self.send(404, b"{}")
        body = f.read_bytes()
        if name == "index.html": body = body.replace(b"__TOKEN__", self.server.token.encode())
        self.send(200, body, TYPES.get(f.suffix, "application/octet-stream"))
    def do_POST(self):
        if not self.local() or self.headers.get("X-Token") != self.server.token: return self.send(403, b"{}")
        try:
            n = int(self.headers.get("Content-Length", 0))
            if n > 20_000_000: raise ValueError("Datei zu groß (max. 20 MB).")
            result = api(self.path.removeprefix("/api/"), json.loads(self.rfile.read(n) or b"{}"))
            self.send(200, json.dumps(result).encode())
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, ZeroDivisionError) as ex:
            text = str(ex) if isinstance(ex, ValueError) else f"Ungültige Daten ({type(ex).__name__}: {ex})"
            self.send(400, json.dumps({"error": text}).encode())

def create(port=0):
    s = ThreadingHTTPServer(("127.0.0.1", port), Handler); s.token = secrets.token_hex(16); return s

def main():
    s = create(); url = f"http://127.0.0.1:{s.server_address[1]}/"
    print(f"WohnOptimizer läuft unter {url}\nBeenden mit Strg+C.")
    if "--ohne-browser" not in sys.argv: threading.Timer(0.5, webbrowser.open, [url]).start()
    try: s.serve_forever()
    except KeyboardInterrupt: pass
