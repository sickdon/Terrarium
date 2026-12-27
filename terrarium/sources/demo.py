"""A made-up server, so anyone can see the garden without connecting anything.

``scenario`` picks the mood: "calm" (default), "busy", "storm" or "trouble" (a few things broken),
or "proxmox": a home-lab node with VMs and LXC containers.
CPU follows the time of day, so the garden changes while you watch it.
"""
from __future__ import annotations

import math
import time

PROJECTS = {
    "shop": ["shop-web-1", "shop-api-1", "shop-db-1", "shop-worker-1", "shop-migrate-1"],
    "blog": ["blog-web-1", "blog-db-1"],
    "monitoring": ["monitoring-grafana-1", "monitoring-prometheus-1", "monitoring-node-exporter-1"],
    "mail": ["mail-relay-1"],
    "staging": ["staging-web-1", "staging-api-1"],
}
AGES = {"shop-worker-1": 2.5, "mail-relay-1": 11, "blog-web-1": 19, "monitoring-grafana-1": 6, "shop-web-1": 0.2}
NO_HEALTHCHECK = {"shop-worker-1", "monitoring-node-exporter-1", "mail-relay-1"}
SITES = ["https://shop.example.org", "https://blog.example.org", "https://status.example.org"]
SCENARIOS = ("calm", "busy", "storm", "trouble", "proxmox")
# name, kind, pool, days old, state (running | wilted = stopped but starts at boot | parked)
GUESTS = [("router", "qemu", "network", 210, "running"), ("pihole", "lxc", "network", 120, "running"),
          ("home-assistant", "qemu", "home", 95, "running"), ("jellyfin", "lxc", "media", 33, "running"),
          ("immich", "lxc", "media", 12, "running"), ("nextcloud", "lxc", "", 64, "running"),
          ("docker-host", "qemu", "", 150, "running"), ("backup", "lxc", "", 80, "wilted"),
          ("win11-lab", "qemu", "", 20, "parked")]


class Demo:
    name = "demo"

    def __init__(self, scenario: str = "calm"):
        self.scenario = scenario if scenario in SCENARIOS else "calm"
        self.started = time.time()

    def snapshot(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        if self.scenario == "proxmox":
            return self._proxmox(now)
        hour = (now % 86400) / 3600
        wave = (math.sin((hour - 9) / 24 * 2 * math.pi) + 1) / 2          # busier in the afternoon
        jitter = (math.sin(now / 37) + math.sin(now / 11)) / 2
        cpu = {"calm": 3 + 6 * wave, "busy": 30 + 20 * wave, "storm": 92, "trouble": 14 + 8 * wave}[self.scenario]
        cpu = max(0.5, cpu + 2 * jitter)
        cores = 4
        load = cpu / 100 * cores * (1.9 if self.scenario == "storm" else 1)
        ram = {"calm": 46, "busy": 71, "storm": 88, "trouble": 64}[self.scenario] + 2 * jitter
        disk = {"calm": 41, "busy": 63, "storm": 86, "trouble": 82}[self.scenario]
        total_ram, total_disk = 8e9, 80e9
        trouble = self.scenario == "trouble"
        containers = []
        for project, names in PROJECTS.items():
            for n in names:
                c = {"name": n, "project": project, "running": True, "health": "healthy",
                     "age_s": AGES.get(n, 40) * 86400, "restarts": 0, "image": f"example/{n.rsplit('-', 1)[0]}:latest"}
                if n in NO_HEALTHCHECK:
                    c["health"] = None
                if n.endswith("migrate-1"):
                    c.update(running=False, health=None, oneshot_ok=True, status="Exited (0) 3 days ago")
                if project == "staging":
                    c.update(running=False, health=None, parked=True, status="Exited (0) 2 weeks ago")
                if trouble and n == "shop-api-1":
                    c.update(health="unhealthy", restarts=4, status="Up 2 hours (unhealthy)")
                if trouble and n == "blog-db-1":
                    c.update(running=False, health=None, status="Exited (137) 12 minutes ago")
                if c.get("running") and not c.get("status"):
                    c["status"] = f"Up {int(c['age_s'] // 86400)} days" + (f" ({c['health']})" if c["health"] else "")
                containers.append(c)
        if self.scenario in ("busy", "trouble"):
            containers.append({"name": "shop-test-run-7f3a", "project": "shop-test", "running": True})
            containers.append({"name": "eager_turing", "project": "", "running": True})
        sites = [{"url": u, "up": not (trouble and "blog" in u), "latency_s": 0.08 + 0.05 * i + 0.02 * jitter}
                 for i, u in enumerate(SITES)]
        for site, days in zip(sites, (62, 41, 9 if self.scenario in ("busy", "trouble") else 75)):
            site.update(cert_days=days - (now - self.started) / 86400, cert_expires=int(self.started + days * 86400))
        return {
            "host": {"cpu": cpu, "ram": ram, "ram_used": total_ram * ram / 100, "ram_total": total_ram, "swap": 3.0,
                     "disk": disk, "disk_free": total_disk * (1 - disk / 100), "disk_total": total_disk,
                     "load1": load, "load5": load * .9, "load15": load * .8, "cores": cores,
                     "net_bps": {"calm": 20e3, "busy": 900e3, "storm": 6e6, "trouble": 150e3}[self.scenario] * (1 + .3 * jitter),
                     "uptime_s": 41 * 86400},
            "containers": containers,
            "sites": sites,
            "updates": {"pending": {"calm": 3, "busy": 17, "storm": 26, "trouble": 41}[self.scenario],
                        "security": {"calm": 0, "busy": 1, "storm": 2, "trouble": 3}[self.scenario],
                        "reboot_required": self.scenario != "calm", "reboot_since": now - 9 * 86400,
                        "reboot_reason": "kernel 6.8.0-58-generic is installed, 6.8.0-51-generic is running"},
        }

    def _proxmox(self, now: float) -> dict:
        jitter = (math.sin(now / 37) + math.sin(now / 11)) / 2
        guests = []
        for i, (name, kind, pool, days, state) in enumerate(GUESTS):
            running = state == "running"
            label = "VM" if kind == "qemu" else "LXC"
            guests.append({"name": name, "project": pool or ("vms" if kind == "qemu" else "lxc"), "running": running,
                           "health": None, "oneshot_ok": False, "parked": state == "parked", "age_s": days * 86400,
                           "restarts": 0, "image": f"{label} {100 + i}",
                           "status": "running" if running else ("stopped · start at boot is on" if state == "wilted" else "stopped")})
        cpu = max(1.0, 11 + 4 * jitter)
        return {
            "host": {"cpu": cpu, "ram": 68 + jitter, "ram_used": 64e9 * .68, "ram_total": 64e9, "swap": None,
                     "disk": 57, "disk_free": 1e12 * .43, "disk_total": 1e12, "load1": 1.4 + jitter, "load5": 1.3,
                     "load15": 1.2, "cores": 16, "net_bps": 2.4e6 * (1 + .3 * jitter), "uptime_s": 23 * 86400},
            "containers": guests,
            "sites": None,
            "updates": {"pending": 14, "security": 0, "reboot_required": True, "reboot_since": None,
                        "reboot_reason": "kernel 6.8.12-5-pve is installed, 6.8.12-4-pve is running"},
        }
