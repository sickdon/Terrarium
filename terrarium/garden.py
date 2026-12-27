"""Turn a snapshot of a server into a garden.

A *snapshot* is a plain dict produced by a source (see ``terrarium.sources``)::

    {
      "host": {                       # or None if unknown
        "cpu": 12.5,                  # % busy, all cores
        "ram": 58.0,                  # % used (MemAvailable based)
        "ram_used": 2.1e9, "ram_total": 3.9e9,
        "swap": 30.0,                 # % used, optional
        "disk": 57.0,                 # % used on /
        "disk_free": 16e9, "disk_total": 38e9,
        "load1": 0.3, "load5": 0.2, "load15": 0.1,
        "cores": 2,
        "net_bps": 12000,             # bytes/s in + out
        "uptime_s": 7.8e6,
      },
      "containers": [                 # or None if unknown
        {"name": "shop-web-1", "project": "shop", "running": True,
         "health": "healthy" | "unhealthy" | "starting" | None,
         "oneshot_ok": False,         # exited 0 and expected to (a migration, a job)
         "parked": False,             # stopped on purpose
         "age_s": 86400 * 3,          # how long the container has existed, if known
         "restarts": 0,
         "image": "nginx:1.27",       # optional
         "status": "Up 3 days",       # optional, free text
        },
      ],
      "sites": [{"url": "https://example.org", "up": True, "latency_s": 0.12,    # or None
                 "cert_days": 61.5, "cert_expires": 1772000000}],          # https only, optional
                 # or "cert_error": "certificate has expired"
      "updates": {"pending": 12, "security": 1, "reboot_required": True,
                  "reboot_since": 1766000000,                                # or None
                  "reboot_reason": "kernel 6.8.0-155 is installed, …"},      # optional
    }

``build()`` returns the JSON the browser draws. Keeping the mapping here (and not in JS) means every
source, and every embedding, gets exactly the same garden.
"""
from __future__ import annotations

import hashlib
import time

FULL_SIZE_DAYS = 30          # a plant reaches full height after this many days
MAX_PLANTS = 200            # beyond this the HUD says how many are not drawn
MAX_WEEDS = 30
UPDATES_PER_WEED = 4
REBOOT_MEMORY_DAYS = 29      # past this, "more than N days" (most metric stores keep ~30 days)
CERT_WARN_DAYS = 14          # an https certificate that expires sooner than this is a warning

STATUSES = {
    "blooming": "Healthy: the healthcheck passes",
    "green": "Running, without a healthcheck",
    "starting": "Starting: the healthcheck has not passed yet",
    "sick": "Unhealthy: the healthcheck fails",
    "wilted": "Stopped unexpectedly",
    "dormant": "Stopped on purpose, or a one-off job that finished well",
}

WEATHER_TEXT = {
    "sunny": "Clear sky: the CPU is almost idle",
    "breezy": "Breezy: light work",
    "cloudy": "Cloudy: the CPU is busy",
    "rainy": "Rainy: the CPU is working hard",
    "stormy": "Storm: the CPU is saturated or the load is above the cores",
    "unknown": "No data",
}


def weather(cpu: float | None, load1: float | None = None, cores: float | None = None) -> str:
    """Weather from CPU usage, with a storm when the run queue is well above the cores."""
    if cpu is None:
        return "unknown"
    if cpu >= 85 or (load1 is not None and cores and load1 > 1.5 * cores):
        return "stormy"
    if cpu >= 50:
        return "rainy"
    if cpu >= 20:
        return "cloudy"
    if cpu >= 8:
        return "breezy"
    return "sunny"


def seed(name: str) -> int:
    """Stable number per name: species, colours and sway of a plant stay the same across visits."""
    return int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], "big")


def is_wanderer(name: str, project: str) -> bool:
    """Containers outside any Compose project, or of a test project, are snails, not plants."""
    return not project or project.endswith("-test") or project.endswith("_test") or "-tests-run-" in name


def plant_status(c: dict) -> str:
    if c.get("running"):
        return {"healthy": "blooming", "unhealthy": "sick", "starting": "starting"}.get(c.get("health") or "", "green")
    if c.get("oneshot_ok") or c.get("parked"):
        return "dormant"
    return "wilted"


def _plant(c: dict) -> dict:
    age = c.get("age_s")
    days = max(0.0, age / 86400) if isinstance(age, (int, float)) else None
    out = {
        "name": c["name"],
        "project": c.get("project", ""),
        "status": plant_status(c),
        "age_days": round(days, 1) if days is not None else None,
        "growth": round(min(1.0, days / FULL_SIZE_DAYS), 3) if days is not None else 1.0,
        "restarts": int(c.get("restarts") or 0),
        "seed": seed(c["name"]),
    }
    out["meaning"] = STATUSES[out["status"]]
    if c.get("image"):
        out["image"] = str(c["image"])[:120]
    if c.get("status"):
        out["status_text"] = str(c["status"])[:120]
    return out


def beds(containers: list[dict] | None) -> tuple[list[dict] | None, list[str]]:
    """(flower beds by project, names of the wandering snails)."""
    if containers is None:
        return None, []
    by_project: dict[str, list[dict]] = {}
    snails: list[str] = []
    for c in containers[: MAX_PLANTS * 2]:          # a sane bound on what we even look at
        name, project = c.get("name", ""), c.get("project", "") or ""
        if not name:
            continue
        if is_wanderer(name, project):
            if c.get("running"):
                snails.append(name)
            continue
        by_project.setdefault(project, []).append(_plant(c))
    out, total = [], 0
    for project in sorted(by_project):
        plants = sorted(by_project[project], key=lambda p: p["name"])[: max(0, MAX_PLANTS - total)]
        total += len(plants)
        if plants:
            out.append({"project": project, "plants": plants,
                        "summary": {s: sum(1 for p in plants if p["status"] == s) for s in STATUSES}})
    return out, snails[:12]


def _updates(u: dict | None, now: float) -> dict | None:
    if u is None:
        return None
    pending, security = int(u.get("pending") or 0), int(u.get("security") or 0)
    since = u.get("reboot_since") or 0
    days = int((now - since) // 86400) if u.get("reboot_required") and since else None
    return {
        "pending": pending, "security": security,
        "weeds": min(MAX_WEEDS, -(-max(0, pending - security) // UPDATES_PER_WEED)),
        "thistles": min(MAX_WEEDS, security),
        "reboot_required": bool(u.get("reboot_required")),
        "reboot_days": days,
        "reboot_days_capped": bool(days is not None and days >= REBOOT_MEMORY_DAYS),
        "reboot_reason": str(u["reboot_reason"])[:160] if u.get("reboot_required") and u.get("reboot_reason") else None,
    }


def _site(x: dict) -> dict:
    out = {"url": str(x.get("url", ""))[:200], "up": bool(x.get("up")),
           "latency_ms": round(x["latency_s"] * 1000) if isinstance(x.get("latency_s"), (int, float)) else None}
    if isinstance(x.get("cert_days"), (int, float)):
        out["cert_days"] = int(x["cert_days"] // 1)
        out["cert_expires"] = int(x["cert_expires"]) if isinstance(x.get("cert_expires"), (int, float)) else None
    if x.get("cert_error"):
        out["cert_error"] = str(x["cert_error"])[:80]
    out["cert_warn"] = bool(out.get("cert_error")) or ("cert_days" in out and out["cert_days"] < CERT_WARN_DAYS)
    return out


def _sites(s: list[dict] | None) -> dict | None:
    if s is None:
        return None
    lst = [_site(x) for x in s][:12]
    return {"up": sum(1 for x in lst if x["up"]), "total": len(lst), "list": lst,
            "cert_warn": sum(1 for x in lst if x["cert_warn"])}


def _host(h: dict | None) -> dict | None:
    if h is None or h.get("cpu") is None:
        return None
    keep = ("cpu", "ram", "ram_used", "ram_total", "swap", "disk", "disk_free", "disk_total",
            "load1", "load5", "load15", "cores", "net_bps", "uptime_s")
    out = {k: (round(float(h[k]), 2) if isinstance(h.get(k), (int, float)) else None) for k in keep}
    out["cores"] = int(h.get("cores") or 1)
    return out


def build(snapshot: dict, now: float | None = None, location: dict | None = None,
          name: str | None = None, sources: dict | None = None, timezone: str | None = None) -> dict:
    """The garden JSON for the browser. Missing parts become None and are simply not drawn.

    ``timezone`` is the machine's IANA zone: the page shows its clock and its season.
    ``name`` is the server's name (shown as the title), ``sources`` says where each part came from,
    e.g. {"host": "local", "containers": "docker"}: the page calls Proxmox plants "guests".
    """
    now = time.time() if now is None else now
    host = _host(snapshot.get("host"))
    b, snails = beds(snapshot.get("containers"))
    total = sum(1 for c in (snapshot.get("containers") or [])[: MAX_PLANTS * 2]
                if c.get("name") and not is_wanderer(c["name"], c.get("project", "") or ""))
    w = weather(host["cpu"], host["load1"], host["cores"]) if host else "unknown"
    g = {
        "version": 2,
        "generated_at": int(now),
        "name": name,
        "sources": sources or {},
        "host": host,
        "weather": w,
        "weather_text": WEATHER_TEXT[w],
        "beds": b,
        "plants_total": total if b is not None else None,
        "snails": snails,
        "sites": _sites(snapshot.get("sites")),
        "updates": _updates(snapshot.get("updates"), now),
        "location": location,
        "timezone": timezone,
        "statuses": STATUSES,
    }
    g["available"] = any(g[k] is not None for k in ("host", "beds", "sites", "updates"))
    return g


def summary(g: dict) -> str:
    """One line, e.g. '20 plants · clear sky · 1 wilting'."""
    plants = [p for bed in g.get("beds") or [] for p in bed["plants"]]
    bad = sum(1 for p in plants if p["status"] in ("wilted", "sick"))
    wx = g.get("weather", "unknown")
    wx = "clear sky" if wx == "sunny" else wx    # the summary is read at any hour, also at night
    return f"{len(plants)} plants · {wx}" + (f" · {bad} wilting" if bad else "")
