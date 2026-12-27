"""Run the Terrarium server:  python -m terrarium  (see --help and the README)."""
from __future__ import annotations

import argparse
import logging
import os
import re
import socket
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from . import __version__, alerts, i18n, notify, place, sources
from .greenhouse import Greenhouse, LocalGarden, ProxmoxCluster, RemoteGarden, parse_gardens, slug
from .server import Collector, serve
from .sources.docker import Docker
from .sources.proxmox import ProxmoxAPI
from .store import Store

DEMOS = ["calm", "busy", "storm", "trouble", "proxmox", "greenhouse"]
OFF = ("0", "off", "false", "no")


def _location(env, zone: str | None) -> dict | None:
    """TERRARIUM_LAT/LON, or the main city of the machine's time zone, or None (the browser guesses)."""
    try:
        return {"lat": float(env["TERRARIUM_LAT"]), "lon": float(env["TERRARIUM_LON"])}
    except (KeyError, ValueError):
        return place.coordinates(zone)


def _local_name(env, src) -> str:
    if env.get("TERRARIUM_NAME"):
        return env["TERRARIUM_NAME"]
    docker = src.providers.get("containers")
    if isinstance(docker, Docker):
        name = docker.host_name()          # inside a container, the host's name comes from Docker
        if name:
            return name
    return socket.gethostname()


def build_greenhouse(env, demo: str | None, data: str | None, tz, location) -> Greenhouse:
    """Every garden this process shows, from the environment (see the README)."""
    taken: set[str] = set()
    lang = i18n.pick(env)

    zone = getattr(tz, "key", None)

    def collector(src, name: str, db: str):
        store = Store(os.path.join(data, db)) if data else None
        return Collector(src, store, tz, location, name=name, lang=lang, timezone=zone), store

    if demo == "greenhouse":
        gardens = []
        for name, scenario in (("web-1", "calm"), ("shop", "trouble"), ("pve", "proxmox"), ("build", "storm"), ("nas", "busy")):
            c, s = collector(sources.from_env({"TERRARIUM_DEMO": scenario}), name, f"demo-{name}.db")
            gardens.append(LocalGarden(slug(name, taken), name, c, s, kind="proxmox" if scenario == "proxmox" else "local"))
        gardens.append(RemoteGarden(slug("backup", taken), "backup", "http://127.0.0.1:9", timeout=2))   # nobody answers
        return Greenhouse(gardens)

    gardens: list = []
    clusters: list = []
    cfg = dict(env)
    if demo:
        cfg["TERRARIUM_DEMO"] = demo
    if demo or env.get("TERRARIUM_LOCAL", "on").lower() not in OFF:
        src = sources.from_env(cfg)
        name = env.get("TERRARIUM_NAME") or (demo and "demo") or _local_name(env, src)
        c, s = collector(src, name, "terrarium.db")
        gardens.append(LocalGarden(slug(name, taken), name, c, s, kind="proxmox" if demo == "proxmox" else "local"))
    if demo:
        return Greenhouse(gardens)

    if env.get("TERRARIUM_GARDENS"):
        token = env.get("TERRARIUM_GARDENS_TOKEN", "")
        for name, url in parse_gardens(env["TERRARIUM_GARDENS"]):
            gardens.append(RemoteGarden(slug(name, taken), name, url, token))

    if env.get("PROXMOX_URL"):
        api = ProxmoxAPI(env["PROXMOX_URL"], env.get("PROXMOX_TOKEN", ""), env.get("PROXMOX_FINGERPRINT", ""),
                         verify=env.get("PROXMOX_VERIFY_TLS", "true").lower() not in OFF)
        only = [n.strip() for n in env.get("PROXMOX_NODES", "").split(",") if n.strip()] or None
        db = lambda node: "proxmox-" + re.sub(r"[^A-Za-z0-9.-]", "_", node).lstrip(".") + ".db"   # noqa: E731
        clusters.append(ProxmoxCluster(api, lambda src, node: collector(src, node, db(node)), only, taken))

    return Greenhouse(gardens, clusters)


def test_notify(env, log) -> int:
    """terrarium --test-notify: one message to every channel, and a line per channel on the terminal."""
    try:
        channels = notify.from_env(env)
    except ValueError as e:
        log.error("%s", e)
        return 2
    if not channels:
        print("No notification channel is configured: set TERRARIUM_NTFY, TERRARIUM_TELEGRAM_TOKEN and "
              "TERRARIUM_TELEGRAM_CHAT, TERRARIUM_WEBHOOK or TERRARIUM_SMTP (see the README).")
        return 2
    name = env.get("TERRARIUM_NAME") or socket.gethostname()
    url = env.get("TERRARIUM_URL", "").rstrip("/") or None
    lang = i18n.pick(env)
    m = {"title": "🌱 " + i18n.t(lang, "{name}: Terrarium can reach you", name=name), "severity": "info",
         "url": url and url + "/", "events": [],
         "text": i18n.t(lang, "This is a test message. From now on the garden tells you here when something goes wrong, "
                              "and when it is fine again.")}
    failed = 0
    for kind, err in notify.deliver(channels, m):
        print(f"{kind:9} {'sent' if err is None else 'FAILED: ' + err}")
        failed += err is not None
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    env = os.environ
    p = argparse.ArgumentParser(prog="terrarium", description="Your server, drawn as a living garden.")
    p.add_argument("--host", default=env.get("TERRARIUM_HOST", "127.0.0.1"), help="address to bind (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=int(env.get("TERRARIUM_PORT", "8080")))
    p.add_argument("--data", default=env.get("TERRARIUM_DATA", "./terrarium-data"), help="folder for the SQLite files")
    p.add_argument("--demo", choices=DEMOS, default=env.get("TERRARIUM_DEMO") or None,
                   help="draw a made-up server (or a whole greenhouse) instead of a real one")
    p.add_argument("--no-diary", action="store_true", help="do not store samples or write the diary")
    p.add_argument("--test-notify", action="store_true",
                   help="send a test message to every notification channel configured, then exit")
    p.add_argument("--version", action="version", version=f"terrarium {__version__}")
    a = p.parse_args(argv)
    logging.basicConfig(level=env.get("TERRARIUM_LOG", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("terrarium")

    if a.test_notify:
        return test_notify(env, log)
    zone = place.zone(env)
    tz = ZoneInfo(zone) if zone else datetime.now().astimezone().tzinfo
    location = _location(env, zone)
    log.info("time zone %s, sun and moon %s", zone or "unknown",
             f"at {location['lat']}, {location['lon']}" if location else "from the time zone of the browser")
    try:
        house = build_greenhouse(env, a.demo, None if a.no_diary else a.data, tz, location)
    except ValueError as e:
        log.error("%s", e)
        return 2
    house.start()
    if not house.gardens():
        why = next((c.error for c in house.clusters if c.error), None)
        log.error("nothing to draw: %s", f"Proxmox: {why}" if why else
                  "TERRARIUM_LOCAL is off and no TERRARIUM_GARDENS or PROXMOX_URL is set")
        house.stop()
        return 2
    try:
        watcher = alerts.from_env(env, house, None if a.no_diary else a.data)
    except ValueError as e:
        log.error("%s", e)
        house.stop()
        return 2
    if watcher:
        watcher.start()
        log.info("notifications: %s", ", ".join(c.kind for c in watcher.channels))
    token = env.get("TERRARIUM_TOKEN", "")
    hosts = {h.strip().lower() for h in env.get("TERRARIUM_HOSTS", "").split(",") if h.strip()} or None
    httpd = serve(house, a.host, a.port, token, hosts, i18n.pick(env))
    names = ", ".join(f"{g.name} ({g.kind})" for g in house.gardens())
    log.info("serving on http://%s:%d — gardens: %s%s", a.host, a.port, names, " — API token required" if token else "")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if watcher:
            watcher.stop()
        house.stop()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
