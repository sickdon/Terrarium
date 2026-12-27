"""How much a garden needs you, in one place: the greenhouse order, /api/summary and /metrics agree.

``problems()`` lists what is wrong right now, one entry per thing (a plant, a site, the disk...), each
with a stable key: the notifications send a message when a key appears and when it goes away.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

DISK_WARN, DISK_BAD = 80, 90
RAM_BAD = 92


@dataclass(frozen=True)
class Problem:
    key: str              # stable: "plant:shop-api-1:sick", "site:https://a.example", "disk"...
    kind: str             # unreachable | plants | sites | certs | disk | memory | storm | security | reboot
    severity: str         # bad | warn | info
    text: str             # "shop-api-1 is unhealthy (Up 2 hours (unhealthy))"
    icon: str = ""


def site_name(url: str) -> str:
    u = urlsplit(url)
    return (u.netloc + (u.path if u.path not in ("", "/") else "")) or url


def _pct(v) -> str:
    return "—" if v is None else (f"{v:.1f}%" if v < 10 else f"{v:.0f}%")


def _bytes(n) -> str:
    if n is None:
        return "—"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def plants(g: dict) -> list[dict]:
    return [p for b in g.get("beds") or [] for p in b["plants"]]


def problems(g: dict, reachable: bool = True, error: str | None = None, disk_bad: float = DISK_BAD) -> list[Problem]:
    """What is wrong in one garden right now. ``disk_bad`` lets the caller keep a hysteresis."""
    if not reachable:
        return [Problem("unreachable", "unreachable", "bad", f"not answering ({error or 'no answer'})", "🌫")]
    if not g.get("available"):
        return []
    out: list[Problem] = []
    guest = (g.get("sources") or {}).get("containers") == "proxmox"
    for p in plants(g):
        extra = f" — {p['status_text']}" if p.get("status_text") else ""
        if p["status"] == "sick":
            out.append(Problem(f"plant:{p['name']}:sick", "plants", "bad", f"{p['name']} is unhealthy{extra}", "🥀"))
        elif p["status"] == "wilted":
            what = "should be running and is stopped" if guest else "stopped unexpectedly"
            out.append(Problem(f"plant:{p['name']}:wilted", "plants", "bad", f"{p['name']} {what}{extra}", "🍂"))
    for s in (g.get("sites") or {}).get("list") or []:
        name = site_name(s["url"])
        if not s["up"]:
            out.append(Problem(f"site:{s['url']}", "sites", "bad", f"{name} does not answer", "🦋"))
        if s.get("cert_error"):
            out.append(Problem(f"cert:{s['url']}", "certs", "bad", f"the certificate of {name} is not valid: {s['cert_error']}", "🔒"))
        elif s.get("cert_warn") and s.get("cert_days") is not None:
            d = s["cert_days"]
            when = "has expired" if d < 0 else ("expires today" if d == 0 else f"expires in {d} day{'s' if d != 1 else ''}")
            out.append(Problem(f"cert:{s['url']}", "certs", "warn", f"the certificate of {name} {when}", "🔒"))
    h = g.get("host") or {}
    if h.get("disk") is not None and h["disk"] >= disk_bad:
        free = f" ({_bytes(h.get('disk_free'))} free)" if h.get("disk_free") is not None else ""
        out.append(Problem("disk", "disk", "bad", f"the disk is {_pct(h['disk'])} full{free}", "💧"))
    if h.get("ram") is not None and h["ram"] >= RAM_BAD:
        out.append(Problem("memory", "memory", "warn", f"memory is {_pct(h['ram'])} used", "🌫"))
    if g.get("weather") == "stormy":
        load = f", load {h['load1']:.1f} on {h.get('cores') or 1} cores" if h.get("load1") is not None else ""
        out.append(Problem("storm", "storm", "warn", f"CPU storm: {_pct(h.get('cpu'))}{load}", "⛈"))
    u = g.get("updates") or {}
    if u.get("security"):
        n = u["security"]
        out.append(Problem("security", "security", "info", f"{n} security update{'s' if n != 1 else ''} waiting", "🟣"))
    if u.get("reboot_required"):
        why = f" ({u['reboot_reason']})" if u.get("reboot_reason") else ""
        out.append(Problem("reboot", "reboot", "info", f"a reboot is required{why}", "🪧"))
    return out


def assess(g: dict, reachable: bool = True, error: str | None = None) -> dict:
    """{"score", "tone": ok|warn|bad|muted, "label", "why": [...]}: the same order as the greenhouse page."""
    if not reachable:
        return {"score": 1000, "tone": "bad", "label": "Not answering", "why": [error or "no answer"]}
    if not g.get("available"):
        return {"score": 900, "tone": "muted", "label": "No data", "why": ["the data source does not answer"]}
    ps, h, u, why, score = plants(g), g.get("host") or {}, g.get("updates") or {}, [], 0
    wilted = sum(1 for p in ps if p["status"] == "wilted")
    sick = sum(1 for p in ps if p["status"] == "sick")
    sites = g.get("sites") or {}
    down = (sites.get("total") or 0) - (sites.get("up") or 0)
    certs = sites.get("cert_warn") or 0
    if wilted:
        score += 100 * wilted
        why.append(f"{wilted} stopped unexpectedly")
    if sick:
        score += 80 * sick
        why.append(f"{sick} unhealthy")
    if down:
        score += 90 * down
        why.append(f"{down} site{'s' if down != 1 else ''} down")
    if certs:
        score += 15 * certs
        why.append(f"{certs} certificate{'s' if certs != 1 else ''} expiring")
    disk = h.get("disk")
    if disk is not None and disk >= DISK_WARN:
        score += 60 if disk >= DISK_BAD else 20
        why.append(f"disk {_pct(disk)}")
    if h.get("ram") is not None and h["ram"] >= 90:
        score += 30
        why.append(f"memory {_pct(h['ram'])}")
    if g.get("weather") == "stormy":
        score += 30
        why.append("CPU storm")
    if u.get("security"):
        score += 10
        why.append(f"{u['security']} security update{'s' if u['security'] != 1 else ''}")
    if u.get("reboot_required"):
        score += 5
        d = u.get("reboot_days")
        why.append("reboot waiting" + (f" {'30+' if u.get('reboot_days_capped') else d} d" if d is not None else ""))
    tone = "bad" if score >= 80 else ("warn" if score >= 10 else "ok")
    return {"score": score, "tone": tone, "label": {"bad": "Needs you", "warn": "Have a look", "ok": "All fine"}[tone], "why": why}
