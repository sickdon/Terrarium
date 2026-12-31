"""Build the online demo: a static site with five made-up servers, their history and their diary.

    python tools/build_demo.py site/      # then serve site/ with any static web server

The pages are the real ones, pointed at JSON files instead of the API. The demo workflow builds it
every day for GitHub Pages, so the time slider and the diary always end today.
"""
from __future__ import annotations

import html
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from terrarium import __version__, garden, sources  # noqa: E402
from terrarium.sources.demo import Demo  # noqa: E402
from terrarium.store import Store, sample_from  # noqa: E402

WEB = ROOT / "terrarium" / "web"
GARDENS = [("web-1", "calm"), ("shop", "trouble"), ("pve", "proxmox"), ("build", "storm"), ("nas", "busy")]
LOCATION = {"lat": 41.9, "lon": 12.5}
TZ = ZoneInfo("Europe/Rome")
REPO = "https://github.com/sickdon/Terrarium"
SITE = "https://sickdon.github.io/Terrarium/"
GOOGLE_VERIFICATION = "google6b1bbe2761393d48"        # Google Search Console owns the demo site with this file
# what people search for, in plain words: for search engines and for link previews
TITLE = "Terrarium: self-hosted server monitoring, drawn as a pixel-art garden"
DESCRIPTION = ("A self-hosted dashboard for Docker, Proxmox and Prometheus: every container is a plant, the CPU "
               "is the weather, the disk is a pond. Alerts, a wall-screen mode for an old iPad, and a diary the "
               "server writes every night. Free and open source, read-only, no dependencies.")
ABOUT = f"""  <section class="tr-about">
    <h2>What is Terrarium?</h2>
    <p>Terrarium is a free, open-source, self-hosted <b>server monitoring dashboard</b> that draws your
    server as a living pixel-art garden. Each <b>Docker container</b> (or <b>Proxmox</b> VM and LXC container)
    is a plant: a healthy container flowers, an unhealthy one turns grey, a stopped one wilts. The CPU load is
    the weather, memory is mist, the disk is a pond, network traffic is the wind, your websites and their
    certificates are butterflies, pending updates are weeds.</p>
    <p>It is made to be glanced at, on a <b>wall display</b>, an old iPad or a Raspberry Pi screen, and to
    tell you when something needs you: <b>alerts</b> by ntfy, Telegram, Discord or Slack webhooks and e-mail.
    It reads the machine, the Docker socket, Proxmox or <b>Prometheus</b>, and it serves
    <code>/metrics</code> and a JSON summary for <b>Home Assistant</b> and Homepage.</p>
    <p>Several servers become a greenhouse, like this demo. Install it with Docker in one minute:
    <a href="{REPO}#quick-start">quick start on GitHub</a>.</p>
  </section>
"""


def seo(title: str, url: str, description: str = DESCRIPTION) -> str:
    """The head tags for search engines and link previews, and the page's own title kept by the scripts."""
    t, d, u, img = (html.escape(x, quote=True) for x in (title, description, url, SITE + "social.png"))
    app = json.dumps({"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Terrarium",
                      "applicationCategory": "DeveloperApplication", "operatingSystem": "Linux, Docker",
                      "description": description, "url": REPO, "image": SITE + "social.png",
                      "softwareVersion": __version__, "license": "https://opensource.org/licenses/MIT",
                      "downloadUrl": REPO + "/releases/latest",
                      "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}}).replace("</", "<\\/")
    return (f'<title>{t}</title>\n<meta name="description" content="{d}">\n<link rel="canonical" href="{u}">\n'
            '<meta name="terrarium-keep-title" content="1">\n'
            f'<meta property="og:type" content="website">\n<meta property="og:site_name" content="Terrarium">\n'
            f'<meta property="og:title" content="{t}">\n<meta property="og:description" content="{d}">\n'
            f'<meta property="og:url" content="{u}">\n<meta property="og:image" content="{img}">\n'
            '<meta property="og:image:width" content="1280">\n<meta property="og:image:height" content="640">\n'
            '<meta property="og:image:alt" content="A pixel-art garden: containers as flowers in planters, a pond, the sky">\n'
            '<meta name="twitter:card" content="summary_large_image">\n'
            f'<script type="application/ld+json">{app}</script>')
BANNER = ('<p class="tr-demo"><span data-tr>A demo with made-up servers: the numbers do not change, the sky and the '
          f'seasons are real.</span> <a href="{REPO}#quick-start" data-tr>Install Terrarium</a> <span data-tr>to see '
          'yours.</span> <span data-tr>Try #kiosk at the end of the address, and the time slider under a garden.</span></p>')


def past(scenario: str, snap: dict, hours_ago: float) -> dict:
    """The demo servers had a story: in "shop" the database died six hours ago, the API two hours ago."""
    if scenario == "trouble":
        for c in snap["containers"]:
            if c["name"] == "blog-db-1" and hours_ago > 6:
                c.update(running=True, health="healthy", status="Up 11 days (healthy)")
            if c["name"] == "shop-api-1" and hours_ago > 2:
                c.update(health="healthy", restarts=0, status="Up 2 days (healthy)")
        for s in snap["sites"]:
            if "blog" in s["url"]:
                s["up"] = hours_ago > 6
        if 13 < hours_ago < 14.5:
            snap["host"]["cpu"], snap["host"]["load1"] = 91.0, 7.5          # a nightly backup
    if scenario == "storm" and hours_ago > 3:
        snap["host"]["cpu"] = 20 + 15 * ((hours_ago * 7) % 3)
    return snap


def page(template: str, prefix: str, **attrs) -> str:
    html = template.replace('href="/', f'href="{prefix}').replace('src="/', f'src="{prefix}')
    html = html.replace('<meta name="robots" content="noindex, nofollow">\n', "")
    for old, new in attrs.items():
        assert old in html, old
        html = html.replace(old, new)
    return html


def build(out: Path, now: float | None = None) -> None:
    now = time.time() if now is None else now
    if out.exists():
        shutil.rmtree(out)
    (out / "api").mkdir(parents=True)
    for f in ("terrarium.js", "greenhouse.js", "i18n.js", "terrarium.css", "favicon.svg", "icon-192.png", "icon-512.png",
              "apple-touch-icon.png"):
        shutil.copy(WEB / f, out / f)
    manifest = json.loads((WEB / "manifest.webmanifest").read_text())
    manifest["scope"] = "./"
    for icon in manifest["icons"]:
        icon["src"] = icon["src"].lstrip("/")
    (out / "manifest.webmanifest").write_text(json.dumps(manifest, indent=1))

    entries = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, scenario in GARDENS:
            src = sources.from_env({"TERRARIUM_DEMO": scenario})
            demo = Demo(scenario)
            store = Store(Path(tmp) / f"{name}.db")
            for t in range(int(now - 3 * 86400), int(now), 300):
                snap = past(scenario, demo.snapshot(now=t), (now - t) / 3600)
                store.add_sample(t, sample_from(snap, garden.build(snap, now=t)))
            store.write_missing(now, TZ)
            g = garden.build(demo.snapshot(now=now), now=now, location=LOCATION, name=name, sources=src.describe(),
                             timezone="Europe/Rome")
            (out / "api" / f"garden-{name}.json").write_text(json.dumps(g, separators=(",", ":")))
            (out / "api" / f"history-{name}.json").write_text(json.dumps(store.history(now - 86400, now + 1), separators=(",", ":")))
            (out / "api" / f"diary-{name}.json").write_text(json.dumps(store.pages(), separators=(",", ":")))
            entries.append({"id": name, "name": name, "kind": "proxmox" if scenario == "proxmox" else "local",
                            "reachable": True, "error": None, "since": None, "garden": g})
    lost = garden.build({}, now=now, name="backup")
    entries.append({"id": "backup", "name": "backup", "kind": "remote", "reachable": False,
                    "error": "connection refused: is Terrarium running there?", "since": int(now - 5400),
                    "garden": {**lost, "reachable": False}})
    (out / "api" / "greenhouse.json").write_text(json.dumps({"version": 1, "generated_at": int(now), "gardens": entries}))

    house = (WEB / "greenhouse.html").read_text()
    house = page(house, "", **{
        'data-url="/api/greenhouse"': 'data-url="api/greenhouse.json" data-garden-url="g/{id}/"',
        "<title>Greenhouse · Terrarium</title>": seo(f"{TITLE} (online demo)", SITE),
        '  <div data-terrarium-greenhouse': f"  {BANNER}\n  <div data-terrarium-greenhouse",
        "<h1 data-tr>Greenhouse</h1>": '<h1>Terrarium <span data-tr>Greenhouse</span></h1>',
        "</main>": ABOUT + "</main>"})
    (out / "index.html").write_text(house)
    one = (WEB / "index.html").read_text()
    for name, _ in GARDENS:
        d = out / "g" / name
        d.mkdir(parents=True)
        (d / "index.html").write_text(page(one, "../../", **{
            'data-state-url="/api/garden"': f'data-state-url="../../api/garden-{name}.json" data-garden="{name}" '
                                             'data-greenhouse-url="../../api/greenhouse.json" data-garden-url="../../g/{id}/"',
            "<title>Terrarium</title>": seo(f"{name} · {TITLE} (demo)", f"{SITE}g/{name}/"),
            'data-history-url="/api/history"': f'data-history-url="../../api/history-{name}.json"',
            'data-diary-url="/api/diary"': f'data-diary-url="../../api/diary-{name}.json"',
            'href="../../" data-terrarium-back hidden': 'href="../../" data-terrarium-back',
            '  <div data-terrarium ': f"  {BANNER}\n  <div data-terrarium "}))
    (out / ".nojekyll").write_text("")
    shutil.copy(ROOT / "docs" / "social.png", out / "social.png")
    (out / f"{GOOGLE_VERIFICATION}.html").write_text(f"google-site-verification: {GOOGLE_VERIFICATION}.html")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}sitemap.xml\n")
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    urls = [SITE] + [f"{SITE}g/{name}/" for name, _ in GARDENS]
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"  <url><loc>{u}</loc><lastmod>{day}</lastmod></url>\n" for u in urls) + "</urlset>\n")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "site"))
