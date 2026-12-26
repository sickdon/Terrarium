import json
import threading
from zoneinfo import ZoneInfo

import pytest

from terrarium.greenhouse import Greenhouse, LocalGarden, RemoteGarden, parse_gardens, slug
from terrarium.server import Collector, serve
from terrarium.sources import from_env


def test_parse_gardens():
    assert parse_gardens("nas=http://nas:8080, web=https://web.example/terrarium/") == [
        ("nas", "http://nas:8080"), ("web", "https://web.example/terrarium")]
    assert parse_gardens("http://10.0.0.5:8080\nhttps://box.lan") == [("10.0.0.5", "http://10.0.0.5:8080"), ("box.lan", "https://box.lan")]
    for bad in ("nas=ftp://nas", "just-a-name", "nas=nas:8080"):
        with pytest.raises(ValueError):
            parse_gardens(bad)


def test_slug_is_unique_and_safe():
    taken: set[str] = set()
    assert [slug(n, taken) for n in ("Web 1", "web-1", "../../etc", "")] == ["web-1", "web-1-2", "etc", "garden"]


@pytest.fixture()
def member():
    """A Terrarium on its own, protected by a token, as another server would run it."""
    col = Collector(from_env({"TERRARIUM_DEMO": "trouble"}), None, ZoneInfo("UTC"), name="shop")
    col.tick()
    httpd = serve(Greenhouse([LocalGarden("shop", "shop", col, None)]), "127.0.0.1", 0, token="t0ken")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_remote_garden(member):
    r = RemoteGarden("shop", "Shop server", member, token="t0ken")
    r.tick()
    assert r.reachable and r.error is None and r.garden["name"] == "shop" and r.garden["available"]
    house = Greenhouse([r])
    g = house.garden("shop")
    assert g["name"] == "Shop server" and "reachable" not in g          # the greenhouse's name wins
    assert r.diary() == []


def test_remote_garden_wrong_token_and_down(member):
    r = RemoteGarden("shop", "shop", member, token="wrong")
    r.tick(now=1000)
    assert not r.reachable and r.error == "the token was refused" and r.since == 1000
    dead = RemoteGarden("gone", "gone", "http://127.0.0.1:9", timeout=2)
    dead.tick(now=1000)
    dead.tick(now=1060)
    assert not dead.reachable and dead.since == 1000 and "refused" in dead.error   # since the first failure
    g = Greenhouse([dead]).garden("gone")
    assert g["reachable"] is False and g["unreachable_since"] == 1000 and not g["available"]


def test_remote_keeps_the_last_garden_while_it_is_down(member):
    r = RemoteGarden("shop", "shop", member, token="t0ken")
    r.tick()
    r.url = "http://127.0.0.1:9"
    r.timeout = 2
    r.tick()
    g = Greenhouse([r]).garden("shop")
    assert g["available"] and g["reachable"] is False and g["beds"]        # the last known state, marked stale


def test_overview_shape():
    col = Collector(from_env({"TERRARIUM_DEMO": "calm"}), None, ZoneInfo("UTC"), name="web")
    col.tick()
    o = Greenhouse([LocalGarden("web", "web", col, None)]).overview()
    assert o["version"] == 1 and o["gardens"][0]["kind"] == "local" and o["gardens"][0]["garden"]["name"] == "web"
    json.dumps(o)


def test_build_greenhouse_from_env(tmp_path, monkeypatch):
    from terrarium.__main__ import build_greenhouse
    env = {"TERRARIUM_NAME": "box", "TERRARIUM_GARDENS": "nas=http://nas.invalid:8080", "TERRARIUM_PROC": str(tmp_path)}
    house = build_greenhouse(env, None, str(tmp_path), ZoneInfo("UTC"), None)
    assert [(g.id, g.kind) for g in house.gardens()] == [("box", "local"), ("nas", "remote")]
    house = build_greenhouse({**env, "TERRARIUM_LOCAL": "off"}, None, None, ZoneInfo("UTC"), None)
    assert [g.id for g in house.gardens()] == ["nas"]
    house = build_greenhouse({}, "greenhouse", None, ZoneInfo("UTC"), None)
    assert len(house.gardens()) == 6 and {g.kind for g in house.gardens()} == {"local", "proxmox", "remote"}


def test_a_redirect_never_carries_the_token_elsewhere():
    """A member that redirects must not make the greenhouse send its token (or itself) to another host."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    seen = []

    class Thief(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):   # noqa: N802
            seen.append(self.headers.get("Authorization"))
            self.send_response(200); self.end_headers(); self.wfile.write(b'{"version": 2}')

    thief = ThreadingHTTPServer(("127.0.0.1", 0), Thief)

    class Redirector(Thief):
        def do_GET(self):   # noqa: N802
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{thief.server_address[1]}/api/garden")
            self.end_headers()

    evil = ThreadingHTTPServer(("127.0.0.1", 0), Redirector)
    for s in (thief, evil):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        r = RemoteGarden("x", "x", f"http://127.0.0.1:{evil.server_address[1]}", token="shared")
        r.tick()
        assert not r.reachable and "redirects" in r.error and seen == []
    finally:
        thief.shutdown(); evil.shutdown()
