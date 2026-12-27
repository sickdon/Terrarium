"""The greenhouse: several gardens in one place.

A garden is one server. It can be
  - local:   this machine (or what PROMETHEUS_URL / DOCKER_URL point at), drawn by this process;
  - proxmox: one node of a Proxmox VE cluster, its VMs and LXC containers as plants;
  - remote:  another Terrarium, read from its /api/garden (read-only, optionally with a token).

Every garden refreshes in the background: visitors never wait for a slow or dead server, and a remote
garden that stops answering is itself a signal ("unreachable since 14:02").
"""
from __future__ import annotations

import json
import logging
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from . import __version__, garden
from .sources import Composite
from .sources.proxmox import ProxmoxAPI, ProxmoxError, ProxmoxNode

log = logging.getLogger("terrarium.greenhouse")
NODE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,62}$")      # Proxmox node names are host names


def slug(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "garden"
    s, i = base, 2
    while s in taken:
        s, i = f"{base}-{i}", i + 1
    taken.add(s)
    return s


def parse_gardens(spec: str) -> list[tuple[str, str]]:
    """'nas=http://nas:8080, web=https://web.example/terrarium'  ->  [(name, url), ...].

    A bare URL is named after its host.
    """
    out = []
    for item in re.split(r"[,\s]+", spec.strip()):
        if not item:
            continue
        name, _, url = item.partition("=") if "=" in item.split("://", 1)[0] else ("", "", item)
        url = url.strip().rstrip("/")
        if not re.match(r"^https?://", url):
            raise ValueError(f"TERRARIUM_GARDENS: {item!r} is not name=http(s)://host:port")
        out.append((name.strip() or (urlsplit(url).hostname or url), url))
    return out


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect to another server: urllib would send it our Authorization header."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def explain(e: Exception) -> str:
    """A network error in a few plain words."""
    r = getattr(e, "reason", e)
    if isinstance(r, ConnectionRefusedError):
        return "connection refused: is Terrarium running there?"
    if isinstance(r, (TimeoutError, socket.timeout)):
        return "no answer (timed out)"
    if isinstance(r, socket.gaierror):
        return "unknown host name"
    if isinstance(r, ssl.SSLCertVerificationError):
        return "its HTTPS certificate is not valid"
    if isinstance(e, ValueError):
        return str(e) or "not a valid answer"
    return str(r) or type(e).__name__


class LocalGarden:
    """A garden drawn by this process from a Collector (local sources, or a Proxmox node)."""

    def __init__(self, gid: str, name: str, collector, store, kind: str = "local"):
        self.id, self.name, self.kind = gid, name, kind
        self.collector, self.store = collector, store
        self.reachable, self.error, self.since = True, None, None

    @property
    def garden(self) -> dict:
        return self.collector.garden

    def diary(self) -> list[dict]:
        return self.store.pages(lang=getattr(self.collector, "lang", None)) if self.store else []

    def history(self, hours: int = 24) -> dict:
        now = time.time()
        if not self.store:
            return {"version": 1, "from": int(now - hours * 3600), "to": int(now), "names": [], "sites": [], "frames": []}
        return self.store.history(now - hours * 3600, now + 1)

    def start(self) -> None:
        try:
            self.collector.tick()
        except Exception:   # noqa: BLE001 - the background loop retries
            log.exception("first look at %s failed", self.name)
        self.collector.start()

    def stop(self) -> None:
        self.collector.stop()


class RemoteGarden:
    """Another Terrarium, read over HTTP(S) every minute."""

    kind = "remote"

    def __init__(self, gid: str, name: str, url: str, token: str = "", every: int = 60, timeout: float = 8.0):
        self.id, self.name, self.url, self.token = gid, name, url.rstrip("/"), token
        self.every, self.timeout = every, timeout
        self.reachable, self.error, self.since = False, "not checked yet", None
        self.checked_at = None
        self._garden: dict | None = None
        self._diary: tuple[float, list] = (0.0, [])
        self._history: dict[int, tuple[float, dict]] = {}
        self._stop = threading.Event()

    def _get(self, path: str):
        req = urllib.request.Request(self.url + path, headers={
            "Accept": "application/json", "User-Agent": f"terrarium/{__version__}",
            **({"Authorization": f"Bearer {self.token}"} if self.token else {})})
        with _OPENER.open(req, timeout=self.timeout) as r:     # http(s) only (parse_gardens), no redirects
            return json.loads(r.read(4 * 1024 * 1024))

    def tick(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        self.checked_at = now
        try:
            g = self._get("/api/garden")
            if not isinstance(g, dict) or "version" not in g:
                raise ValueError("this does not look like a Terrarium")
            self._garden, self.reachable, self.error, self.since = g, True, None, None
        except urllib.error.HTTPError as e:
            self._fail(now, "the token was refused" if e.code in (401, 403) else
                       "it redirects elsewhere: use its final address" if 300 <= e.code < 400 else f"HTTP {e.code}")
        except (OSError, ValueError) as e:
            self._fail(now, explain(e))

    def _fail(self, now: float, why: str) -> None:
        if self.reachable or self.since is None:
            self.since = now
            log.warning("garden %s (%s) unreachable: %s", self.name, self.url, why)
        self.reachable, self.error = False, why[:120]

    @property
    def garden(self) -> dict:
        """The last garden it sent (kept while it does not answer), or an empty one."""
        return self._garden if self._garden else garden.build({})

    def diary(self) -> list[dict]:
        when, pages = self._diary
        if time.time() - when > 600:
            try:
                pages = self._get("/api/diary")
                pages = pages if isinstance(pages, list) else []
            except (OSError, ValueError):
                pass
            self._diary = (time.time(), pages)
        return pages

    def history(self, hours: int = 24) -> dict:
        when, data = self._history.get(hours, (0.0, None))
        if data is None or time.time() - when > 300:
            try:
                got = self._get(f"/api/history?hours={hours}")
                data = got if isinstance(got, dict) and isinstance(got.get("frames"), list) else data
            except (OSError, ValueError):
                pass
            if data is None:
                now = int(time.time())
                data = {"version": 1, "from": now - hours * 3600, "to": now, "names": [], "sites": [], "frames": []}
            self._history[hours] = (time.time(), data)
        return data

    def run(self) -> None:
        while True:
            try:
                self.tick()
            except Exception:   # noqa: BLE001 - keep polling whatever happens
                log.exception("garden %s: check failed", self.name)
            # until it has answered once, try again soon: servers started together come up in any order
            if self._stop.wait(self.every if self._garden else min(self.every, 10)):
                return

    def start(self) -> None:
        """Non-blocking: a dead server must not delay the others."""
        threading.Thread(target=self.run, name=f"terrarium-remote-{self.id}", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()


class ProxmoxCluster:
    """One garden per node of a Proxmox cluster; nodes are listed again every 10 minutes."""

    def __init__(self, api: ProxmoxAPI, make_collector, only: list[str] | None = None, taken: set[str] | None = None):
        self.api, self.make_collector, self.only = api, make_collector, only
        self.taken = taken if taken is not None else set()
        self.nodes: dict[str, LocalGarden] = {}
        self.status: dict[str, str] = {}
        self.error: str | None = None
        self.since: float | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def refresh(self) -> None:
        try:
            listed = {n["node"]: n.get("status", "unknown") for n in self.api.nodes() if NODE_NAME.match(str(n.get("node", "")))}
            self.error, self.since = None, None
        except (ProxmoxError, OSError, ValueError) as e:
            if self.error is None:
                self.since = time.time()
                log.warning("Proxmox unreachable: %s", e)
            self.error = str(e)[:160]
            listed = {name: "unknown" for name in (self.only or self.nodes)}
        names = [n for n in (self.only or sorted(listed))]
        with self._lock:
            self.status = {n: listed.get(n, "unknown") for n in names}
            for n in names:
                if n not in self.nodes and NODE_NAME.match(n):
                    src = Composite({"host": None, "containers": None, "sites": None, "updates": None})
                    node = ProxmoxNode(self.api, n, multi_node=False)
                    src.providers.update(host=node, containers=node, updates=node)
                    collector, store = self.make_collector(src, n)
                    g = LocalGarden(slug(n, self.taken), n, collector, store, kind="proxmox")
                    self.nodes[n] = g
                    if not self._stop.is_set():
                        g.start()
            for n, g in self.nodes.items():
                offline = self.status.get(n) == "offline"
                g.reachable = not (offline or self.error)
                g.error = "the node is offline" if offline else self.error
                if g.reachable:
                    g.since = None
                elif g.since is None:
                    g.since = self.since or time.time()

    def gardens(self) -> list[LocalGarden]:
        with self._lock:
            return list(self.nodes.values())

    def start(self) -> None:
        self.refresh()

        def loop():
            while not self._stop.wait(600):
                self.refresh()
        threading.Thread(target=loop, name="terrarium-proxmox", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        for g in self.gardens():
            g.stop()


def _decorate(entry) -> dict:
    g = dict(entry.garden)
    g["name"] = entry.name
    if not entry.reachable:
        g["reachable"] = False
        g["unreachable_since"] = int(entry.since) if entry.since else None
        g["error"] = entry.error
    return g


class Greenhouse:
    def __init__(self, gardens: list | None = None, clusters: list[ProxmoxCluster] | None = None):
        self.static = gardens or []
        self.clusters = clusters or []

    def gardens(self) -> list:
        return self.static + [g for c in self.clusters for g in c.gardens()]

    def find(self, gid: str | None):
        gs = self.gardens()
        if not gs:
            return None
        if not gid:
            return gs[0]
        return next((g for g in gs if g.id == gid), None)

    def garden(self, gid: str | None = None) -> dict | None:
        e = self.find(gid)
        return _decorate(e) if e else None

    def overview(self) -> dict:
        return {"version": 1, "generated_at": int(time.time()),
                "gardens": [{"id": e.id, "name": e.name, "kind": e.kind, "reachable": e.reachable,
                             "error": e.error, "since": int(e.since) if e.since else None,
                             "garden": _decorate(e)} for e in self.gardens()]}

    def start(self) -> None:
        for g in self.static:
            g.start()
        for c in self.clusters:
            c.start()

    def stop(self) -> None:
        for g in self.static:
            g.stop()
        for c in self.clusters:
            c.stop()
