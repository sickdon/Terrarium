import http.server
import json
import threading
import urllib.parse

import pytest

from terrarium.sources import Composite, from_env
from terrarium.sources.demo import Demo
from terrarium.sources.docker import container_from_api
from terrarium.sources.local import Local
from terrarium.sources.probes import Probes
from terrarium.sources.prometheus import Prometheus

STAT1 = "cpu  100 0 100 800 0 0 0 0 0 0\ncpu0 1 1 1 1\n"
STAT2 = "cpu  150 0 150 900 0 0 0 0 0 0\ncpu0 1 1 1 1\n"
MEMINFO = "MemTotal:  4000 kB\nMemFree: 500 kB\nMemAvailable: 1000 kB\nSwapTotal: 2000 kB\nSwapFree: 1500 kB\n"
NETDEV = ("Inter-|   Receive |  Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes\n"
          "    lo: 999 0 0 0 0 0 0 0 999 0 0 0 0 0 0 0\n  eth0: 1000 0 0 0 0 0 0 0 500 0 0 0 0 0 0 0\n"
          "veth1: 77 0 0 0 0 0 0 0 77 0 0 0 0 0 0 0\n")


def test_local_parsers():
    assert Local.parse_stat(STAT1) == (200.0, 1000.0)
    mem = Local.parse_meminfo(MEMINFO)
    assert mem["MemTotal"] == 4000 * 1024 and mem["MemAvailable"] == 1000 * 1024
    assert Local.parse_netdev(NETDEV) == 1500.0


def test_local_host_from_fake_proc(tmp_path):
    (tmp_path / "net").mkdir()
    (tmp_path / "stat").write_text(STAT1)
    (tmp_path / "meminfo").write_text(MEMINFO)
    (tmp_path / "loadavg").write_text("0.50 0.40 0.30 1/100 42\n")
    (tmp_path / "uptime").write_text("12345.6 999\n")
    (tmp_path / "net" / "dev").write_text(NETDEV)
    src = Local(str(tmp_path), str(tmp_path), reboot_file=str(tmp_path / "nope"), apt_check="/nonexistent")
    src._cpu_prev = Local.parse_stat(STAT1)
    (tmp_path / "stat").write_text(STAT2)
    h = src.host()
    assert h["cpu"] == pytest.approx(100 * 100 / 200)
    assert h["ram"] == pytest.approx(75) and h["swap"] == pytest.approx(25)
    assert (h["load1"], h["load5"], h["load15"]) == (0.5, 0.4, 0.3) and h["uptime_s"] == 12345.6
    assert 0 <= h["disk"] <= 100
    assert src.updates() is None                                        # no apt-check, no reboot file
    (tmp_path / "reboot").write_text("*** System restart required ***\n")
    src.reboot_file = tmp_path / "reboot"
    u = src.updates()
    assert u["reboot_required"] and u["reboot_since"] > 0 and u["pending"] == 0


def test_docker_container_mapping():
    now = 1_800_000_000
    s = {"Id": "x", "Names": ["/shop-web-1"], "Labels": {"com.docker.compose.project": "shop"}, "State": "running",
         "Status": "Up 3 days (healthy)", "Image": "nginx", "Created": now - 3 * 86400}
    c = container_from_api(s, {"State": {"Health": {"Status": "healthy"}, "ExitCode": 0}, "RestartCount": 2}, now, set())
    assert c == {"name": "shop-web-1", "project": "shop", "running": True, "health": "healthy", "oneshot_ok": False,
                 "parked": False, "age_s": 3 * 86400, "restarts": 2, "image": "nginx", "status": "Up 3 days (healthy)"}
    done = dict(s, State="exited", Names=["/shop-migrate-1"])
    assert container_from_api(done, {"State": {"ExitCode": 0}}, now, set())["oneshot_ok"]
    crashed = container_from_api(dict(done, Names=["/shop-db-1"]), {"State": {"ExitCode": 137}}, now, set())
    assert not crashed["oneshot_ok"] and not crashed["parked"]
    assert container_from_api(dict(done, Names=["/shop-db-1"]), {"State": {"ExitCode": 1}}, now, {"shop-db-1"})["parked"]
    assert container_from_api(dict(done, Labels={"terrarium.parked": "true"}), None, now, set())["parked"]


class FakeProm:
    def __init__(self, answers):
        self.answers, self.seen = answers, []

    def __call__(self, url):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["query"][0]
        self.seen.append(q)
        for key, result in self.answers.items():
            if key in q:
                return json.dumps({"status": "success", "data": {"result": result}}).encode()
        return json.dumps({"status": "success", "data": {"result": []}}).encode()


def r(v, **labels):
    return {"metric": labels, "value": [0, str(v)]}


def test_prometheus_source():
    p = Prometheus("http://prom:9090", 'instance="web1"')
    p._http_get = FakeProm({
        "node_cpu_seconds_total{instance=\"web1\",mode=\"idle\"}[5m]": [r(12.5)],
        "count(node_cpu": [r(4)], "MemTotal": [r(8e9)], "MemAvailable": [r(2e9)], "SwapTotal": [r(0)],
        "size_bytes": [r(100e9)], "avail_bytes": [r(25e9)], "node_load1": [r(0.5)], "boot_time": [r(1)],
        "container_start_time_seconds": [r(1, name="shop-web-1", container_label_com_docker_compose_project="shop", image="nginx"),
                                         r(1, name="shop-web-1")],
        "probe_success": [r(1, instance="https://a.test"), r(0, instance="https://b.test")],
        "probe_duration_seconds": [r(0.2, instance="https://a.test")],
        "sum(apt_upgrades_pending)": [r(12)], "Ss]ecurity": [r(2)], "node_reboot_required": [r(1)],
    })
    h = p.host()
    assert h["cpu"] == 12.5 and h["ram"] == 75 and h["disk"] == 75 and h["cores"] == 4 and h["swap"] is None
    assert all('instance="web1"' in q for q in p._http_get.seen if q.startswith(("node_", "100", "count", "sum(rate")))
    c = p.containers()
    assert len(c) == 1 and c[0]["project"] == "shop" and c[0]["health"] is None
    assert p.sites() == [{"url": "https://a.test", "up": True, "latency_s": 0.2}, {"url": "https://b.test", "up": False, "latency_s": None}]
    assert p.updates() == {"pending": 12, "security": 2, "reboot_required": True, "reboot_since": None}


def test_prometheus_down_gives_none():
    p = Prometheus("http://127.0.0.1:9", timeout=0.5)
    assert p.host() is None and p.containers() is None and p.sites() is None and p.updates() is None


def test_probes_against_a_local_server():
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == "/ok" else 503)
            self.end_headers()
            self.wfile.write(b"x")

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        res = Probes([f"{base}/ok", f"{base}/down", "ftp://ignored"]).sites()
    finally:
        srv.shutdown()
    assert [x["up"] for x in res] == [True, False] and res[0]["latency_s"] is not None


def test_from_env_compositions():
    assert from_env({"TERRARIUM_DEMO": "storm"}).describe() == dict.fromkeys(("host", "containers", "sites", "updates"), "demo")
    assert from_env({}).describe() == {"host": "local", "updates": "local"}
    d = from_env({"PROMETHEUS_URL": "http://p:9090", "DOCKER_URL": "unix:///x.sock", "TERRARIUM_SITES": "https://a.test"}).describe()
    assert d == {"host": "prometheus", "containers": "docker", "sites": "probes", "updates": "prometheus"}


def test_composite_survives_a_broken_provider():
    class Boom:
        name = "boom"

        def host(self):
            raise RuntimeError("no")

    snap = Composite({"host": Boom(), "containers": None}).snapshot()
    assert snap == {"host": None, "containers": None, "sites": None, "updates": None}


@pytest.mark.parametrize("scenario", ["calm", "busy", "storm", "trouble"])
def test_demo_scenarios(scenario):
    from terrarium import garden
    g = garden.build(Demo(scenario).snapshot(), now=1_800_000_000)
    assert g["available"] and g["beds"]
    statuses = {p["status"] for b in g["beds"] for p in b["plants"]}
    assert ("sick" in statuses and "wilted" in statuses) == (scenario == "trouble")
    if scenario == "storm":
        assert g["weather"] == "stormy"
