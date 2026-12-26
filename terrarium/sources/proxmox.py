"""Proxmox VE: every VM and LXC container becomes a plant, the node is the weather.

Read-only through the Proxmox API, with an API token that only needs the **PVEAuditor** role:

    pveum user add terrarium@pve
    pveum acl modify / --users terrarium@pve --roles PVEAuditor
    pveum user token add terrarium@pve garden --privsep 0

and then  PROXMOX_URL=https://pve.lan:8006  PROXMOX_TOKEN='terrarium@pve!garden=<secret>'.

Most Proxmox hosts use a self-signed certificate: set PROXMOX_FINGERPRINT to the SHA-256 fingerprint
shown under Node -> System -> Certificates, and the token is only sent to that exact certificate.

Mapping:
  running guest                 -> green (Proxmox has no healthcheck for guests)
  HA state error/fence/recovery -> sick
  stopped and "start at boot"   -> wilted: it should be running
  stopped otherwise, or paused  -> dormant: stopped on purpose
  templates                     -> not drawn
  beds                          -> the guest's pool, otherwise "vms" and "lxc"
"""
from __future__ import annotations

import hashlib
import http.client
import json
import logging
import re
import ssl
import threading
import time
from urllib.parse import urlencode, urlsplit

from .local import Local

log = logging.getLogger("terrarium.proxmox")
SICK_HA = {"error", "fence", "recovery"}
KERNEL_PKG = re.compile(r"^(?:proxmox|pve)-kernel-(\d+\.\d+\.\d+-\d+-pve)(?:-signed)?$")


class ProxmoxError(Exception):
    pass


def normalize_fingerprint(fp: str) -> str:
    """'AB:CD:…' (as Proxmox shows it), or 'sha256 Fingerprint=AB:CD:…' (as openssl prints it)."""
    if not fp.strip():
        return ""
    hexes = re.sub(r"[^0-9a-f]", "", fp.lower().rsplit("=", 1)[-1])
    if len(hexes) != 64:
        raise ValueError("PROXMOX_FINGERPRINT must be the SHA-256 fingerprint: 32 pairs like AB:CD:…")
    return hexes


class ProxmoxAPI:
    """GET-only client for https://host:8006/api2/json."""

    def __init__(self, url: str, token: str, fingerprint: str = "", verify: bool = True, timeout: float = 8.0):
        u = urlsplit(url if "://" in url else f"https://{url}")
        if u.scheme != "https":
            raise ValueError("PROXMOX_URL must be https://")
        self.host, self.port = u.hostname or "", u.port or 8006
        self.token = token.strip()
        if self.token and not self.token.startswith("PVEAPIToken="):
            self.token = "PVEAPIToken=" + self.token
        self.fingerprint = normalize_fingerprint(fingerprint)
        self.verify = verify
        self.timeout = timeout
        if not verify and not self.fingerprint:
            log.warning("PROXMOX_VERIFY_TLS=false: the token goes to whoever answers at %s. "
                        "Set PROXMOX_FINGERPRINT instead.", self.host)

    def _context(self) -> ssl.SSLContext:
        if self.fingerprint or not self.verify:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE      # checked below against the pinned fingerprint
            return ctx
        return ssl.create_default_context()

    def get(self, path: str, **params):
        conn = http.client.HTTPSConnection(self.host, self.port, timeout=self.timeout, context=self._context())
        try:
            conn.connect()
            if self.fingerprint:
                der = conn.sock.getpeercert(binary_form=True) or b""
                if hashlib.sha256(der).hexdigest() != self.fingerprint:
                    raise ProxmoxError("the certificate does not match PROXMOX_FINGERPRINT: token not sent")
            q = f"?{urlencode(params)}" if params else ""
            conn.request("GET", f"/api2/json{path}{q}", headers={"Authorization": self.token, "Accept": "application/json"})
            r = conn.getresponse()
            body = r.read(8 * 1024 * 1024)
            if r.status in (401, 403):
                raise ProxmoxError(f"Proxmox refused the token ({r.status}): check PROXMOX_TOKEN and the PVEAuditor role")
            if r.status != 200:
                raise ProxmoxError(f"Proxmox answered {r.status} for {path}")
            return json.loads(body).get("data")
        finally:
            conn.close()

    def nodes(self) -> list[dict]:
        return sorted(self.get("/nodes") or [], key=lambda n: n.get("node", ""))


def plant_from_guest(r: dict, onboot: bool | None, now: float, multi_node: bool = False) -> dict | None:
    """One /cluster/resources entry (type qemu or lxc) as a container of the snapshot."""
    if r.get("template"):
        return None
    kind = r.get("type")
    vmid = r.get("vmid")
    name = r.get("name") or f"{kind}-{vmid}"
    status = r.get("status") or "unknown"
    running = status == "running"
    ha = (r.get("hastate") or "").lower()
    rtime = r.get("rtime")
    age = now - rtime if isinstance(rtime, (int, float)) and 0 < rtime <= now else r.get("uptime") if running else None
    bits = [status]
    if running and r.get("maxmem"):
        bits.append(f"{_gb(r.get('mem'))} of {_gb(r.get('maxmem'))} RAM")
    if running and isinstance(r.get("cpu"), (int, float)):
        bits.append(f"CPU {r['cpu'] * 100:.0f}% of {r.get('maxcpu') or '?'} cores")
    if ha:
        bits.append(f"HA {ha}")
    if r.get("lock"):
        bits.append(f"locked: {r['lock']}")
    if not running and onboot:
        bits.append("start at boot is on")
    label = "VM" if kind == "qemu" else "LXC"
    tags = (r.get("tags") or "").replace(";", ", ")
    return {
        "name": name,
        "project": r.get("pool") or ("vms" if kind == "qemu" else "lxc"),
        "running": running,
        "health": "unhealthy" if ha in SICK_HA else None,
        "oneshot_ok": False,
        "parked": status == "paused" or (not running and not onboot),
        "age_s": age,
        "restarts": 0,
        "image": f"{label} {vmid}" + (f" · {tags}" if tags else "") + (f" · on {r.get('node')}" if multi_node else ""),
        "status": " · ".join(bits),
    }


def _gb(n) -> str:
    return f"{(n or 0) / 1e9:.1f} GB"


def host_from_status(st: dict, rrd: list[dict] | None) -> dict:
    mem = st.get("memory") or {}
    root = st.get("rootfs") or {}
    total = mem.get("total") or 0
    used = total - mem["available"] if total and mem.get("available") is not None else mem.get("used")
    load = [float(x) for x in (st.get("loadavg") or [])[:3]] + [None, None, None]
    net = None
    for p in reversed(rrd or []):
        if p.get("netin") is not None and p.get("netout") is not None:
            net = float(p["netin"]) + float(p["netout"])
            break
    return {
        "cpu": float(st.get("cpu") or 0) * 100,
        "ram": 100 * used / total if total and used is not None else None,
        "ram_used": used, "ram_total": total or None,
        "disk": 100 * root["used"] / root["total"] if root.get("total") else None,
        "disk_free": root.get("avail"), "disk_total": root.get("total"),
        "load1": load[0], "load5": load[1], "load15": load[2],
        "cores": (st.get("cpuinfo") or {}).get("cpus"),
        "net_bps": net,
        "uptime_s": st.get("uptime"),
    }


def reboot_from_versions(versions: list[dict]) -> str | None:
    """'kernel X is installed, Y is running' when a newer Proxmox kernel waits for a reboot."""
    running = next((v.get("RunningKernel") for v in versions if v.get("RunningKernel")), None)
    if not running:
        return None
    installed = [m.group(1) for v in versions
                 if v.get("CurrentState") == "Installed" and (m := KERNEL_PKG.match(v.get("Package", "")))]
    new = Local.newer_kernel(running, installed + [running])
    return f"kernel {new} is installed, {running} is running" if new else None


class ProxmoxNode:
    """The providers for one Proxmox node: host, containers (guests) and updates."""
    name = "proxmox"

    def __init__(self, api: ProxmoxAPI, node: str, multi_node: bool = False):
        self.api, self.node, self.multi_node = api, node, multi_node
        self._lock = threading.Lock()
        self._onboot: dict[str, tuple[float, bool | None]] = {}
        self._updates: tuple[float, dict | None] = (0.0, None)

    def host(self) -> dict | None:
        st = self.api.get(f"/nodes/{self.node}/status")
        try:
            rrd = self.api.get(f"/nodes/{self.node}/rrddata", timeframe="hour", cf="AVERAGE")
        except (ProxmoxError, OSError, ValueError):
            rrd = None
        return host_from_status(st or {}, rrd)

    def containers(self) -> list[dict] | None:
        now = time.time()
        out = []
        for r in self.api.get("/cluster/resources", type="vm") or []:
            if r.get("node") != self.node or r.get("type") not in ("qemu", "lxc") or not isinstance(r.get("vmid"), int):
                continue
            onboot = self._onboot_of(r, now) if r.get("status") != "running" else None
            p = plant_from_guest(r, onboot, now, self.multi_node)
            if p:
                out.append(p)
        return out

    def _onboot_of(self, r: dict, now: float) -> bool | None:
        """Start-at-boot of a stopped guest, from its config (cached for 10 minutes)."""
        key = f"{r.get('type')}/{r.get('vmid')}"
        with self._lock:
            when, val = self._onboot.get(key, (0.0, None))
        if now - when < 600:
            return val
        try:
            cfg = self.api.get(f"/nodes/{self.node}/{r.get('type')}/{r.get('vmid')}/config") or {}
            val = str(cfg.get("onboot", "0")) in ("1", "true")
        except (ProxmoxError, OSError, ValueError):
            val = None
        with self._lock:
            self._onboot[key] = (now, val)
        return val

    def updates(self) -> dict | None:
        """Pending packages (the list Proxmox refreshes daily) and a pending kernel. Every 10 minutes."""
        with self._lock:
            when, cached = self._updates
        if time.time() - when < 600 and cached is not None:
            return dict(cached)
        pending = self.api.get(f"/nodes/{self.node}/apt/update") or []
        try:
            reason = reboot_from_versions(self.api.get(f"/nodes/{self.node}/apt/versions") or [])
        except (ProxmoxError, OSError, ValueError):
            reason = None
        out = {"pending": len(pending), "security": 0, "reboot_required": bool(reason),
               "reboot_since": None, "reboot_reason": reason}
        with self._lock:
            self._updates = (time.time(), out)
        return dict(out)
