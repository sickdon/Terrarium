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
    src = Local(str(tmp_path), str(tmp_path), reboot_file=str(tmp_path / "nope"), apt_check="/nonexistent",
                updates_file=str(tmp_path / "nope"), boot_dir=str(tmp_path / "nope"))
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
        "probe_ssl_earliest_cert_expiry": [r(4_000_000_000, instance="https://a.test")],
        "sum(apt_upgrades_pending)": [r(12)], "Ss]ecurity": [r(2)], "node_reboot_required": [r(1)],
    })
    h = p.host()
    assert h["cpu"] == 12.5 and h["ram"] == 75 and h["disk"] == 75 and h["cores"] == 4 and h["swap"] is None
    assert all('instance="web1"' in q for q in p._http_get.seen if q.startswith(("node_", "100", "count", "sum(rate")))
    c = p.containers()
    assert len(c) == 1 and c[0]["project"] == "shop" and c[0]["health"] is None
    a, b = p.sites()
    assert (a["url"], a["up"], a["latency_s"], a["cert_expires"]) == ("https://a.test", True, 0.2, 4_000_000_000) and a["cert_days"] > 0
    assert b == {"url": "https://b.test", "up": False, "latency_s": None}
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


UBUNTU_24 = """
Expanded Security Maintenance for Applications is not enabled.

82 updates can be applied immediately.
6 of these updates are standard security updates.
To see these additional updates run: apt list --upgradable

5 additional security updates can be applied with ESM Apps.
Learn more about enabling ESM Apps service at https://ubuntu.com/esm
"""


@pytest.mark.parametrize("text, expected", [
    (UBUNTU_24, {"pending": 82, "security": 6}),
    ("1 update can be applied immediately.\nTo see these additional updates run: apt list --upgradable\n",
     {"pending": 1, "security": 0}),
    ("1 of these updates is a standard security update.\n3 updates can be applied immediately.", {"pending": 3, "security": 1}),
    ("12 packages can be updated.\n4 updates are security updates.\n", {"pending": 12, "security": 4}),        # 18.04
    ("\nExpanded Security Maintenance for Applications is not enabled.\n\nEnable ESM Apps to receive additional "
     "future security updates.\nSee https://ubuntu.com/esm or run: sudo pro status\n", {"pending": 0, "security": 0}),
    ("", {"pending": 0, "security": 0}),
    ("5 additional security updates can be applied with ESM Apps.\n", {"pending": 0, "security": 0}),
    ("È possibile applicare 82 aggiornamenti immediatamente.\n", None),               # another language: do not guess
])
def test_updates_available_summary(text, expected):
    assert Local.parse_updates_available(text) == expected


def test_newer_kernel():
    assert Local.newer_kernel("6.8.0-142-generic", ["6.8.0-142-generic", "6.8.0-155-generic"]) == "6.8.0-155-generic"
    assert Local.newer_kernel("6.8.0-155-generic", ["6.8.0-142-generic", "6.8.0-155-generic"]) is None
    assert Local.newer_kernel("6.8.0-99-generic", ["6.8.0-99-generic", "6.8.0-100-generic"]) == "6.8.0-100-generic"  # not alphabetical
    assert Local.newer_kernel("6.1.0-28-amd64", ["6.1.0-28-amd64", "6.1.0-30-amd64"]) == "6.1.0-30-amd64"            # Debian
    assert Local.newer_kernel("6.11.4-301.fc41.x86_64", ["6.11.4-301.fc41.x86_64", "6.12.1-200.fc41.x86_64",
                                                         "0-rescue-0123abcd"]) == "6.12.1-200.fc41.x86_64"          # Fedora
    assert Local.newer_kernel("6.6.10-microsoft", ["6.8.0-155-generic"]) is None    # /boot is not this kernel's: no idea


def test_local_updates_like_in_a_container(tmp_path):
    proc, boot = tmp_path / "proc", tmp_path / "boot"
    (proc / "sys" / "kernel").mkdir(parents=True)
    (proc / "sys" / "kernel" / "osrelease").write_text("6.8.0-142-generic\n")
    boot.mkdir()
    for v in ("6.8.0-142-generic", "6.8.0-155-generic"):
        (boot / f"vmlinuz-{v}").write_text("")
    (tmp_path / "updates-available").write_text(UBUNTU_24)
    src = Local(str(proc), str(tmp_path), reboot_file=str(tmp_path / "no-run" / "reboot-required"),
                apt_check="/nonexistent", updates_file=str(tmp_path / "updates-available"), boot_dir=str(boot))
    u = src.updates()
    assert (u["pending"], u["security"], u["reboot_required"]) == (82, 6, True)
    assert u["reboot_reason"] == "kernel 6.8.0-155-generic is installed, 6.8.0-142-generic is running"
    assert u["reboot_since"] == pytest.approx((boot / "vmlinuz-6.8.0-155-generic").stat().st_ctime)
    (boot / "vmlinuz-6.8.0-142-generic").unlink()      # rebooted into 155 and the old one was removed
    (proc / "sys" / "kernel" / "osrelease").write_text("6.8.0-155-generic\n")
    u = src.updates()
    assert u["reboot_required"] is False and u["reboot_since"] is None and u["reboot_reason"] is None


def test_local_reboot_file_with_packages(tmp_path):
    (tmp_path / "reboot-required").write_text("*** System restart required ***\n")
    (tmp_path / "reboot-required.pkgs").write_text("linux-image-6.8.0-151-generic\nlinux-base\nlibc6\ndbus\n")
    src = Local(str(tmp_path / "proc"), str(tmp_path), reboot_file=str(tmp_path / "reboot-required"),
                apt_check="/nonexistent", updates_file=str(tmp_path / "none"), boot_dir=str(tmp_path / "noboot"))
    u = src.updates()
    assert u["reboot_required"] and u["reboot_reason"] == "waiting: a new kernel, dbus, libc6" and u["pending"] == 0


def test_certificate_days_and_errors():
    import ssl
    from pathlib import Path

    from terrarium.sources.probes import certificate
    fix = Path(__file__).parent / "fixtures"
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
    srv.handle_error = lambda *a: None
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(fix / "test-only-cert.pem", fix / "test-only-key.pem")
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"https://127.0.0.1:{srv.server_address[1]}/"
    try:
        bad = certificate(url, timeout=3)                              # self-signed: not valid for a browser either
        assert "self-signed" in bad["cert_error"] or "self signed" in bad["cert_error"]
        trust = ssl.create_default_context(cafile=str(fix / "test-only-cert.pem"))
        trust.check_hostname = False
        good = certificate(url, timeout=3, context=trust, now=0)
        assert good["cert_expires"] > 4_900_000_000 and good["cert_days"] > 50_000          # it expires in 2126
        assert certificate("https://127.0.0.1:9/", timeout=1) == {}                       # down is not a certificate problem
    finally:
        srv.shutdown()


def test_garden_flags_certificates():
    from terrarium import garden
    g = garden.build({"sites": [{"url": "https://a.test", "up": True, "cert_days": 13.9, "cert_expires": 1},
                                {"url": "https://b.test", "up": True, "cert_days": 40.2, "cert_expires": 2},
                                {"url": "https://c.test", "up": False, "cert_error": "certificate has expired"}]})
    a, b, c = g["sites"]["list"]
    assert (a["cert_days"], a["cert_warn"], b["cert_warn"], c["cert_warn"]) == (13, True, False, True)
    assert g["sites"]["cert_warn"] == 2 and "cert_days" not in c
