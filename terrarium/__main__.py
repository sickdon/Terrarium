"""Run the Terrarium server:  python -m terrarium  (see --help and the README)."""
from __future__ import annotations

import argparse
import logging
import os
import sys
from zoneinfo import ZoneInfo

from . import __version__, sources
from .server import Collector, serve
from .store import Store


def _location(env) -> dict | None:
    try:
        return {"lat": float(env["TERRARIUM_LAT"]), "lon": float(env["TERRARIUM_LON"])}
    except (KeyError, ValueError):
        return None


def main(argv: list[str] | None = None) -> int:
    env = os.environ
    p = argparse.ArgumentParser(prog="terrarium", description="Your server, drawn as a living garden.")
    p.add_argument("--host", default=env.get("TERRARIUM_HOST", "127.0.0.1"), help="address to bind (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=int(env.get("TERRARIUM_PORT", "8080")))
    p.add_argument("--data", default=env.get("TERRARIUM_DATA", "./terrarium-data"), help="folder for the SQLite file")
    p.add_argument("--demo", choices=["calm", "busy", "storm", "trouble"], default=env.get("TERRARIUM_DEMO") or None,
                   help="draw a made-up server instead of a real one")
    p.add_argument("--no-diary", action="store_true", help="do not store samples or write the diary")
    p.add_argument("--version", action="version", version=f"terrarium {__version__}")
    a = p.parse_args(argv)
    logging.basicConfig(level=env.get("TERRARIUM_LOG", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = dict(env)
    if a.demo:
        cfg["TERRARIUM_DEMO"] = a.demo
    src = sources.from_env(cfg)
    tz = ZoneInfo(env["TERRARIUM_TZ"]) if env.get("TERRARIUM_TZ") else None
    if tz is None:
        from datetime import datetime
        tz = datetime.now().astimezone().tzinfo
    store = None if a.no_diary else Store(os.path.join(a.data, "terrarium.db"))
    collector = Collector(src, store, tz, _location(env))
    collector.tick()
    collector.start()
    httpd = serve(collector, store, a.host, a.port)
    logging.getLogger("terrarium").info("serving on http://%s:%d (sources: %s)", a.host, a.port, src.describe())
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        collector.stop()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
