"""Where the machine is: its time zone, and from it roughly where the sun and the moon are.

The order: TERRARIUM_TZ, then the host's /etc/localtime mounted at TERRARIUM_LOCALTIME (Docker), then
TZ, /etc/timezone and /etc/localtime of this machine. The coordinates are those of the main city of
the zone, from the tz database (zone1970.tab): Australia/Sydney is Sydney. TERRARIUM_LAT/LON win.

A machine in UTC (many servers are) has no place: then the page uses the time zone of the browser.
"""
from __future__ import annotations

import functools
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

import zoneinfo

NO_PLACE = {"UTC", "Etc/UTC", "Etc/UCT", "Etc/GMT", "GMT", "UCT", "Universal", "Zulu", "Etc/Universal", "Etc/Zulu"}


def _dirs() -> list[Path]:
    return [Path(p) for p in zoneinfo.TZPATH if Path(p).is_dir()]


def _valid(name: str | None) -> str | None:
    if not name:
        return None
    name = name.strip().lstrip(":")
    if not re.fullmatch(r"[A-Za-z0-9_+\-/]{1,64}", name) or ".." in name:
        return None
    try:
        ZoneInfo(name)
        return name
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None


@functools.lru_cache(maxsize=1)
def _table() -> dict[str, tuple[float, float]]:
    """{zone: (lat, lon)} from zone1970.tab (or zone.tab)."""
    def deg(s: str, n: int) -> float:
        sign, s = (-1 if s[0] == "-" else 1), s[1:]
        d, m, sec = int(s[:n]), int(s[n:n + 2]), int(s[n + 2:n + 4] or 0)
        return sign * (d + m / 60 + sec / 3600)
    for d in _dirs():
        for f in ("zone1970.tab", "zone.tab"):
            p = d / f
            if not p.exists():
                continue
            out = {}
            for line in p.read_text(errors="replace").splitlines():
                if line.startswith("#") or not line.strip():
                    continue
                parts = line.split("\t")
                m = re.fullmatch(r"([+-]\d{4,6})([+-]\d{5,7})", parts[1]) if len(parts) > 2 else None
                if m:
                    la, lo = m.groups()
                    out[parts[2]] = (round(deg(la, 2), 2), round(deg(lo, 3), 2))
            if out:
                return out
    return {}


def _from_file(path: str) -> str | None:
    """The name of the zone in a TZif file (a mounted /etc/localtime has no name, only its content)."""
    try:
        p = Path(path)
        target = os.path.realpath(p)
        m = re.search(r"zoneinfo/(.+)$", target)
        if m and _valid(m.group(1)):
            return m.group(1)
        data = p.read_bytes()
    except OSError:
        return None
    zones = sorted(_table()) or sorted(available_timezones())
    for d in _dirs():                                   # the same bytes: the same zone
        for z in zones:
            try:
                if (d / z).read_bytes() == data:
                    return z
            except OSError:
                continue
    try:                                                # another tzdata version: the same clock changes
        with open(path, "rb") as f:
            mine = ZoneInfo.from_file(f)
    except (OSError, ValueError):
        return None
    now = datetime.now(timezone.utc)
    probes = [now + timedelta(days=15 * i) for i in range(50)]
    want = [mine.utcoffset(t) for t in probes]
    for z in zones:
        try:
            if [ZoneInfo(z).utcoffset(t) for t in probes] == want:
                return z
        except (ZoneInfoNotFoundError, ValueError, OSError):
            continue
    return None


def zone(env) -> str | None:
    """The IANA name of the machine's time zone, or None."""
    for value in (env.get("TERRARIUM_TZ"),):
        if _valid(value):
            return _valid(value)
    if env.get("TERRARIUM_LOCALTIME"):
        z = _from_file(env["TERRARIUM_LOCALTIME"])
        if z:
            return z
    if _valid(env.get("TZ")):
        return _valid(env["TZ"])
    try:
        z = _valid(Path("/etc/timezone").read_text().split()[0])
        if z:
            return z
    except (OSError, IndexError):
        pass
    return _from_file("/etc/localtime") if Path("/etc/localtime").exists() else None


def coordinates(name: str | None) -> dict | None:
    """{"lat", "lon"} of the main city of a zone, or None (UTC, or a zone without a place)."""
    if not name or name in NO_PLACE:
        return None
    lat_lon = _table().get(name)
    if lat_lon is None:                                 # an alias, e.g. Asia/Calcutta: look for its twin
        try:
            target = os.path.realpath(_dirs()[0] / name)
            twin = next((z for z in _table() if os.path.realpath(_dirs()[0] / z) == target), None)
            lat_lon = _table().get(twin) if twin else None
        except (OSError, IndexError):
            lat_lon = None
    return {"lat": lat_lon[0], "lon": lat_lon[1]} if lat_lon else None
