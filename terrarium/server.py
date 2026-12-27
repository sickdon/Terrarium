"""A tiny read-only web server: the pages, their scripts, and the JSON API of the gardens.

Standard library only. It binds to 127.0.0.1 by default: put it behind your reverse proxy and its
authentication if you expose it (the garden shows container names and site URLs).
"""
from __future__ import annotations

import hmac
import json
import logging
import mimetypes
import re
import threading
import time
from datetime import tzinfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from . import __version__, export, garden, place
from .store import Store, sample_from

log = logging.getLogger("terrarium.server")
WEB = Path(__file__).resolve().parent / "web"
STATIC = {"/terrarium.js": "terrarium.js", "/greenhouse.js": "greenhouse.js", "/i18n.js": "i18n.js", "/terrarium.css": "terrarium.css",
          "/favicon.svg": "favicon.svg", "/manifest.webmanifest": "manifest.webmanifest", "/icon-192.png": "icon-192.png",
          "/icon-512.png": "icon-512.png", "/apple-touch-icon.png": "apple-touch-icon.png"}
TYPES = {".webmanifest": "application/manifest+json", ".png": "image/png", ".svg": "image/svg+xml",
         ".js": "text/javascript", ".css": "text/css"}
HEADERS = {
    "Content-Security-Policy": ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                                "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; "
                                "frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


class Collector:
    """Polls the source in the background: the API serves the last result, so visitors never wait."""

    def __init__(self, source, store: Store | None, tz: tzinfo, location: dict | None = None,
                 every: int = 60, sample_every: int = 300, diary_every: int = 600, name: str | None = None,
                 lang: str | None = None, timezone: str | None = None):
        self.source, self.store, self.tz, self.location, self.name = source, store, tz, location, name
        self.lang, self.timezone = lang, timezone
        self.every, self.sample_every, self.diary_every = every, sample_every, diary_every
        self.garden: dict = garden.build({}, location=location, name=name, timezone=timezone)
        self._last_sample = 0.0
        self._last_diary = 0.0
        self._stop = threading.Event()

    def tick(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        snap = self.source.snapshot()
        describe = getattr(self.source, "describe", None)
        g = garden.build(snap, now=now, location=self.location, name=self.name, sources=describe() if describe else None,
                         timezone=self.timezone)
        self.garden = g
        if self.store and g["available"]:
            if now - self._last_sample >= self.sample_every:
                self.store.add_sample(now, sample_from(snap, g))
                self._last_sample = now
            if now - self._last_diary >= self.diary_every:
                n = self.store.write_missing(now, self.tz, self.lang)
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


GARDEN_ID = re.compile(r"^[a-z0-9-]{1,48}$")
HISTORY_HOURS = 7 * 24          # the samples are kept 8 days


def make_handler(greenhouse, token: str = "", hosts: set[str] | None = None, lang: str | None = None):
    """Routes:  /  (the greenhouse, or the only garden)  /g/<id>  /api/greenhouse  /api/garden?g=<id>
    /api/diary?g=<id>  /api/history?g=<id>&hours=24  /api/summary[?g=<id>]  /metrics  /healthz
    and the static files.
    With a token, /api/* and /metrics need  Authorization: Bearer.
    With ``hosts`` (TERRARIUM_HOSTS), any other Host header is refused: no DNS rebinding.
    With ``lang`` (TERRARIUM_LANG) the JSON says which language the pages should use."""
    tag = {"lang": lang} if lang else {}
    page = (WEB / "index.html").read_text()
    house = (WEB / "greenhouse.html").read_text()

    def garden_page(gid: str | None) -> bytes:
        if not gid:
            return page.encode()
        return (page.replace('data-state-url="/api/garden"', f'data-state-url="/api/garden?g={gid}"')
                    .replace('data-diary-url="/api/diary"', f'data-diary-url="/api/diary?g={gid}"')
                    .replace('data-history-url="/api/history"', f'data-history-url="/api/history?g={gid}"')
                    .replace(" data-terrarium-back hidden", " data-terrarium-back")).encode()

    class Handler(BaseHTTPRequestHandler):
        server_version = f"terrarium/{__version__}"
        sys_version = ""
        timeout = 30          # seconds: a client that stops sending is dropped, it cannot hold a thread

        def _host_ok(self) -> bool:
            if not hosts:
                return True
            h = (self.headers.get("Host") or "").strip().lower()
            h = h[1:].split("]", 1)[0] if h.startswith("[") else h.rsplit(":", 1)[0] if h.count(":") == 1 else h
            return h in hosts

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

        def _json(self, data, status: int = 200) -> None:
            self._send(status, json.dumps(data, separators=(",", ":")).encode(), "application/json")

        def _html(self, body: bytes) -> None:
            self._send(200, body, "text/html; charset=utf-8", "no-cache")

        def _authorized(self) -> bool:
            if not token:
                return True
            got = self.headers.get("Authorization", "")
            return hmac.compare_digest(got.encode(), f"Bearer {token}".encode())

        def do_GET(self):   # noqa: N802
            path, _, query = self.path.partition("?")
            if path != "/healthz" and not self._host_ok():
                return self._send(421, b"unknown host: add it to TERRARIUM_HOSTS\n", "text/plain; charset=utf-8")
            gid = (parse_qs(query).get("g") or [None])[0]
            if path == "/metrics":
                if not self._authorized():
                    return self._send(401, b"this Terrarium needs a token\n", "text/plain; charset=utf-8")
                return self._send(200, export.metrics(greenhouse).encode(), "text/plain; version=0.0.4; charset=utf-8")
            if path.startswith("/api/"):
                if not self._authorized():
                    return self._json({"error": "token", "message": "this Terrarium needs a token"}, 401)
                if gid is not None and not GARDEN_ID.match(gid):
                    return self._json({"error": "garden"}, 404)
                if path == "/api/greenhouse":
                    return self._json({**greenhouse.overview(), **tag})
                if path == "/api/place":                  # where a browser time zone is, for a server in UTC
                    tz_name = (parse_qs(query).get("tz") or [""])[0][:64]
                    where = place.coordinates(place._valid(tz_name))
                    return self._json(where) if where else self._json({"error": "place"}, 404)
                if path == "/api/summary":
                    data = export.summary(greenhouse, gid, lang)
                    return self._json(data) if data else self._json({"error": "garden"}, 404)
                entry = greenhouse.find(gid)
                if entry is None:
                    return self._json({"error": "garden"}, 404)
                if path == "/api/garden":
                    return self._json({**greenhouse.garden(entry.id), **tag})
                if path == "/api/diary":
                    return self._json(entry.diary())
                if path == "/api/history":
                    try:
                        hours = min(HISTORY_HOURS, max(1, int((parse_qs(query).get("hours") or ["24"])[0])))
                    except ValueError:
                        hours = 24
                    return self._json(entry.history(hours))
                return self._json({"error": "not found"}, 404)
            if path == "/healthz":
                return self._send(200, b"ok\n", "text/plain; charset=utf-8")
            if path == "/":
                return self._html(house.encode() if len(greenhouse.gardens()) > 1 else garden_page(None))
            if path.startswith("/g/"):
                gid = path[3:].strip("/")
                if GARDEN_ID.match(gid) and greenhouse.find(gid) is not None:
                    return self._html(garden_page(gid))
            if path in STATIC:
                f = WEB / STATIC[path]
                ctype = TYPES.get(f.suffix) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                if ctype.startswith("text/") or ctype.endswith(("javascript", "+json")):
                    ctype += "; charset=utf-8"
                return self._send(200, f.read_bytes(), ctype, "no-cache")
            self._send(404, b"not found\n", "text/plain; charset=utf-8")

        do_HEAD = do_GET

        def _refuse(self):
            self._send(405, b"read-only\n", "text/plain; charset=utf-8")

        do_POST = do_PUT = do_DELETE = do_PATCH = _refuse

    return Handler


def serve(greenhouse, host: str = "127.0.0.1", port: int = 8080, token: str = "",
          hosts: set[str] | None = None, lang: str | None = None) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), make_handler(greenhouse, token, hosts, lang))
    httpd.daemon_threads = True
    return httpd
