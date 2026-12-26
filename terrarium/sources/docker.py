"""Containers from the Docker Engine API, read-only (GET only).

Point it at the socket of a read-only proxy rather than at /var/run/docker.sock itself: anyone who
can write to the Docker socket is root on the host. docker-compose.example.yml uses
tecnativa/docker-socket-proxy with only CONTAINERS=1.
"""
from __future__ import annotations

import http.client
import json
import socket
import time
from datetime import datetime
from urllib.parse import urlparse

PROJECT_LABEL = "com.docker.compose.project"
PARKED_LABEL = "terrarium.parked"           # set it to "true" on containers you stop on purpose


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float):
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


def _started(s: str | None) -> float | None:
    if not s or s.startswith("0001-"):
        return None
    try:
        return datetime.fromisoformat(s[:26].rstrip("Z") + "+00:00" if s.endswith("Z") else s).timestamp()
    except ValueError:
        return None


def container_from_api(summary: dict, inspect: dict | None, now: float, parked: set[str]) -> dict:
    """One container in snapshot form, from /containers/json and /containers/{id}/json."""
    name = (summary.get("Names") or ["/?"])[0].lstrip("/")
    labels = summary.get("Labels") or {}
    state = (inspect or {}).get("State") or {}
    running = summary.get("State") == "running"
    health = ((state.get("Health") or {}).get("Status")) if running else None
    exit_code = state.get("ExitCode")
    return {
        "name": name,
        "project": labels.get(PROJECT_LABEL, ""),
        "running": running,
        "health": health if health in ("healthy", "unhealthy", "starting") else None,
        "oneshot_ok": (not running) and exit_code == 0,
        "parked": name in parked or str(labels.get(PARKED_LABEL, "")).lower() in ("1", "true", "yes"),
        "age_s": max(0.0, now - float(summary["Created"])) if summary.get("Created") else None,
        "restarts": int((inspect or {}).get("RestartCount") or 0),
        "image": summary.get("Image", ""),
        "status": summary.get("Status", ""),
    }


class Docker:
    name = "docker"

    def __init__(self, url: str = "unix:///var/run/docker.sock", parked: set[str] | None = None, timeout: float = 5.0):
        self.url = url
        self.parked = parked or set()
        self.timeout = timeout

    def _get(self, path: str):
        u = urlparse(self.url)
        if u.scheme == "unix":
            conn = _UnixConnection(u.path, self.timeout)
        elif u.scheme in ("http", "tcp"):
            conn = http.client.HTTPConnection(u.hostname, u.port or 2375, timeout=self.timeout)
        else:
            raise ValueError(f"unsupported Docker URL: {self.url}")
        try:
            conn.request("GET", path, headers={"Accept": "application/json"})
            r = conn.getresponse()
            body = r.read(8 * 1024 * 1024)
            if r.status != 200:
                raise OSError(f"Docker API {path}: HTTP {r.status}")
            return json.loads(body)
        finally:
            conn.close()

    def host_name(self) -> str | None:
        """The Docker host's name (GET /info: the socket proxy needs INFO=1). None if not allowed."""
        try:
            return (self._get("/info") or {}).get("Name") or None
        except (OSError, ValueError, http.client.HTTPException):
            return None

    def containers(self) -> list[dict] | None:
        try:
            lst = self._get("/containers/json?all=1")
        except (OSError, ValueError, http.client.HTTPException):
            return None
        now, out = time.time(), []
        for s in lst[:200]:
            try:
                detail = self._get(f"/containers/{s['Id']}/json")
            except (OSError, ValueError, KeyError, http.client.HTTPException):
                detail = None
            out.append(container_from_api(s, detail, now, self.parked))
        return out
