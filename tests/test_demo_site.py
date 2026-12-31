import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_online_demo_builds(tmp_path):
    spec = importlib.util.spec_from_file_location("build_demo", ROOT / "tools" / "build_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path / "site"
    mod.build(out, now=1_798_000_000)
    house = json.loads((out / "api" / "greenhouse.json").read_text())
    assert [g["id"] for g in house["gardens"]] == ["web-1", "shop", "pve", "build", "nas", "backup"]
    h = json.loads((out / "api" / "history-shop.json").read_text())
    assert 280 <= len(h["frames"]) <= 290
    i = h["names"].index("blog-db-1")
    assert h["frames"][0]["p"][i] == "b" and h["frames"][-1]["p"][i] == "w"            # it died six hours ago
    assert len(json.loads((out / "api" / "diary-shop.json").read_text())) >= 2
    for page in [out / "index.html", *sorted((out / "g").glob("*/index.html"))]:
        html = page.read_text()
        assert not re.search(r'(href|src|data-[a-z-]+url)="/', html), page             # all relative: GitHub Pages
        assert "tr-demo" in html
    shop = (out / "g" / "shop" / "index.html").read_text()
    assert 'data-history-url="../../api/history-shop.json"' in shop and "data-terrarium-back hidden" not in shop
    assert json.loads((out / "manifest.webmanifest").read_text())["icons"][0]["src"] == "icon-192.png"
    house = (out / "index.html").read_text()
    assert '<meta name="description"' in house and 'og:image" content="https://sickdon.github.io/Terrarium/social.png"' in house
    assert "terrarium-keep-title" in house and "What is Terrarium?" in house and house.count("<title>") == 1
    assert json.loads(re.search(r'application/ld\+json">(.*?)</script>', house).group(1))["name"] == "Terrarium"
    assert "<loc>https://sickdon.github.io/Terrarium/g/shop/</loc>" in (out / "sitemap.xml").read_text()
    assert "Sitemap:" in (out / "robots.txt").read_text() and (out / "social.png").stat().st_size > 10000
    assert (out / "google6b1bbe2761393d48.html").read_text() == "google-site-verification: google6b1bbe2761393d48.html"
