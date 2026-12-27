"""Built-in website checks: a GET every minute, up if the answer is below 400.

For an https:// site the certificate is read too (every few hours): how many days until it expires,
or why it is not valid.
"""
from __future__ import annotations

import socket
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

CERT_EVERY_S = 6 * 3600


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


def certificate(url: str, timeout: float = 10.0, context: ssl.SSLContext | None = None,
                now: float | None = None) -> dict:
    """{"cert_days": days until the certificate expires} or {"cert_error": why it is not valid}.

    Empty for a site that cannot be reached at all: that is already "down", not a certificate problem.
    """
    u = urlsplit(url)
    host, port = u.hostname or "", u.port or 443
    ctx = context or ssl.create_default_context()
    try:
        with socket.create_connection((host, port), timeout=timeout) as raw, \
                ctx.wrap_socket(raw, server_hostname=host) as tls:
            cert = tls.getpeercert()
    except ssl.SSLCertVerificationError as e:
        return {"cert_error": (e.verify_message or "not valid")[:80]}
    except (OSError, ValueError):
        return {}
    if not cert or "notAfter" not in cert:
        return {}
    expires = ssl.cert_time_to_seconds(cert["notAfter"])
    now = time.time() if now is None else now
    return {"cert_days": round((expires - now) / 86400, 1), "cert_expires": int(expires)}


class Probes:
    name = "probes"

    def __init__(self, urls: list[str], timeout: float = 10.0, context: ssl.SSLContext | None = None):
        self.urls = [u for u in urls if u.startswith(("http://", "https://"))][:12]
        self.timeout = timeout
        self.context = context
        self._certs: dict[str, tuple[float, dict]] = {}

    def _cert(self, url: str, up: bool) -> dict:
        when, info = self._certs.get(url, (0.0, {}))
        # an invalid certificate makes the GET fail: look again right away until it is fixed
        if time.time() - when > CERT_EVERY_S or (not up and not info.get("cert_error")) or (up and info.get("cert_error")):
            info = certificate(url, self.timeout, self.context)
            self._certs[url] = (time.time(), info)
        if "cert_days" in info:              # count down between two looks
            info = {**info, "cert_days": round((info["cert_expires"] - time.time()) / 86400, 1)}
        return info

    def _one(self, url: str) -> dict:
        res = check(url, self.timeout)
        if url.startswith("https://"):
            res.update(self._cert(url, res["up"]))
        return res

    def sites(self) -> list[dict] | None:
        if not self.urls:
            return None
        with ThreadPoolExecutor(max_workers=min(6, len(self.urls))) as ex:
            return list(ex.map(self._one, self.urls))
