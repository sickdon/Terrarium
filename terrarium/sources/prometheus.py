"""Read everything from a Prometheus-compatible API (Prometheus, VictoriaMetrics, Mimir, Thanos...).

Expected exporters, all optional except node_exporter:
  host       node_exporter
  containers cAdvisor (running containers only, no healthchecks: use the Docker source for those)
  sites      blackbox_exporter (probe_success, probe_duration_seconds, probe_ssl_earliest_cert_expiry)
  updates    the apt textfile collector of node-exporter-textfile-collector-scripts
             (apt_upgrades_pending, node_reboot_required)
``selector`` narrows every node_exporter query to one machine, e.g. 'instance="web1:9100"'.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request


IDLE, ROOT, NOT_LO = 'mode="idle"', 'mountpoint="/"', 'device!="lo"'


class Unavailable(Exception):
    pass


class Prometheus:
    name = "prometheus"

    def __init__(self, url: str, selector: str = "", timeout: float = 5.0, headers: dict | None = None):
        self.url = url.rstrip("/")
        self.sel = selector.strip()
        self.timeout = timeout
        self.headers = headers or {}

    # ---------------------------------------------------------------- http
    def _http_get(self, url: str) -> bytes:           # replaced in the tests
        req = urllib.request.Request(url, headers={"Accept": "application/json", **self.headers})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:   # noqa: S310 - URL from configuration
            return r.read(8 * 1024 * 1024)

    def query(self, expr: str) -> list[dict]:
        try:
            d = json.loads(self._http_get(f"{self.url}/api/v1/query?" + urllib.parse.urlencode({"query": expr})))
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise Unavailable(type(e).__name__) from None
        if d.get("status") != "success":
            raise Unavailable(str(d.get("error", "bad response"))[:200])
        return [{"metric": r.get("metric", {}), "value": float(r["value"][1])} for r in d["data"]["result"]]

    def value(self, expr: str) -> float | None:
        r = self.query(expr)
        return r[0]["value"] if r else None

    def _s(self, extra: str = "") -> str:
        parts = [p for p in (self.sel, extra) if p]
        return "{" + ",".join(parts) + "}"

    # ---------------------------------------------------------------- parts
    def host(self) -> dict | None:
        s, v = self._s, self.value
        try:
            cpu = v(f"100 * (1 - avg(rate(node_cpu_seconds_total{s(IDLE)}[5m])))")
            tot, avail = v(f"node_memory_MemTotal_bytes{s()}"), v(f"node_memory_MemAvailable_bytes{s()}")
            if cpu is None or not tot:
                return None
            sw_tot, sw_free = v(f"node_memory_SwapTotal_bytes{s()}"), v(f"node_memory_SwapFree_bytes{s()}")
            size = v(f"node_filesystem_size_bytes{s(ROOT)}")
            free = v(f"node_filesystem_avail_bytes{s(ROOT)}")
            net = v(f"sum(rate(node_network_receive_bytes_total{s(NOT_LO)}[5m]))"
                    f" + sum(rate(node_network_transmit_bytes_total{s(NOT_LO)}[5m]))")
            boot = v(f"node_boot_time_seconds{s()}")
            cores = v(f"count(node_cpu_seconds_total{s(IDLE)})")
            return {
                "cpu": cpu, "ram": 100 * (1 - (avail or 0) / tot), "ram_used": tot - (avail or 0), "ram_total": tot,
                "swap": 100 * (1 - (sw_free or 0) / sw_tot) if sw_tot else None,
                "disk": 100 * (1 - (free or 0) / size) if size else None, "disk_free": free, "disk_total": size,
                "load1": v(f"node_load1{s()}"), "load5": v(f"node_load5{s()}"), "load15": v(f"node_load15{s()}"),
                "cores": int(cores or 1), "net_bps": net, "uptime_s": time.time() - boot if boot else None,
            }
        except Unavailable:
            return None

    def containers(self) -> list[dict] | None:
        try:
            r = self.query('container_start_time_seconds{name!=""}')
        except Unavailable:
            return None
        if not r:
            return None
        now, seen, out = time.time(), set(), []
        for x in r:
            m = x["metric"]
            name = m.get("name", "")
            if name in seen:
                continue
            seen.add(name)
            out.append({"name": name, "project": m.get("container_label_com_docker_compose_project", ""),
                        "running": True, "health": None, "age_s": max(0.0, now - x["value"]),
                        "image": m.get("image", "")})
        return out

    def sites(self) -> list[dict] | None:
        try:
            up = self.query("probe_success")
            dur = {x["metric"].get("instance", ""): x["value"] for x in self.query("probe_duration_seconds")}
        except Unavailable:
            return None
        if not up:
            return None
        try:
            expiry = {x["metric"].get("instance", ""): x["value"] for x in self.query("probe_ssl_earliest_cert_expiry")}
        except Unavailable:
            expiry = {}
        out = []
        for x in up:
            url = x["metric"].get("instance", "")
            site = {"url": url, "up": x["value"] >= 1, "latency_s": dur.get(url)}
            if url in expiry:
                site.update(cert_days=round((expiry[url] - time.time()) / 86400, 1), cert_expires=int(expiry[url]))
            out.append(site)
        return out

    def updates(self) -> dict | None:
        try:
            pending = self.value("sum(apt_upgrades_pending)")
            if pending is None:
                return None
            security = self.value('sum(apt_upgrades_pending{origin=~".*[Ss]ecurity.*"})') or 0
            reboot = (self.value("max(node_reboot_required)") or 0) >= 1
        except Unavailable:
            return None
        return {"pending": int(pending), "security": int(security), "reboot_required": reboot, "reboot_since": None}
