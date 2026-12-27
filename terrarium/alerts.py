"""Notifications: the garden tells you when something starts to go wrong, and when it is fine again.

Every minute the watcher lists the problems of every garden (``health.problems``). A problem is sent
once it has lasted a little while (a container restarting for a few seconds is not news), and its
recovery once it has been gone for two checks. Everything that changed in the same minute goes out
as one message. With a data folder the state is kept in alerts.json, so a restart does not repeat
what you already know.

  TERRARIUM_URL=https://garden.example.com     links in the messages
  TERRARIUM_ALERTS_OFF=reboot,security         kinds you do not want: unreachable, nodata, plants,
                                               sites, certs, disk, memory, storm, security, reboot
  TERRARIUM_ALERTS_RECOVERY=off                no "fine again" messages
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path

from . import health, i18n, notify
from .i18n import t

log = logging.getLogger("terrarium.alerts")
KINDS = ("unreachable", "nodata", "plants", "sites", "certs", "disk", "memory", "storm", "security", "reboot")
# checks (minutes) a problem must last before it is sent
AFTER = {"unreachable": 3, "nodata": 3, "plants": 2, "sites": 2, "certs": 1, "disk": 2, "memory": 5,
         "storm": 10, "security": 1, "reboot": 1}
CLEAR_AFTER = 2
DISK_CLEAR = 85          # once the disk alert is out, it is fine again only below this
MAX_LINES = 25
RANK = {"bad": 3, "warn": 2, "info": 1, "ok": 0}


def _ago(seconds: float, lang: str | None = None) -> str:
    m = max(1, round(seconds / 60))
    if m < 90:
        return t(lang, "{m} min", m=m)
    h = round(m / 60)
    return t(lang, "{h} h", h=h) if h < 48 else t(lang, "{d} days", d=round(h / 24))


def recovered(kind: str, key: str, g: dict, since: float | None, now: float, lang: str | None = None) -> str | None:
    """The "fine again" line of a problem that went away, from the garden as it is now."""
    h = g.get("host") or {}
    pct = health._pct
    if kind == "unreachable":
        return t(lang, "answers again (silent for {ago})", ago=_ago(now - since, lang)) if since else t(lang, "answers again")
    if kind == "nodata":
        return t(lang, "its data source answers again")
    if kind == "plants":
        name = key.split(":", 1)[1].rsplit(":", 1)[0]
        p = next((p for p in health.plants(g) if p["name"] == name), None)
        if p is None:
            return t(lang, "{name} is gone from the garden", name=name)
        if p["status"] in ("sick", "wilted"):
            return None                       # it went from one problem to the other: that one is news
        text = ("{name} is healthy again" if p["status"] == "blooming" else
                "{name} is running again" if p["status"] in ("green", "starting") else "{name} is stopped on purpose again")
        return t(lang, text, name=name)
    if kind in ("sites", "certs"):
        url = key.split(":", 1)[1]
        s = next((s for s in (g.get("sites") or {}).get("list") or [] if s["url"] == url), None)
        name = health.site_name(url)
        if kind == "sites":
            return t(lang, "{name} answers again" if s else "{name} is no longer checked", name=name)
        days = s.get("cert_days") if s else None
        if days is None:
            return t(lang, "the certificate of {name} is fine again", name=name)
        return t(lang, "the certificate of {name} is fine again ({days} days left)", name=name, days=days)
    if kind == "disk":
        return t(lang, "the disk is down to {pct}", pct=pct(h.get("disk")))
    if kind == "memory":
        return t(lang, "memory is down to {pct}", pct=pct(h.get("ram")))
    if kind == "storm":
        return t(lang, "the storm is over (CPU {pct})", pct=pct(h.get("cpu")))
    if kind == "security":
        return t(lang, "no security updates are waiting any more")
    if kind == "reboot":
        return t(lang, "the reboot sign is gone")
    return t(lang, "fine again")


class Watcher:
    def __init__(self, greenhouse, channels: list, state_path: str | Path | None = None, base_url: str = "",
                 muted: set[str] | None = None, recovery: bool = True, every: int = 60, lang: str | None = None):
        self.house, self.channels = greenhouse, channels
        self.path = Path(state_path) if state_path else None
        self.base_url = base_url.rstrip("/")
        self.muted, self.recovery, self.every, self.lang = muted or set(), recovery, every, lang
        self.state: dict[str, dict] = self._load()
        self._stop = threading.Event()

    # ------------------------------------------------------------------ state
    def _load(self) -> dict:
        if not self.path or not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text())
            return {k: {**v, "seen": 0, "gone": 0} for k, v in data.items() if v.get("notified")}
        except (OSError, ValueError, AttributeError):
            log.warning("alerts: %s is not readable, starting afresh", self.path)
            return {}

    def _save(self) -> None:
        if not self.path:
            return
        keep = {k: {x: v[x] for x in ("gid", "garden", "kind", "key", "since", "notified", "text", "severity")}
                for k, v in self.state.items() if v.get("notified")}
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(keep, indent=1))
            os.replace(tmp, self.path)
        except OSError as e:
            log.warning("alerts: cannot save %s: %s", self.path, e)

    # ------------------------------------------------------------------ one check
    def tick(self, now: float | None = None) -> dict | None:
        """Look at every garden; returns the message sent (or that would be sent), or None."""
        now = time.time() if now is None else now
        gardens = self.house.gardens()
        multi = len(gardens) > 1
        current: dict[str, tuple] = {}
        frozen: set[str] = set()              # gardens we cannot see now: their other problems stay as they are
        views: dict[str, dict] = {}
        for e in gardens:
            if getattr(e, "error", None) == "not checked yet":
                frozen.add(e.id)
                continue
            g = self.house.garden(e.id) or {}
            views[e.id] = g
            disk_bad = DISK_CLEAR if self.state.get(f"{e.id}|disk", {}).get("notified") else health.DISK_BAD
            found = health.problems(g, e.reachable, e.error, disk_bad=disk_bad, lang=self.lang)
            if e.reachable and not g.get("available"):
                found = [health.Problem("nodata", "nodata", "warn", t(self.lang, "its data source does not answer"), "🌑")]
            if not e.reachable or not g.get("available"):
                frozen.add(e.id)
            for p in found:
                if p.kind not in self.muted:
                    current[f"{e.id}|{p.key}"] = (e, p)

        new, fixed = [], []
        for k, (e, p) in current.items():
            st = self.state.setdefault(k, {"gid": e.id, "garden": e.name, "kind": p.kind, "key": p.key, "since": now,
                                           "notified": False, "seen": 0, "gone": 0})
            st.update(seen=st.get("seen", 0) + 1, gone=0, text=p.text, severity=p.severity, icon=p.icon, garden=e.name)
            if not st["notified"] and st["seen"] >= AFTER.get(p.kind, 2):
                st["notified"] = True
                new.append(st)
        names = {e.id for e in gardens}
        for k in [k for k in self.state if k not in current]:
            st = self.state[k]
            if st["gid"] not in names:            # the garden itself is gone (configuration changed)
                del self.state[k]
                continue
            if st["gid"] in frozen and st["kind"] not in ("unreachable", "nodata"):
                continue
            if not st.get("notified"):
                del self.state[k]
                continue
            st["gone"] = st.get("gone", 0) + 1
            if st["gone"] >= CLEAR_AFTER:
                del self.state[k]
                text = recovered(st["kind"], st["key"], views.get(st["gid"], {}), st.get("since"), now, self.lang)
                if self.recovery and text:
                    fixed.append({**st, "text": text})
        if new or fixed:
            self._save()
        if not new and not fixed:
            return None
        m = self.message(new, fixed, multi)
        notify.deliver(self.channels, m)
        log.info("alerts: sent %d new, %d fine again", len(new), len(fixed))
        return m

    def message(self, new: list[dict], fixed: list[dict], multi: bool) -> dict:
        new = sorted(new, key=lambda s: (-RANK.get(s["severity"], 0), s["garden"], s["key"]))
        lines = [(s, s.get("icon") or "•") for s in new] + [(s, "✅") for s in fixed]
        gardens = sorted({s["garden"] for s, _ in lines})
        one_garden = len(gardens) == 1
        out = []
        for s, icon in lines[:MAX_LINES]:
            who = f"{s['garden']} · " if multi and not one_garden else ""
            out.append(f"{icon} {who}{s['text']}")
        if len(lines) > MAX_LINES:
            out.append(t(self.lang, "… and {n} more", n=len(lines) - MAX_LINES))
        severity = max((s["severity"] for s in new), key=lambda x: RANK.get(x, 0), default="ok")
        if len(lines) == 1:
            s, icon = lines[0]
            title = f"{icon} {s['garden']}"
            text = s["text"]                     # not capitalised: it often starts with a container name
        else:
            where = gardens[0] if one_garden else t(self.lang, "{n} gardens", n=len(gardens))
            title = t(self.lang, "Terrarium · {where}: ", where=where) + (t(self.lang, "{n} new", n=len(new)) if new else "") + \
                (" · " if new and fixed else "") + (t(self.lang, "{n} fine again", n=len(fixed)) if fixed else "")
            text = "\n".join(out)
        url = None
        if self.base_url:
            gid = lines[0][0]["gid"]
            url = f"{self.base_url}/g/{gid}" if multi and one_garden else self.base_url + "/"
        return {"title": title[:200], "text": text, "severity": severity, "url": url,
                "events": [{"garden": s["garden"], "kind": s["kind"], "key": s["key"], "text": s["text"],
                            "state": "fine" if icon == "✅" else s["severity"]} for s, icon in lines]}

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        while not self._stop.wait(self.every):
            try:
                self.tick()
            except Exception:   # noqa: BLE001 - keep watching whatever happens
                log.exception("alerts: check failed")

    def start(self) -> None:
        threading.Thread(target=self.run, name="terrarium-alerts", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()


def from_env(env, greenhouse, data: str | None) -> Watcher | None:
    channels = notify.from_env(env)
    if not channels:
        return None
    muted = {k.strip().lower() for k in env.get("TERRARIUM_ALERTS_OFF", "").split(",") if k.strip()}
    unknown = muted - set(KINDS)
    if unknown:
        raise ValueError(f"TERRARIUM_ALERTS_OFF: unknown kind(s) {', '.join(sorted(unknown))}; use {', '.join(KINDS)}")
    return Watcher(greenhouse, channels, os.path.join(data, "alerts.json") if data else None,
                   env.get("TERRARIUM_URL", ""), muted,
                   env.get("TERRARIUM_ALERTS_RECOVERY", "on").lower() not in ("0", "off", "false", "no"),
                   lang=i18n.pick(env))
