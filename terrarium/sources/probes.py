"""Built-in website checks: a GET every minute, up if the answer is below 400."""
from __future__ import annotations

import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def check(url: str, timeout: float = 10.0) -> dict:
    start = time.monotonic()
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "terrarium-probe/1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 - URLs from configuration
            r.read(1024)
            up = r.status < 400
    except urllib.error.HTTPError as e:
        up = e.code < 400
    except (urllib.error.URLError, OSError, ValueError):
        up = False
    return {"url": url, "up": up, "latency_s": time.monotonic() - start if up else None}


class Probes:
    name = "probes"

    def __init__(self, urls: list[str], timeout: float = 10.0):
        self.urls = [u for u in urls if u.startswith(("http://", "https://"))][:12]
        self.timeout = timeout

    def sites(self) -> list[dict] | None:
        if not self.urls:
            return None
        with ThreadPoolExecutor(max_workers=min(6, len(self.urls))) as ex:
            return list(ex.map(lambda u: check(u, self.timeout), self.urls))
