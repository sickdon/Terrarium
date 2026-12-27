"""How much a garden needs you, in one place: the greenhouse order, /api/summary and /metrics agree.

``problems()`` lists what is wrong right now, one entry per thing (a plant, a site, the disk...), each
with a stable key: the notifications send a message when a key appears and when it goes away.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

from .i18n import t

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


def problems(g: dict, reachable: bool = True, error: str | None = None, disk_bad: float = DISK_BAD,
             lang: str | None = None) -> list[Problem]:
    """What is wrong in one garden right now. ``disk_bad`` lets the caller keep a hysteresis."""
    if not reachable:
        return [Problem("unreachable", "unreachable", "bad",
                        t(lang, "not answering ({error})", error=error or t(lang, "no answer")), "🌫")]
    if not g.get("available"):
        return []
    out: list[Problem] = []
    guest = (g.get("sources") or {}).get("containers") == "proxmox"
    for p in plants(g):
        extra = f" — {p['status_text']}" if p.get("status_text") else ""
        if p["status"] == "sick":
            out.append(Problem(f"plant:{p['name']}:sick", "plants", "bad",
                               t(lang, "{name} is unhealthy{extra}", name=p["name"], extra=extra), "🥀"))
        elif p["status"] == "wilted":
            what = "{name} should be running and is stopped{extra}" if guest else "{name} stopped unexpectedly{extra}"
            out.append(Problem(f"plant:{p['name']}:wilted", "plants", "bad", t(lang, what, name=p["name"], extra=extra), "🍂"))
    for s in (g.get("sites") or {}).get("list") or []:
        name = site_name(s["url"])
        if not s["up"]:
            out.append(Problem(f"site:{s['url']}", "sites", "bad", t(lang, "{name} does not answer", name=name), "🦋"))
        if s.get("cert_error"):
            out.append(Problem(f"cert:{s['url']}", "certs", "bad",
                               t(lang, "the certificate of {name} is not valid: {why}", name=name, why=s["cert_error"]), "🔒"))
        elif s.get("cert_warn") and s.get("cert_days") is not None:
            d = s["cert_days"]
            when = ("the certificate of {name} has expired" if d < 0 else "the certificate of {name} expires today" if d == 0
                    else "the certificate of {name} expires in 1 day" if d == 1 else "the certificate of {name} expires in {n} days")
            out.append(Problem(f"cert:{s['url']}", "certs", "warn", t(lang, when, name=name, n=d), "🔒"))
    h = g.get("host") or {}
    if h.get("disk") is not None and h["disk"] >= disk_bad:
        free = t(lang, " ({free} free)", free=_bytes(h["disk_free"])) if h.get("disk_free") is not None else ""
        out.append(Problem("disk", "disk", "bad", t(lang, "the disk is {pct} full{free}", pct=_pct(h["disk"]), free=free), "💧"))
    if h.get("ram") is not None and h["ram"] >= RAM_BAD:
        out.append(Problem("memory", "memory", "warn", t(lang, "memory is {pct} used", pct=_pct(h["ram"])), "🌫"))
    if g.get("weather") == "stormy":
        load = t(lang, ", load {load} on {cores} cores", load=f"{h['load1']:.1f}", cores=h.get("cores") or 1) \
            if h.get("load1") is not None else ""
        out.append(Problem("storm", "storm", "warn", t(lang, "CPU storm: {pct}{load}", pct=_pct(h.get("cpu")), load=load), "⛈"))
    u = g.get("updates") or {}
    if u.get("security"):
        n = u["security"]
        out.append(Problem("security", "security", "info",
                           t(lang, "1 security update waiting" if n == 1 else "{n} security updates waiting", n=n), "🟣"))
    if u.get("reboot_required"):
        why = f" ({u['reboot_reason']})" if u.get("reboot_reason") else ""
        out.append(Problem("reboot", "reboot", "info", t(lang, "a reboot is required{why}", why=why), "🪧"))
    return out


def assess(g: dict, reachable: bool = True, error: str | None = None, lang: str | None = None) -> dict:
    """{"score", "tone": ok|warn|bad|muted, "label", "why": [...]}: the same order as the greenhouse page."""
    if not reachable:
        return {"score": 1000, "tone": "bad", "label": t(lang, "Not answering"), "why": [error or t(lang, "no answer")]}
    if not g.get("available"):
        return {"score": 900, "tone": "muted", "label": t(lang, "No data"), "why": [t(lang, "the data source does not answer")]}
    ps, h, u, why, score = plants(g), g.get("host") or {}, g.get("updates") or {}, [], 0
    wilted = sum(1 for p in ps if p["status"] == "wilted")
    sick = sum(1 for p in ps if p["status"] == "sick")
    sites = g.get("sites") or {}
    down = (sites.get("total") or 0) - (sites.get("up") or 0)
    certs = sites.get("cert_warn") or 0
    if wilted:
        score += 100 * wilted
        why.append(t(lang, "1 stopped unexpectedly" if wilted == 1 else "{n} stopped unexpectedly", n=wilted))
    if sick:
        score += 80 * sick
        why.append(t(lang, "1 unhealthy" if sick == 1 else "{n} unhealthy", n=sick))
    if down:
        score += 90 * down
        why.append(t(lang, "1 site down" if down == 1 else "{n} sites down", n=down))
    if certs:
        score += 15 * certs
        why.append(t(lang, "1 certificate expiring" if certs == 1 else "{n} certificates expiring", n=certs))
    disk = h.get("disk")
    if disk is not None and disk >= DISK_WARN:
        score += 60 if disk >= DISK_BAD else 20
        why.append(t(lang, "disk {pct}", pct=_pct(disk)))
    if h.get("ram") is not None and h["ram"] >= 90:
        score += 30
        why.append(t(lang, "memory {pct}", pct=_pct(h["ram"])))
    if g.get("weather") == "stormy":
        score += 30
        why.append(t(lang, "CPU storm"))
    if u.get("security"):
        score += 10
        why.append(t(lang, "1 security update" if u["security"] == 1 else "{n} security updates", n=u["security"]))
    if u.get("reboot_required"):
        score += 5
        d = u.get("reboot_days")
        why.append(t(lang, "reboot waiting {d} d", d="30+" if u.get("reboot_days_capped") else d) if d is not None
                   else t(lang, "reboot waiting"))
    tone = "bad" if score >= 80 else ("warn" if score >= 10 else "ok")
    label = {"bad": "Needs you", "warn": "Have a look", "ok": "All fine"}[tone]
    return {"score": score, "tone": tone, "label": t(lang, label), "why": why}
