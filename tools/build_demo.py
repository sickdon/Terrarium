"""Build the online demo: a static site with five made-up servers, their history and their diary.

    python tools/build_demo.py site/      # then serve site/ with any static web server

The pages are the real ones, pointed at JSON files instead of the API. The demo workflow builds it
every day for GitHub Pages, so the time slider and the diary always end today.
"""
from __future__ import annotations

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
        "<title>Greenhouse · Terrarium</title>": f"<title>Terrarium {__version__} · online demo</title>",
        '  <div data-terrarium-greenhouse': f"  {BANNER}\n  <div data-terrarium-greenhouse"})
    (out / "index.html").write_text(house)
    one = (WEB / "index.html").read_text()
    for name, _ in GARDENS:
        d = out / "g" / name
        d.mkdir(parents=True)
        (d / "index.html").write_text(page(one, "../../", **{
            'data-state-url="/api/garden"': f'data-state-url="../../api/garden-{name}.json" data-garden="{name}" '
                                             'data-greenhouse-url="../../api/greenhouse.json" data-garden-url="../../g/{id}/"',
            'data-history-url="/api/history"': f'data-history-url="../../api/history-{name}.json"',
            'data-diary-url="/api/diary"': f'data-diary-url="../../api/diary-{name}.json"',
            'href="../../" data-terrarium-back hidden': 'href="../../" data-terrarium-back',
            '  <div data-terrarium ': f"  {BANNER}\n  <div data-terrarium "}))
    (out / ".nojekyll").write_text("")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "site"))
