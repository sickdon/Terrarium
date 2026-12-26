import hashlib
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from zoneinfo import ZoneInfo

from terrarium import garden
from terrarium.sources.proxmox import (ProxmoxAPI, ProxmoxError, ProxmoxNode, host_from_status, plant_from_guest,
                                       reboot_from_versions)

FIX = Path(__file__).parent / "fixtures"
NOW = 1_800_000_000

# Shaped like the Proxmox VE API documentation (pve-docs/api-viewer)
RESOURCES = [
    {"id": "node/pve1", "type": "node", "node": "pve1", "status": "online"},
    {"id": "qemu/100", "type": "qemu", "vmid": 100, "name": "router", "node": "pve1", "status": "running",
     "uptime": 86400 * 3, "cpu": 0.04, "maxcpu": 2, "mem": 1.1e9, "maxmem": 2e9, "rtime": NOW - 86400 * 200, "template": 0},
    {"id": "lxc/101", "type": "lxc", "vmid": 101, "name": "pihole", "node": "pve1", "status": "running", "pool": "network",
     "uptime": 3600, "cpu": 0.01, "maxcpu": 1, "mem": 2e8, "maxmem": 5e8, "tags": "dns;home"},
    {"id": "lxc/102", "type": "lxc", "vmid": 102, "name": "backup", "node": "pve1", "status": "stopped", "uptime": 0},
    {"id": "qemu/103", "type": "qemu", "vmid": 103, "name": "win11", "node": "pve1", "status": "stopped", "uptime": 0},
    {"id": "qemu/104", "type": "qemu", "vmid": 104, "name": "db", "node": "pve1", "status": "running", "hastate": "error",
     "uptime": 50},
    {"id": "qemu/900", "type": "qemu", "vmid": 900, "name": "debian-template", "node": "pve1", "status": "stopped", "template": 1},
    {"id": "qemu/200", "type": "qemu", "vmid": 200, "name": "elsewhere", "node": "pve2", "status": "running"},
    {"id": "storage/pve1/local", "type": "storage", "node": "pve1", "status": "available"},
]
CONFIGS = {"lxc/102": {"onboot": 1}, "qemu/103": {"onboot": 0}}
STATUS = {"cpu": 0.12, "loadavg": ["1.50", "1.20", "0.90"], "uptime": 86400 * 23,
          "memory": {"total": 64e9, "used": 50e9, "free": 2e9, "available": 20e9},
          "rootfs": {"total": 100e9, "used": 40e9, "avail": 55e9, "free": 60e9},
          "cpuinfo": {"cpus": 16, "cores": 8, "sockets": 1, "model": "x"},
          "current-kernel": {"release": "6.8.12-4-pve", "sysname": "Linux"}}
RRD = [{"time": NOW - 120, "netin": 1000.0, "netout": 500.0}, {"time": NOW - 60}]
VERSIONS = [{"Package": "proxmox-ve", "Version": "8.3.0", "CurrentState": "Installed", "RunningKernel": "6.8.12-4-pve"},
            {"Package": "proxmox-kernel-6.8", "Version": "6.8.12-5", "CurrentState": "Installed"},
            {"Package": "proxmox-kernel-6.8.12-4-pve-signed", "Version": "6.8.12-4", "CurrentState": "Installed"},
            {"Package": "proxmox-kernel-6.8.12-5-pve-signed", "Version": "6.8.12-5", "CurrentState": "Installed"},
            {"Package": "pve-kernel-5.15.108-1-pve", "Version": "5.15.108-2", "CurrentState": "ConfigFiles"}]
UPDATES = [{"Package": "libc6", "Origin": "Debian"}, {"Package": "pve-manager", "Origin": "Proxmox"}]
TOKEN = "PVEAPIToken=terrarium@pve!garden=1234"


def test_guest_mapping():
    by = {r["name"]: r for r in RESOURCES if r.get("type") in ("qemu", "lxc")}
    router = plant_from_guest(by["router"], None, NOW)
    assert router["project"] == "vms" and router["running"] and router["health"] is None
    assert router["age_s"] == 86400 * 200                                  # rtime: created 200 days ago
    assert "1.1 GB of 2.0 GB RAM" in router["status"] and router["image"] == "VM 100"
    pihole = plant_from_guest(by["pihole"], None, NOW)
    assert pihole["project"] == "network" and pihole["image"] == "LXC 101 · dns, home" and pihole["age_s"] == 3600
    backup = plant_from_guest(by["backup"], True, NOW)
    assert garden.plant_status(backup) == "wilted" and "start at boot" in backup["status"]   # should be running
    assert garden.plant_status(plant_from_guest(by["win11"], False, NOW)) == "dormant"       # stopped on purpose
    assert garden.plant_status(plant_from_guest(by["win11"], None, NOW)) == "dormant"        # unknown: do not accuse
    assert garden.plant_status(plant_from_guest(by["db"], None, NOW)) == "sick"              # HA error
    assert plant_from_guest(by["debian-template"], None, NOW) is None
    assert plant_from_guest(by["router"], None, NOW, multi_node=True)["image"] == "VM 100 · on pve1"


def test_host_and_reboot():
    h = host_from_status(STATUS, RRD)
    assert h["cpu"] == pytest.approx(12) and h["ram"] == pytest.approx(100 * 44 / 64) and h["disk"] == pytest.approx(40)
    assert (h["load1"], h["cores"], h["net_bps"], h["disk_free"]) == (1.5, 16, 1500.0, 55e9)
    assert reboot_from_versions(VERSIONS) == "kernel 6.8.12-5-pve is installed, 6.8.12-4-pve is running"
    assert reboot_from_versions([v for v in VERSIONS if "12-5" not in v["Package"]]) is None
    assert reboot_from_versions([]) is None


class FakePVE(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):   # noqa: N802
        if self.headers.get("Authorization") != TOKEN:
            self.send_response(401); self.end_headers(); return
        path, _, query = self.path.partition("?")
        routes = {"/api2/json/nodes": [{"node": "pve1", "status": "online"}, {"node": "pve2", "status": "offline"}],
                  "/api2/json/cluster/resources": RESOURCES if "type=vm" in query else [],
                  "/api2/json/nodes/pve1/status": STATUS, "/api2/json/nodes/pve1/rrddata": RRD,
                  "/api2/json/nodes/pve1/apt/update": UPDATES, "/api2/json/nodes/pve1/apt/versions": VERSIONS}
        for key, cfg in CONFIGS.items():
            routes[f"/api2/json/nodes/pve1/{key}/config"] = cfg
        if path not in routes:
            self.send_response(404); self.end_headers(); return
        body = json.dumps({"data": routes[path]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="module")
def pve():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), FakePVE)
    httpd.handle_error = lambda *a: None                                   # refused handshakes are expected here
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(FIX / "test-only-cert.pem", FIX / "test-only-key.pem")
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    der = ssl.PEM_cert_to_DER_cert((FIX / "test-only-cert.pem").read_text())
    fp = ":".join(f"{b:02X}" for b in hashlib.sha256(der).digest())       # as the Proxmox GUI shows it
    yield f"https://127.0.0.1:{httpd.server_address[1]}", fp
    httpd.shutdown()


def test_api_with_pinned_fingerprint(pve):
    url, fp = pve
    api = ProxmoxAPI(url, "terrarium@pve!garden=1234", fingerprint=fp)    # the PVEAPIToken= prefix is added
    assert [n["node"] for n in api.nodes()] == ["pve1", "pve2"]
    node = ProxmoxNode(api, "pve1")
    plants = {p["name"]: p for p in node.containers()}
    assert set(plants) == {"router", "pihole", "backup", "win11", "db"}            # no template, no other node
    assert garden.plant_status(plants["backup"]) == "wilted" and garden.plant_status(plants["win11"]) == "dormant"
    assert node.host()["net_bps"] == 1500.0
    u = node.updates()
    assert u["pending"] == 2 and u["reboot_required"] and "6.8.12-5-pve" in u["reboot_reason"]
    g = garden.build({"host": node.host(), "containers": node.containers(), "updates": u}, name="pve1")
    assert {b["project"] for b in g["beds"]} == {"vms", "lxc", "network"} and g["available"]


def test_api_refuses_a_different_certificate(pve):
    url, _ = pve
    api = ProxmoxAPI(url, TOKEN, fingerprint="AA:" * 31 + "AA")
    with pytest.raises(ProxmoxError, match="does not match"):
        api.nodes()


def test_api_checks_the_certificate_by_default(pve):
    url, _ = pve
    with pytest.raises(ssl.SSLError):                                     # self-signed: refused without a fingerprint
        ProxmoxAPI(url, TOKEN).nodes()
    assert ProxmoxAPI(url, TOKEN, verify=False).nodes()                   # PROXMOX_VERIFY_TLS=false


def test_api_wrong_token(pve):
    url, fp = pve
    with pytest.raises(ProxmoxError, match="refused the token"):
        ProxmoxAPI(url, "nope@pve!x=1", fingerprint=fp).nodes()


def test_url_must_be_https():
    with pytest.raises(ValueError):
        ProxmoxAPI("http://pve:8006", TOKEN)
    assert ProxmoxAPI("pve.lan", TOKEN).port == 8006


def test_cluster_gives_one_garden_per_node(pve, tmp_path):
    from zoneinfo import ZoneInfo

    from terrarium.greenhouse import Greenhouse, ProxmoxCluster
    from terrarium.server import Collector
    url, fp = pve
    api = ProxmoxAPI(url, TOKEN, fingerprint=fp)
    cluster = ProxmoxCluster(api, lambda src, node: (Collector(src, None, ZoneInfo("UTC"), name=node), None))
    house = Greenhouse([], [cluster])
    cluster.refresh()
    try:
        o = house.overview()["gardens"]
        assert [(g["name"], g["kind"], g["reachable"]) for g in o] == [("pve1", "proxmox", True), ("pve2", "proxmox", False)]
        assert o[1]["error"] == "the node is offline"
        assert len(o[0]["garden"]["beds"]) == 3 and o[0]["garden"]["sources"]["containers"] == "proxmox"
    finally:
        cluster.stop()


def test_fingerprint_formats():
    from terrarium.sources.proxmox import normalize_fingerprint
    hexes = "0d" * 32
    assert normalize_fingerprint(":".join(["0D"] * 32)) == hexes                       # as the Proxmox GUI shows it
    assert normalize_fingerprint("sha256 Fingerprint=" + ":".join(["0D"] * 32)) == hexes  # as openssl prints it
    assert normalize_fingerprint("") == ""
    with pytest.raises(ValueError):
        normalize_fingerprint("AB:CD")


def test_strange_node_names_are_ignored(tmp_path):
    from zoneinfo import ZoneInfo

    from terrarium.greenhouse import ProxmoxCluster
    from terrarium.server import Collector

    class Api:
        def nodes(self):
            return [{"node": "../../etc/x", "status": "online"}, {"node": "pve1", "status": "online"}]

    cluster = ProxmoxCluster(Api(), lambda src, node: (Collector(src, None, ZoneInfo("UTC"), name=node), None))
    cluster._stop.set()                                                    # do not start background threads
    cluster.refresh()
    assert [g.name for g in cluster.gardens()] == ["pve1"]


def test_database_name_of_a_node_stays_in_the_data_folder(tmp_path):
    from terrarium.__main__ import build_greenhouse
    house = build_greenhouse({"TERRARIUM_LOCAL": "off", "PROXMOX_URL": "https://pve.invalid:8006", "PROXMOX_TOKEN": "x"},
                             None, str(tmp_path), ZoneInfo("UTC"), None)
    make = house.clusters[0].make_collector
    _, store = make(None, "../evil")
    assert store.path.parent == tmp_path and store.path.name == "proxmox-_evil.db"
