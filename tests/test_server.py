import json
import threading
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

import pytest

from terrarium.greenhouse import Greenhouse, LocalGarden
from terrarium.server import Collector, serve
from terrarium.sources import from_env
from terrarium.store import Store


def start(house, token=""):
    httpd = serve(house, "127.0.0.1", 0, token)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def local(name, scenario, store=None):
    col = Collector(from_env({"TERRARIUM_DEMO": scenario}), store, ZoneInfo("UTC"), {"lat": 41.9, "lon": 12.5}, name=name)
    col.tick()
    return LocalGarden(name, name, col, store)


@pytest.fixture()
def server(tmp_path):
    store = Store(tmp_path / "t.db")
    httpd, base = start(Greenhouse([local("web", "trouble", store)]))
    yield base, store
    httpd.shutdown()


def get(url, method="GET", headers=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method=method, headers=headers or {})) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_api_and_static(server):
    base, store = server
    status, headers, body = get(base + "/api/garden")
    g = json.loads(body)
    assert status == 200 and headers["Content-Type"] == "application/json"
    assert g["available"] and g["location"] == {"lat": 41.9, "lon": 12.5} and g["name"] == "web"
    assert g["sources"]["containers"] == "demo"
    assert "script-src 'self'" in headers["Content-Security-Policy"] and headers["X-Content-Type-Options"] == "nosniff"
    assert len(store.samples(0, 4_000_000_000)) == 1                    # the first tick stored a sample
    for path, ctype in (("/", "text/html"), ("/terrarium.js", "javascript"), ("/greenhouse.js", "javascript"),
                        ("/terrarium.css", "text/css"), ("/favicon.svg", "svg"), ("/g/web", "text/html"),
                        ("/manifest.webmanifest", "application/manifest+json"), ("/icon-192.png", "image/png"),
                        ("/icon-512.png", "image/png"), ("/apple-touch-icon.png", "image/png"),
                        ("/i18n.js", "javascript")):
        s, h, _ = get(base + path)
        assert s == 200 and ctype in h["Content-Type"], path
    assert get(base + "/api/diary")[2] == b"[]"
    assert get(base + "/healthz")[0] == 200
    assert b"data-terrarium-greenhouse" not in get(base + "/")[2]          # one garden: the page is the garden itself
    assert get(base + "/g/nope")[0] == 404 and get(base + "/api/garden?g=nope")[0] == 404
    assert get(base + "/api/garden?g=..%2Fx")[0] == 404


def test_greenhouse_routes(tmp_path):
    httpd, base = start(Greenhouse([local("web", "calm"), local("shop", "trouble")]))
    try:
        assert b"data-terrarium-greenhouse" in get(base + "/")[2]
        o = json.loads(get(base + "/api/greenhouse")[2])
        assert [g["id"] for g in o["gardens"]] == ["web", "shop"] and all(g["reachable"] for g in o["gardens"])
        assert o["gardens"][1]["garden"]["name"] == "shop"
        assert json.loads(get(base + "/api/garden?g=shop")[2])["name"] == "shop"
        assert json.loads(get(base + "/api/garden")[2])["name"] == "web"                    # default: the first one
        page = get(base + "/g/shop")[2].decode()
        assert 'data-state-url="/api/garden?g=shop"' in page and 'data-diary-url="/api/diary?g=shop"' in page
        assert "data-terrarium-back hidden" not in page
    finally:
        httpd.shutdown()


def test_token(tmp_path):
    httpd, base = start(Greenhouse([local("web", "calm")]), token="s3cret")
    try:
        s, h, body = get(base + "/api/garden")
        assert s == 401 and json.loads(body)["error"] == "token" and h["Content-Type"] == "application/json"
        assert get(base + "/api/garden", headers={"Authorization": "Bearer nope"})[0] == 401
        assert get(base + "/api/garden", headers={"Authorization": "Bearer s3cret"})[0] == 200
        assert get(base + "/")[0] == 200 and get(base + "/healthz")[0] == 200          # pages stay public, data does not
    finally:
        httpd.shutdown()


def test_read_only_and_no_traversal(server):
    base, _ = server
    assert get(base + "/api/garden", "POST")[0] == 405
    assert get(base + "/../server.py")[0] == 404
    assert get(base + "/web/index.html")[0] == 404


def test_page_has_no_inline_code():
    from terrarium.server import WEB
    for page in ("index.html", "greenhouse.html"):
        html = (WEB / page).read_text()
        assert "<script>" not in html and "style=" not in html and "<style" not in html
    for script in ("terrarium.js", "greenhouse.js", "i18n.js"):
        js = (WEB / script).read_text()
        assert "innerHTML" not in js and "eval(" not in js and "new Function" not in js


def test_host_allowlist_blocks_dns_rebinding():
    httpd = serve(Greenhouse([local("web", "calm")]), "127.0.0.1", 0, hosts={"127.0.0.1", "garden.lan"})
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        assert get(base + "/api/garden")[0] == 200                                         # Host: 127.0.0.1:port
        assert get(base + "/api/garden", headers={"Host": "garden.lan"})[0] == 200
        assert get(base + "/api/garden", headers={"Host": "evil.example:8080"})[0] == 421
        assert get(base + "/", headers={"Host": "evil.example"})[0] == 421
        assert get(base + "/healthz", headers={"Host": "evil.example"})[0] == 200           # the healthcheck still works
    finally:
        httpd.shutdown()


def test_idle_clients_are_dropped():
    from terrarium.server import make_handler
    assert make_handler(Greenhouse([local("web", "calm")])).timeout == 30


def test_summary_and_metrics(tmp_path):
    httpd, base = start(Greenhouse([local("web", "calm"), local("shop", "trouble")]), token="s3cret")
    auth = {"Authorization": "Bearer s3cret"}
    try:
        assert get(base + "/api/summary")[0] == 401 and get(base + "/metrics")[0] == 401
        s = json.loads(get(base + "/api/summary", headers=auth)[2])
        assert s["status"] == "bad" and s["need_you"] == 1 and s["gardens_total"] == 2
        assert [g["id"] for g in s["gardens"]] == ["shop", "web"]                      # the one that needs you first
        assert s["headline"].startswith("shop: 1 stopped unexpectedly, 1 unhealthy")
        one = json.loads(get(base + "/api/summary?g=web", headers=auth)[2])
        assert one["gardens_total"] == 1 and one["status"] in ("ok", "warn")
        assert get(base + "/api/summary?g=nope", headers=auth)[0] == 404
        status, headers, body = get(base + "/metrics", headers=auth)
        text = body.decode()
        assert status == 200 and headers["Content-Type"].startswith("text/plain; version=0.0.4")
        assert 'terrarium_garden_up{garden="shop"} 1' in text
        assert 'terrarium_plant_status{garden="shop",bed="blog",plant="blog-db-1",status="wilted"} 1' in text
        assert 'terrarium_site_up{garden="shop",url="https://blog.example.org"} 0' in text
        assert 'terrarium_site_cert_days{garden="shop",url="https://status.example.org"} 8' in text
        assert 'terrarium_garden_status{garden="shop",status="bad"} 1' in text
        assert text.count("# TYPE terrarium_cpu_percent gauge") == 1
    finally:
        httpd.shutdown()


def test_metrics_escape_labels():
    from terrarium.export import _esc
    assert _esc('a"b\\c\nd') == 'a\\"b\\\\c\\nd'


def test_history(server):
    base, store = server
    h = json.loads(get(base + "/api/history?hours=24")[2])
    assert len(h["frames"]) == 1 and "shop-api-1" in h["names"] and h["weather_text"]["sunny"]
    f = h["frames"][0]
    assert f["p"][h["names"].index("shop-api-1")] == "k" and f["p"][h["names"].index("blog-db-1")] == "w"
    assert f["s"][h["sites"].index("https://blog.example.org")] == "0" and f["w"] in ("sunny", "breezy", "cloudy")
    assert get(base + "/api/history?hours=nope")[0] == 200 and get(base + "/api/history?g=nope")[0] == 404
    assert 'data-history-url="/api/history?g=web"' in get(base + "/g/web")[2].decode()


def test_manifest_is_valid_json_and_allowed_by_the_csp(server):
    base, _ = server
    status, headers, body = get(base + "/manifest.webmanifest")
    m = json.loads(body)
    assert m["display"] == "standalone" and {i["sizes"] for i in m["icons"]} == {"192x192", "512x512"}
    assert "manifest-src 'self'" in headers["Content-Security-Policy"]
    page = get(base + "/")[2].decode()
    assert 'rel="manifest"' in page and "apple-touch-icon" in page
