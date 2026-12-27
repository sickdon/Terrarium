"""SQLite storage: a small sample every few minutes, and the diary pages written from them.

The diary only needs the samples of the last two days, so samples older than KEEP_DAYS are deleted.
Diary pages are kept forever (a few hundred bytes each).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path

from . import diary, garden as garden_mod

KEEP_DAYS = 8
MIN_SAMPLES = 12            # at least an hour of samples (every 5 min) to write a page
MAX_GAP_S = 900             # network bytes are integrated only across gaps shorter than this
BACKFILL_DAYS = 7

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    ts INTEGER PRIMARY KEY,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS diary (
    day TEXT PRIMARY KEY,
    weather TEXT NOT NULL,
    text TEXT NOT NULL,
    measures TEXT NOT NULL DEFAULT '{}',
    written_at INTEGER NOT NULL
);
"""


LETTER = {"blooming": "b", "green": "g", "starting": "s", "sick": "k", "wilted": "w", "dormant": "d"}


def sample_from(snapshot: dict, garden: dict) -> dict:
    """The few numbers a diary page and the time-lapse need, out of one snapshot and its garden."""
    h = snapshot.get("host") or {}
    u = snapshot.get("updates")
    beds = garden.get("beds")
    return {
        "st": {p["name"]: LETTER.get(p["status"], "g") for b in beds for p in b["plants"]} if beds is not None else None,
        "sec": u.get("security") if u else None,
        "cpu": h.get("cpu"), "ram": h.get("ram"), "disk": h.get("disk"), "load1": h.get("load1"),
        "cores": h.get("cores"), "net_bps": h.get("net_bps"),
        "plants": sorted(p["name"] for b in garden.get("beds") or [] for p in b["plants"]) if garden.get("beds") is not None else None,
        "snails": garden.get("snails") or [],
        "sites": {s["url"]: bool(s["up"]) for s in snapshot.get("sites") or []} if snapshot.get("sites") is not None else None,
        "updates": u.get("pending") if u else None,
        "reboot_since": (u.get("reboot_since") or 0) if u and u.get("reboot_required") else 0,
    }


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self.conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    # ---------------------------------------------------------------- samples
    def add_sample(self, ts: float, sample: dict) -> None:
        with self._lock, self.conn() as c:
            c.execute("INSERT OR REPLACE INTO samples (ts, data) VALUES (?, ?)", (int(ts), json.dumps(sample)))
            c.execute("DELETE FROM samples WHERE ts < ?", (int(ts) - KEEP_DAYS * 86400,))

    def samples(self, start: float, end: float) -> list[tuple[int, dict]]:
        with self.conn() as c:
            rows = c.execute("SELECT ts, data FROM samples WHERE ts >= ? AND ts < ? ORDER BY ts", (int(start), int(end)))
            return [(r["ts"], json.loads(r["data"])) for r in rows]

    # ---------------------------------------------------------------- diary
    @staticmethod
    def bounds(day: date, tz: tzinfo) -> tuple[int, int]:
        start = datetime(day.year, day.month, day.day, tzinfo=tz)
        return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())

    def measure(self, day: date, tz: tzinfo) -> dict | None:
        """The diary measures of one day, from the samples; None without enough samples."""
        start, end = self.bounds(day, tz)
        rows = self.samples(start, end)
        host = [(ts, s) for ts, s in rows if s.get("cpu") is not None]
        if len(host) < MIN_SAMPLES:
            return None
        cpu = [s["cpu"] for _, s in host]
        ram = [s["ram"] for _, s in host if s.get("ram") is not None]
        load = [s["load1"] for _, s in host if s.get("load1") is not None]
        disk = [s["disk"] for _, s in host if s.get("disk") is not None]
        net = 0.0
        for (t0, a), (t1, b) in zip(host, host[1:]):
            if t1 - t0 <= MAX_GAP_S and a.get("net_bps") is not None:
                net += a["net_bps"] * (t1 - t0)

        def names(rs):
            out = set()
            for _, s in rs:
                out.update(s.get("plants") or [])
            return out

        today = names(rows)
        yesterday = names(self.samples(start - 86400, start))
        sites: dict[str, list[bool]] = {}
        for _, s in rows:
            for url, up in (s.get("sites") or {}).items():
                sites.setdefault(url, []).append(up)
        last = rows[-1][1]
        return {
            "cpu_avg": sum(cpu) / len(cpu), "cpu_max": max(cpu),
            "ram_avg": sum(ram) / len(ram) if ram else None,
            "load_max": max(load) if load else None, "cores": last.get("cores") or 1,
            "disk_start": disk[0] if disk else None, "disk_end": disk[-1] if disk else None,
            "net_bytes": net,
            "new": sorted(today - yesterday) if yesterday else [],
            "gone": sorted(yesterday - today) if today and yesterday else [],
            "snails": len({n for _, s in rows for n in s.get("snails") or []}),
            "sites": {u: sum(v) / len(v) for u, v in sites.items()},
            "updates": last.get("updates"),
            "reboot_since": last.get("reboot_since") or 0,
            "end": end,
        }

    def write_missing(self, now: float, tz: tzinfo, lang: str | None = None) -> int:
        """Write the pages of the closed days that have none yet. Returns how many were written."""
        today = datetime.fromtimestamp(now, tz).date()
        with self.conn() as c:
            have = {r["day"] for r in c.execute("SELECT day FROM diary")}
        written = 0
        for i in range(1, BACKFILL_DAYS + 1):
            day = today - timedelta(days=i)
            if day.isoformat() in have:
                continue
            m = self.measure(day, tz)
            if m is None:
                continue
            weather, text = diary.write(day, m, lang)
            with self._lock, self.conn() as c:
                c.execute("INSERT OR IGNORE INTO diary (day, weather, text, measures, written_at) VALUES (?, ?, ?, ?, ?)",
                          (day.isoformat(), weather, text, json.dumps({k: v for k, v in m.items() if k != "sites"}), int(now)))
            written += 1
        return written

    # ---------------------------------------------------------------- time-lapse
    def history(self, start: float, end: float) -> dict:
        """The samples between two times, compact: one letter per plant and one digit per site.

        ``names`` and ``sites`` list every plant and site seen; in a frame, ``p`` has one status letter
        per name (``.`` = not there then, see LETTER) and ``s`` one digit per site (1 up, 0 down).
        """
        rows = self.samples(start, end)
        names = sorted({n for _, s in rows for n in (s.get("st") or {})})
        urls = sorted({u for _, s in rows for u in (s.get("sites") or {})})
        frames = []
        for ts, s in rows:
            if s.get("cpu") is None and s.get("st") is None:
                continue
            st, sites = s.get("st"), s.get("sites")
            cpu, load, cores = s.get("cpu"), s.get("load1"), s.get("cores")
            frames.append({
                "t": ts, "cpu": cpu, "ram": s.get("ram"), "disk": s.get("disk"), "load1": load, "cores": cores,
                "net": s.get("net_bps"), "w": garden_mod.weather(cpu, load, cores) if cpu is not None else "unknown",
                "p": None if st is None else "".join(st.get(n, ".") for n in names),
                "s": None if sites is None else "".join("." if u not in sites else ("1" if sites[u] else "0") for u in urls),
                "u": s.get("updates"), "sec": s.get("sec"), "rb": bool(s.get("reboot_since")), "sn": (s.get("snails") or [])[:12],
            })
        return {"version": 1, "from": int(start), "to": int(end), "names": names, "sites": urls, "frames": frames,
                "weather_text": garden_mod.WEATHER_TEXT}

    def pages(self, limit: int = 60, lang: str | None = None) -> list[dict]:
        with self.conn() as c:
            rows = c.execute("SELECT day, weather, text FROM diary ORDER BY day DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = date.fromisoformat(r["day"])
            out.append({"day": r["day"], "title": diary.title(d, lang), "weather": r["weather"], "text": r["text"]})
        return out
