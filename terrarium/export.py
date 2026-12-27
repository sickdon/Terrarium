"""The garden for other tools: /api/summary (Home Assistant, Homepage, scripts) and /metrics (Prometheus).

Both are computed from the same garden JSON the browser draws, so every number agrees with the picture.
"""
from __future__ import annotations

import time

from . import __version__, health
from .i18n import t

RANK = {"bad": 3, "warn": 2, "muted": 1, "ok": 0}
LABEL = {"bad": "Needs you", "warn": "Have a look", "muted": "No data", "ok": "All fine"}


def _entries(house, gid: str | None):
    if gid is None:
        return house.gardens()
    e = house.find(gid)
    return [e] if e else []


def summary(house, gid: str | None = None, lang: str | None = None) -> dict | None:
    """One small JSON for a status light: the worst garden decides, with the reasons in words."""
    entries = _entries(house, gid)
    if not entries:
        return None
    rows, plants, sites, updates = [], {"total": 0, "healthy": 0, "attention": 0}, {"up": 0, "total": 0}, {"pending": 0, "security": 0}
    reboot = False
    for e in entries:
        g = house.garden(e.id) or {}
        a = health.assess(g, e.reachable, e.error, lang)
        ps = health.plants(g)
        plants["total"] += g.get("plants_total") or len(ps)
        plants["healthy"] += sum(1 for p in ps if p["status"] in ("blooming", "green"))
        plants["attention"] += sum(1 for p in ps if p["status"] in ("sick", "wilted"))
        if g.get("sites"):
            sites["up"] += g["sites"]["up"]
            sites["total"] += g["sites"]["total"]
        u = g.get("updates") or {}
        updates["pending"] += u.get("pending") or 0
        updates["security"] += u.get("security") or 0
        reboot = reboot or bool(u.get("reboot_required"))
        h = g.get("host") or {}
        rows.append({"id": e.id, "name": e.name, "kind": e.kind, "status": a["tone"], "label": a["label"], "why": a["why"],
                     "score": a["score"], "weather": g.get("weather"), "cpu": h.get("cpu"), "ram": h.get("ram"), "disk": h.get("disk")})
    rows.sort(key=lambda r: (-r["score"], r["name"]))
    worst = max((r["status"] for r in rows), key=lambda t: RANK[t])
    bad = [r for r in rows if r["status"] == "bad"]
    warn = [r for r in rows if r["status"] == "warn"]
    shown = [r for r in rows if r["why"]][:3]
    headline = " · ".join(f"{r['name']}: {', '.join(r['why'][:3])}" if len(rows) > 1 else ", ".join(r["why"][:4])
                          for r in shown) or t(lang, "Everything is growing.")
    return {"version": 1, "generated_at": int(time.time()), "status": worst, "label": t(lang, LABEL[worst]), "headline": headline,
            "need_you": len(bad), "worth_a_look": len(warn), "gardens_total": len(rows),
            "plants": plants, "sites": sites, "updates": updates, "reboot_required": reboot, "gardens": rows}


def _esc(v) -> str:
    return str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


class _Out:
    def __init__(self):
        self.lines: list[str] = []
        self.seen: set[str] = set()

    def add(self, name: str, help_: str, labels: dict, value, kind: str = "gauge") -> None:
        if value is None:
            return
        if name not in self.seen:
            self.seen.add(name)
            self.lines += [f"# HELP {name} {help_}", f"# TYPE {name} {kind}"]
        lab = ",".join(f'{k}="{_esc(v)}"' for k, v in labels.items())
        self.lines.append(f"{name}{{{lab}}} {float(value):g}")


def metrics(house) -> str:
    """The Prometheus text format: one series per number of every garden, plant and site."""
    out = _Out()
    out.add("terrarium_info", "Terrarium version", {"version": __version__}, 1)
    groups: dict[str, list] = {}
    for e in house.gardens():
        g = house.garden(e.id) or {}
        a = health.assess(g, e.reachable, e.error)
        base = {"garden": e.name}
        groups.setdefault("up", []).append((base, 1 if e.reachable else 0))
        groups.setdefault("score", []).append((base, a["score"]))
        groups.setdefault("status", []).extend(({**base, "status": t}, 1 if a["tone"] == t else 0) for t in RANK)
        h = g.get("host") or {}
        for key, metric in (("cpu", "cpu"), ("ram", "memory"), ("disk", "disk"), ("load1", "load1"),
                            ("net_bps", "net"), ("disk_free", "disk_free"), ("uptime_s", "uptime")):
            groups.setdefault(metric, []).append((base, h.get(key)))
        statuses: dict[str, int] = {s: 0 for s in g.get("statuses") or {}}
        for b in g.get("beds") or []:
            for p in b["plants"]:
                statuses[p["status"]] = statuses.get(p["status"], 0) + 1
                groups.setdefault("plant", []).append(({**base, "bed": b["project"], "plant": p["name"], "status": p["status"]}, 1))
                groups.setdefault("restarts", []).append(({**base, "plant": p["name"]}, p.get("restarts", 0)))
        if g.get("beds") is not None:
            groups.setdefault("plants", []).extend(({**base, "status": s}, n) for s, n in statuses.items())
        for s in (g.get("sites") or {}).get("list") or []:
            lab = {**base, "url": s["url"]}
            groups.setdefault("site_up", []).append((lab, 1 if s["up"] else 0))
            groups.setdefault("site_latency", []).append((lab, s["latency_ms"] / 1000 if s.get("latency_ms") is not None else None))
            groups.setdefault("cert_days", []).append((lab, s.get("cert_days")))
        u = g.get("updates")
        if u:
            groups.setdefault("updates", []).append((base, u["pending"]))
            groups.setdefault("security", []).append((base, u["security"]))
            groups.setdefault("reboot", []).append((base, 1 if u["reboot_required"] else 0))
    help_ = {
        "up": ("terrarium_garden_up", "1 if the garden answers (a remote Terrarium or a Proxmox node), 0 if not"),
        "score": ("terrarium_garden_score", "How much the garden needs you: 0 all fine, 10+ have a look, 80+ needs you"),
        "status": ("terrarium_garden_status", "1 for the current status of the garden: ok, warn, bad or muted (no data)"),
        "cpu": ("terrarium_cpu_percent", "CPU busy, all cores (the weather)"),
        "memory": ("terrarium_memory_percent", "Memory used (the mist)"),
        "disk": ("terrarium_disk_percent", "Disk used (the pond)"),
        "disk_free": ("terrarium_disk_free_bytes", "Free disk space"),
        "load1": ("terrarium_load1", "One-minute load average"),
        "net": ("terrarium_network_bytes_per_second", "Network traffic in + out (the wind)"),
        "uptime": ("terrarium_uptime_seconds", "Seconds since boot"),
        "plants": ("terrarium_plants", "Plants (containers, or Proxmox guests) by status"),
        "plant": ("terrarium_plant_status", "1 for every plant, with its status as a label"),
        "restarts": ("terrarium_plant_restarts", "Restarts of the container"),
        "site_up": ("terrarium_site_up", "1 if the website answers (a butterfly)"),
        "site_latency": ("terrarium_site_latency_seconds", "Response time of the website"),
        "cert_days": ("terrarium_site_cert_days", "Days until the https certificate expires"),
        "updates": ("terrarium_updates_pending", "Pending package updates (the weeds)"),
        "security": ("terrarium_updates_security", "Pending security updates (the thistles)"),
        "reboot": ("terrarium_reboot_required", "1 if a reboot is required (the sign)"),
    }
    for key, (name, text) in help_.items():
        for labels, value in groups.get(key, []):
            out.add(name, text, labels, value)
    return "\n".join(out.lines) + "\n"
