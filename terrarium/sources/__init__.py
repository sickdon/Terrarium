"""Where the numbers come from. Each part of a snapshot (host, containers, sites, updates) has its own
provider, so you can mix them: host from /proc, containers from Docker, sites from built-in checks...

``from_env()`` reads the configuration from environment variables (see the README):

  TERRARIUM_DEMO=calm|busy|storm|trouble   a made-up server, nothing else needed
  PROMETHEUS_URL=http://prometheus:9090    host, containers (cAdvisor), sites (blackbox), updates (apt)
  PROMETHEUS_SELECTOR='instance="web1:9100"'
  DOCKER_URL=unix:///var/run/docker.sock   containers with healthchecks (use a read-only socket proxy)
  TERRARIUM_PARKED=staging-web-1,...       containers stopped on purpose
  TERRARIUM_SITES=https://a.example,...    built-in website checks
  TERRARIUM_PROC=/proc  TERRARIUM_DISK_PATH=/   the local host (default when no Prometheus)
  TERRARIUM_UPDATES_FILE=/var/lib/update-notifier/updates-available   Ubuntu's update summary
  TERRARIUM_BOOT_DIR=/boot                 installed kernels, to notice a pending reboot
  TERRARIUM_REBOOT_FILE=/var/run/reboot-required
"""
from __future__ import annotations

import logging
import os
import time

from .demo import Demo
from .docker import Docker
from .local import Local
from .probes import Probes
from .prometheus import Prometheus

log = logging.getLogger("terrarium.sources")
PARTS = ("host", "containers", "sites", "updates")


class Composite:
    """One provider per part; a provider that fails gives None for its part, never an exception."""

    def __init__(self, providers: dict):
        self.providers = providers

    def describe(self) -> dict[str, str]:
        return {k: getattr(p, "name", type(p).__name__) for k, p in self.providers.items() if p is not None}

    def snapshot(self) -> dict:
        out = {}
        for part in PARTS:
            p = self.providers.get(part)
            try:
                out[part] = getattr(p, part)() if p is not None else None
            except Exception as e:   # noqa: BLE001 - one broken provider must not blank the whole garden
                log.warning("%s from %s failed: %s", part, getattr(p, "name", p), e)
                out[part] = None
        return out


class _DemoParts:
    @property
    def name(self) -> str:
        return "proxmox" if self.demo.scenario == "proxmox" else "demo"

    def __init__(self, demo: Demo):
        self.demo = demo
        self._snap, self._at = None, 0.0

    def _get(self, part):
        if time.time() - self._at > 5:
            self._snap, self._at = self.demo.snapshot(), time.time()
        return self._snap[part]

    def host(self): return self._get("host")
    def containers(self): return self._get("containers")
    def sites(self): return self._get("sites")
    def updates(self): return self._get("updates")


def from_env(env: dict | None = None) -> Composite:
    env = os.environ if env is None else env
    if env.get("TERRARIUM_DEMO"):
        d = _DemoParts(Demo(env["TERRARIUM_DEMO"]))
        return Composite({part: d for part in PARTS})
    providers: dict = {part: None for part in PARTS}
    if env.get("PROMETHEUS_URL"):
        prom = Prometheus(env["PROMETHEUS_URL"], env.get("PROMETHEUS_SELECTOR", ""))
        providers.update(host=prom, containers=prom, sites=prom, updates=prom)
    else:
        local = Local(env.get("TERRARIUM_PROC", "/proc"), env.get("TERRARIUM_DISK_PATH", "/"),
                      env.get("TERRARIUM_REBOOT_FILE", "/var/run/reboot-required"),
                      updates_file=env.get("TERRARIUM_UPDATES_FILE", "/var/lib/update-notifier/updates-available"),
                      boot_dir=env.get("TERRARIUM_BOOT_DIR", "/boot"))
        providers.update(host=local, updates=local)
    if env.get("DOCKER_URL"):
        parked = {x.strip() for x in env.get("TERRARIUM_PARKED", "").split(",") if x.strip()}
        providers["containers"] = Docker(env["DOCKER_URL"], parked)
    if env.get("TERRARIUM_SITES"):
        providers["sites"] = Probes([x.strip() for x in env["TERRARIUM_SITES"].split(",") if x.strip()])
    return Composite(providers)
