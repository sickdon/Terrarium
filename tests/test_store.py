from datetime import date
from zoneinfo import ZoneInfo

from terrarium import garden
from terrarium.store import Store, sample_from

TZ = ZoneInfo("Europe/Rome")


def fill(store, day, cpu=5.0, plants=("a-web-1",), every=300, sites=None):
    start, end = Store.bounds(day, TZ)
    for i, ts in enumerate(range(start, end, every)):
        store.add_sample(ts, {"cpu": cpu + (50 if i == 100 else 0), "ram": 40, "disk": 60 + i * 0.02, "load1": 0.2,
                              "cores": 2, "net_bps": 1000, "plants": list(plants), "snails": ["snail"] if i == 3 else [],
                              "sites": sites or {"https://a.test": i != 10}, "updates": 7, "reboot_since": 0})


def test_sample_from_snapshot():
    snap = {"host": {"cpu": 3, "ram": 4, "disk": 5, "load1": 0.1, "cores": 2, "net_bps": 9},
            "containers": [{"name": "a-web-1", "project": "a", "running": True}],
            "sites": [{"url": "https://a.test", "up": True}],
            "updates": {"pending": 3, "security": 0, "reboot_required": True, "reboot_since": 123}}
    s = sample_from(snap, garden.build(snap))
    assert s["plants"] == ["a-web-1"] and s["sites"] == {"https://a.test": True}
    assert s["updates"] == 3 and s["reboot_since"] == 123 and s["cpu"] == 3


def test_measure_and_pages(tmp_path):
    st = Store(tmp_path / "t.db")
    fill(st, date(2026, 12, 23), plants=("a-web-1",))
    fill(st, date(2026, 12, 24), plants=("a-web-1", "a-mail-1"))
    m = st.measure(date(2026, 12, 24), TZ)
    assert m["cpu_max"] == 55 and abs(m["cpu_avg"] - 5.17) < 0.01
    assert m["new"] == ["a-mail-1"] and m["gone"] == [] and m["snails"] == 1
    assert abs(m["sites"]["https://a.test"] - 287 / 288) < 1e-9
    assert abs(m["net_bytes"] - 1000 * 300 * 287) < 1
    assert m["disk_start"] == 60 and m["disk_end"] > 65
    assert st.measure(date(2026, 12, 22), TZ) is None                     # no samples
    now = Store.bounds(date(2026, 12, 25), TZ)[0] + 3600
    assert st.write_missing(now, TZ) == 2
    assert st.write_missing(now, TZ) == 0                                  # never twice
    pages = st.pages()
    assert [p["day"] for p in pages] == ["2026-12-24", "2026-12-23"]
    assert "Christmas Eve" in pages[0]["text"] and pages[0]["title"] == "Thursday 24 December 2026"


def test_daylight_saving_day_is_23_hours():
    a, b = Store.bounds(date(2026, 3, 29), TZ)
    assert b - a == 23 * 3600


def test_old_samples_are_dropped(tmp_path):
    st = Store(tmp_path / "t.db")
    st.add_sample(1_000, {"cpu": 1})
    st.add_sample(1_000 + 9 * 86400, {"cpu": 1})
    assert len(st.samples(0, 2_000_000)) == 1


def test_history_is_compact(tmp_path):
    from terrarium import garden
    from terrarium.store import sample_from
    st = Store(tmp_path / "h.db")
    for i, health in enumerate(["healthy", "unhealthy", None]):
        snap = {"host": {"cpu": 5 + 40 * i, "ram": 50, "disk": 40, "load1": .1, "cores": 2, "net_bps": 100},
                "containers": [{"name": "a-1", "project": "a", "running": health is not None, "health": health}]
                + ([{"name": "a-2", "project": "a", "running": True}] if i else []),
                "sites": [{"url": "https://x.test", "up": i != 1}], "updates": {"pending": 4, "security": 1}}
        st.add_sample(1000 + 300 * i, sample_from(snap, garden.build(snap)))
    h = st.history(0, 5000)
    assert h["names"] == ["a-1", "a-2"] and h["sites"] == ["https://x.test"]
    assert [f["p"] for f in h["frames"]] == ["b.", "kg", "wg"] and [f["s"] for f in h["frames"]] == ["1", "0", "1"]
    assert [f["w"] for f in h["frames"]] == ["sunny", "cloudy", "stormy"] and h["frames"][0]["sec"] == 1
