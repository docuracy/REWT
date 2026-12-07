#!/usr/bin/env python3
"""The judging page: look at each dead end and record what you see (INLAND.md WP2).

    .venv/bin/python tools/judge/server.py          # http://127.0.0.1:8031/

**Local only.** It shows NLS layers that may not appear on the public viewer (D-043),
and it writes to data/curated/, so it listens on 127.0.0.1 and refuses requests that
another web page could send.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from rewt import curated, judge, paths  # noqa: E402

STATIC = {"/": "index.html", "/judge.js": "judge.js", "/judge.css": "judge.css"}
# One thing at a time: DuckDB will not open one file two ways in one process.
LOCK = threading.Lock()


def author() -> str:
    out = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True)
    return out.stdout.strip()


GET = {
    "/api/queue": lambda q: {"queue": judge.queue(), "pending": judge.pending(),
                             "author": author(),
                             "proposals": judge.proposals()},
    "/api/near": lambda q: judge.near(*judge.to_bng(float(q["lon"]), float(q["lat"])),
                                      min(float(q.get("r", 2500)), 8000)),
    "/api/snap": lambda q: judge.snap(float(q["lon"]), float(q["lat"]),
                                      min(float(q.get("within", 30)), 300)),
}
POST = {
    "/api/preview": judge.preview,
    "/api/save": lambda body: {"pending": judge.save(body)},
    "/api/accept": lambda body: {"pending": judge.accept(body),
                                 "proposals": judge.proposals()},
    "/api/remove": lambda body: {"pending": judge.remove(body),
                                 "proposals": judge.proposals()},
    "/api/discard": lambda body: {"pending": judge.discard()},
    "/api/apply": lambda body: {"applied": judge.apply()},
}


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, value) -> None:
        self._send(status, json.dumps(value, default=str).encode(), "application/json")

    def _local(self) -> bool:
        """Refuse a name other than ours (DNS rebinding) and another page's origin."""
        port = self.server.server_address[1]
        ours = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in ours and (
            origin is None or urlparse(origin).netloc in ours)

    def _answer(self, handler, argument) -> None:
        try:
            with LOCK:
                self._json(200, handler(argument))
        except (judge.JudgeError, curated.CuratedError, KeyError) as exc:
            self._json(400, {"error": str(exc)})
        except Exception as exc:                          # shown to the person, not lost
            self.log_error("%s", exc)
            locked = "lock" in str(exc).lower()
            self._json(503 if locked else 500, {"error": (
                "the database is busy; a build is probably running" if locked
                else f"{type(exc).__name__}: {exc}")})

    def do_HEAD(self):
        # The inherited one answers for any file under the working directory.
        self._json(405, {"error": "no"})

    def do_GET(self):
        url = urlparse(self.path)
        if not self._local():
            return self._json(403, {"error": "not from here"})
        if url.path in STATIC:
            name = STATIC[url.path]
            kind = {"html": "text/html", "js": "text/javascript", "css": "text/css"}
            return self._send(200, (HERE / name).read_bytes(),
                              kind[name.rsplit(".", 1)[1]] + "; charset=utf-8")
        if url.path in GET:
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            return self._answer(GET[url.path], query)
        self._json(404, {"error": "no such thing"})

    def do_POST(self):
        # A JSON content type cannot be sent cross-origin without a preflight.
        if not self._local() or self.headers.get("Content-Type") != "application/json":
            return self._json(403, {"error": "not from here"})
        path = urlparse(self.path).path
        if path not in POST:
            return self._json(404, {"error": "no such thing"})
        length = int(self.headers.get("Content-Length") or 0)
        self._answer(POST[path], json.loads(self.rfile.read(length) or b"{}"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=8031)
    args = parser.parse_args()
    paths.check_root()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"judging page: http://127.0.0.1:{args.port}/  (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
