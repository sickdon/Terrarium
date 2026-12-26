"""The diary: every night the server writes a few lines about the day that just ended.

``write(day, m)`` turns the numbers of one day into text. Phrases are picked with a random generator
seeded by the date, so the same day with the same numbers always gives the same page.

The measures dict ``m`` (every key optional except ``cpu_avg``)::

    cpu_avg, cpu_max      % busy over the day / at the busiest moment
    ram_avg               % memory used, average
    load_max, cores       highest 1-minute load, number of cores
    disk_start, disk_end  % disk used at the start and at the end of the day
    net_bytes             bytes in + out over the day
    new, gone             container names that appeared / disappeared compared to the day before
    snails                number of one-off containers seen
    sites                 {url: fraction of the day it was up (0..1)}
    updates               pending package updates at the end of the day
    reboot_since          epoch seconds since when a reboot is required (0/None = not required)
    end                   epoch seconds of the end of the day
"""
from __future__ import annotations

import random
from datetime import date

from .garden import REBOOT_MEMORY_DAYS, weather


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


OPENINGS = {
    "sunny": ["A quiet, sunny day. My {cores} cores mostly sunbathed (CPU averaged {cpu:.0f}%).",
              "Clear skies all day: CPU averaged {cpu:.0f}%. I could hear the bees.",
              "Nothing but sun. {cpu:.0f}% average CPU — I almost dozed off."],
    "breezy": ["A breezy day, a few things to do: CPU averaged {cpu:.0f}%.",
               "Light wind, light work. CPU averaged {cpu:.0f}%, nothing I couldn't handle."],
    "cloudy": ["Cloudy today. Someone kept me busy: CPU averaged {cpu:.0f}%.",
               "Grey skies, steady work. {cpu:.0f}% CPU on average."],
    "rainy": ["It rained all day: CPU averaged {cpu:.0f}%. Good for the plants, tiring for me.",
              "A wet one. {cpu:.0f}% CPU on average, the gutters were full."],
    "stormy": ["What a storm. CPU averaged {cpu:.0f}% and the load went over my {cores} cores.",
               "Thunder all day: {cpu:.0f}% average CPU. I kept the lights on."],
}
PEAK = ["At the busiest moment the clouds piled up to {max:.0f}% — probably someone building something heavy.",
        "There was one big downpour, up to {max:.0f}% CPU. Then it cleared.",
        "A short squall hit {max:.0f}% at some point. I didn't complain."]
QUEUE = ["The load peaked at {load:.1f} on {cores} cores: for a while everybody had to queue."]
FOG = ["Thick fog over the garden: memory averaged {ram:.0f}%.",
       "Misty all day, memory at {ram:.0f}% on average. I kept my thoughts short."]
POND_UP = ["The pond rose {delta:.0f} points to {end:.0f}% — build layers, I suspect.",
           "Water level up {delta:.0f} points (disk at {end:.0f}%). Somebody keeps pouring images in."]
POND_DOWN = ["Someone drained the pond: disk went from {start:.0f}% to {end:.0f}%. I feel lighter.",
             "Big clean-up: the disk dropped {delta:.0f} points to {end:.0f}%. Thank you, gardener."]
POND_STILL = ["The pond stayed calm at {end:.0f}%.", "Disk steady at {end:.0f}%, the frogs approve."]
SITES_OK = ["{all} answered every single call; the butterflies were out all day.",
            "{all} stayed up all day. Butterflies: {n}, all accounted for."]
SITE_DOWN = "{site} went quiet for a while (up {pct:.1f}% of the day)."
NEW = "New in the garden: {names}."
GONE = "{names} left the garden."
SNAILS = ["{n} snails crossed the garden (one-off containers) and none of them stayed.",
          "{n} snails passed through — test runs, mostly. They left a shiny trail in the logs."]
SNAIL = ["A single snail crossed the garden today (a one-off container)."]
WIND = ["About {bytes} went over the wire.", "{bytes} of wind blew through the network card."]
WEEDS = "{n} updates are growing like weeds by the shed."
SIGN = ["The 'reboot me' sign has been up for {d} days now. I'm patient. Mostly.",
        "Day {d} of the 'reboot me' sign. The new kernel is still waiting in its pot."]
SIGN_OLD = ["The 'reboot me' sign has been up for longer than I can remember (30 days, my memory span).",
            "The 'reboot me' sign is older than my memory. The new kernel is still waiting in its pot."]
CLOSINGS = ["Goodnight.", "See you tomorrow.", "— your server", "Lights off.", "Over and out.", "Zzz."]
HOLIDAYS = {(12, 24): "Christmas Eve: I wrapped my logs in tinsel.", (12, 25): "Merry Christmas, by the way.",
            (12, 31): "Last day of the year. Happy new year, gardener.", (1, 1): "Happy new year!"}


def _names(names: list[str], limit: int = 4) -> str:
    if len(names) > limit:
        return ", ".join(names[:limit]) + f" and {len(names) - limit} more"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def write(day: date, m: dict) -> tuple[str, str]:
    """(weather, text) for one day. Deterministic: same date and numbers, same text."""
    rnd = random.Random(day.isoformat())
    cores = int(m.get("cores") or 1)
    w = weather(m["cpu_avg"], None, cores)
    out = [rnd.choice(OPENINGS[w]).format(cores=cores, cpu=m["cpu_avg"])]
    if (m.get("cpu_max") or 0) >= max(40, m["cpu_avg"] * 2.5):
        out.append(rnd.choice(PEAK).format(max=m["cpu_max"]))
    if (m.get("load_max") or 0) > 1.5 * cores:
        out.append(rnd.choice(QUEUE).format(load=m["load_max"], cores=cores))
    if (m.get("ram_avg") or 0) >= 85:
        out.append(rnd.choice(FOG).format(ram=m["ram_avg"]))
    end, start = m.get("disk_end"), m.get("disk_start")
    if end is not None:
        delta = end - (start if start is not None else end)
        if delta >= 2:
            out.append(rnd.choice(POND_UP).format(delta=delta, end=end))
        elif delta <= -2:
            out.append(rnd.choice(POND_DOWN).format(delta=-delta, start=start, end=end))
        else:
            out.append(rnd.choice(POND_STILL).format(end=end))
    if m.get("new"):
        out.append(NEW.format(names=_names(m["new"])))
    if m.get("gone"):
        out.append(GONE.format(names=_names(m["gone"])))
    snails = int(m.get("snails") or 0)
    if snails == 1:
        out.append(rnd.choice(SNAIL))
    elif snails > 1:
        out.append(rnd.choice(SNAILS).format(n=snails))
    sites = m.get("sites") or {}
    down = sorted((s, p) for s, p in sites.items() if p < 0.999)
    if sites and not down:
        n = len(sites)
        out.append(rnd.choice(SITES_OK).format(n=n, all={1: "The site", 2: "Both sites"}.get(n, f"All {n} sites")))
    for s, p in down[:3]:
        out.append(SITE_DOWN.format(site=s.replace("https://", "").replace("http://", "").rstrip("/"), pct=100 * p))
    if m.get("net_bytes"):
        out.append(rnd.choice(WIND).format(bytes=human_bytes(m["net_bytes"])))
    if (m.get("updates") or 0) >= 1:
        out.append(WEEDS.format(n=int(m["updates"])))
    if m.get("reboot_since") and m.get("end"):
        d = int((m["end"] - m["reboot_since"]) // 86400)
        if d >= REBOOT_MEMORY_DAYS:
            out.append(rnd.choice(SIGN_OLD))
        elif d >= 1:
            out.append(rnd.choice(SIGN).format(d=d))
    if (day.month, day.day) in HOLIDAYS:
        out.append(HOLIDAYS[(day.month, day.day)])
    out.append(rnd.choice(CLOSINGS))
    return w, " ".join(out)
