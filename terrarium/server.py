"""A tiny read-only web server: the page, its two scripts, /api/garden and /api/diary.

Standard library only. It binds to 127.0.0.1 by default: put it behind your reverse proxy and its
authentication if you expose it (the garden shows container names and site URLs).
"""
from __future__ import annotations

import json
import logging
import mimetypes
import threading
import time
from datetime import tzinfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, garden
from .store import Store, sample_from

log = logging.getLogger("terrarium.server")
WEB = Path(__file__).resolve().parent / "web"
STATIC = {"/": "index.html", "/terrarium.js": "terrarium.js", "/terrarium.css": "terrarium.css",
          "/favicon.svg": "favicon.svg"}
HEADERS = {
    "Content-Security-Policy": ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                                "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


class Collector:
    """Polls the source in the background: the API serves the last result, so visitors never wait."""

    def __init__(self, source, store: Store | None, tz: tzinfo, location: dict | None = None,
                 every: int = 60, sample_every: int = 300, diary_every: int = 600):
        self.source, self.store, self.tz, self.location = source, store, tz, location
        self.every, self.sample_every, self.diary_every = every, sample_every, diary_every
        self.garden: dict = garden.build({}, location=location)
        self._last_sample = 0.0
        self._last_diary = 0.0
        self._stop = threading.Event()

    def tick(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        snap = self.source.snapshot()
        g = garden.build(snap, now=now, location=self.location)
        self.garden = g
        if self.store and g["available"]:
            if now - self._last_sample >= self.sample_every:
                self.store.add_sample(now, sample_from(snap, g))
                self._last_sample = now
            if now - self._last_diary >= self.diary_every:
                n = self.store.write_missing(now, self.tz)
                if n:
                    log.info("diary: %d new page(s)", n)
                self._last_diary = now

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:   # noqa: BLE001 - keep polling whatever happens
                log.exception("collector tick failed")
            self._stop.wait(self.every)

    def start(self) -> threading.Thread:
        t = threading.Thread(target=self.run, name="terrarium-collector", daemon=True)
        t.start()
        return t

    def stop(self) -> None:
        self._stop.set()


def make_handler(collector: Collector, store: Store | None):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"terrarium/{__version__}"
        sys_version = ""

        def log_message(self, fmt, *args):     # quiet by default
            log.debug("%s %s", self.address_string(), fmt % args)

        def _send(self, status: int, body: bytes, ctype: str, cache: str = "no-store") -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            for k, v in HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, data) -> None:
            self._send(200, json.dumps(data, separators=(",", ":")).encode(), "application/json")

        def do_GET(self):   # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/api/garden":
                return self._json(collector.garden)
            if path == "/api/diary":
                return self._json(store.pages() if store else [])
            if path == "/healthz":
                return self._send(200, b"ok\n", "text/plain; charset=utf-8")
            if path in STATIC:
                f = WEB / STATIC[path]
                ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                if ctype.startswith("text/") or ctype.endswith("javascript"):
                    ctype += "; charset=utf-8"
                return self._send(200, f.read_bytes(), ctype, "no-cache")
            self._send(404, b"not found\n", "text/plain; charset=utf-8")

        do_HEAD = do_GET

        def _refuse(self):
            self._send(405, b"read-only\n", "text/plain; charset=utf-8")

        do_POST = do_PUT = do_DELETE = do_PATCH = _refuse

    return Handler


def serve(collector: Collector, store: Store | None, host: str = "127.0.0.1", port: int = 8080) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), make_handler(collector, store))
    httpd.daemon_threads = True
    return httpd
