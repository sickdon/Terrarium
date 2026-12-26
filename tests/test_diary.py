import re
from datetime import date

from terrarium import diary

M = {"cpu_avg": 6.2, "cpu_max": 94.0, "ram_avg": 88.0, "load_max": 3.4, "cores": 2, "disk_end": 71.0,
     "disk_start": 63.0, "net_bytes": 9.3e8, "new": ["app-mail-1"], "gone": [], "snails": 3,
     "sites": {"https://a.test": 1.0, "https://b.test": 0.995}, "updates": 83,
     "reboot_since": 1_800_000_000 - 12 * 86400, "end": 1_800_000_000}


def test_same_day_same_text():
    assert diary.write(date(2026, 12, 25), M) == diary.write(date(2026, 12, 25), M)


def test_everything_is_told():
    weather, text = diary.write(date(2026, 12, 25), M)
    assert weather == "sunny"
    for bit in ("94%", "3.4 on 2 cores", "88%", "8 points", "71%", "New in the garden: app-mail-1.", "3 snails",
                "b.test went quiet", "99.5%", "930.0 MB", "83 updates", "Merry Christmas"):
        assert bit in text, bit
    assert re.search(r"12 days|Day 12", text)


def test_variants():
    m = dict(M, sites={"https://a.test": 1.0, "https://b.test": 1.0}, disk_start=80.0, reboot_since=0,
             new=[], snails=0, load_max=0.5, cpu_max=10.0, ram_avg=40)
    _, text = diary.write(date(2026, 12, 20), m)
    assert "Both sites" in text and ("80% to 71%" in text or "9 points to 71%" in text)
    assert "reboot" not in text and "snail" not in text and "fog" not in text.lower()
    assert "my memory" in diary.write(date(2026, 12, 20), dict(m, reboot_since=m["end"] - 31 * 86400))[1]


def test_human_bytes():
    assert [diary.human_bytes(n) for n in (5, 1500, 2.5e9)] == ["5 B", "1.5 KB", "2.5 GB"]
