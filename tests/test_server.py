import json
import threading
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

import pytest

from terrarium.server import Collector, serve
from terrarium.sources import from_env
from terrarium.store import Store


@pytest.fixture()
def server(tmp_path):
    store = Store(tmp_path / "t.db")
    col = Collector(from_env({"TERRARIUM_DEMO": "trouble"}), store, ZoneInfo("UTC"), {"lat": 41.9, "lon": 12.5})
    col.tick()
    httpd = serve(col, store, "127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", store
    httpd.shutdown()


def get(url, method="GET"):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method=method)) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_api_and_static(server):
    base, store = server
    status, headers, body = get(base + "/api/garden")
    g = json.loads(body)
    assert status == 200 and headers["Content-Type"] == "application/json"
    assert g["available"] and g["location"] == {"lat": 41.9, "lon": 12.5}
    assert "script-src 'self'" in headers["Content-Security-Policy"] and headers["X-Content-Type-Options"] == "nosniff"
    assert len(store.samples(0, 4_000_000_000)) == 1                    # the first tick stored a sample
    for path, ctype in (("/", "text/html"), ("/terrarium.js", "javascript"), ("/terrarium.css", "text/css"), ("/favicon.svg", "svg")):
        s, h, _ = get(base + path)
        assert s == 200 and ctype in h["Content-Type"], path
    assert get(base + "/api/diary")[2] == b"[]"
    assert get(base + "/healthz")[0] == 200


def test_read_only_and_no_traversal(server):
    base, _ = server
    assert get(base + "/api/garden", "POST")[0] == 405
    assert get(base + "/../server.py")[0] == 404
    assert get(base + "/web/index.html")[0] == 404


def test_page_has_no_inline_code():
    from terrarium.server import WEB
    html = (WEB / "index.html").read_text()
    assert "<script>" not in html and "style=" not in html and "<style" not in html
    js = (WEB / "terrarium.js").read_text()
    assert "innerHTML" not in js and "eval(" not in js and "new Function" not in js
