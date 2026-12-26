import pytest

from terrarium import garden


def test_weather_from_cpu_and_load():
    assert garden.weather(None) == "unknown"
    assert [garden.weather(c, 0.1, 2) for c in (3, 10, 30, 60, 90)] == ["sunny", "breezy", "cloudy", "rainy", "stormy"]
    assert garden.weather(10, 4.0, 2) == "stormy"          # run queue well above the cores


@pytest.mark.parametrize("c, status", [
    ({"running": True, "health": "healthy"}, "blooming"),
    ({"running": True, "health": None}, "green"),
    ({"running": True, "health": "starting"}, "starting"),
    ({"running": True, "health": "unhealthy"}, "sick"),
    ({"running": False}, "wilted"),
    ({"running": False, "oneshot_ok": True}, "dormant"),
    ({"running": False, "parked": True}, "dormant"),
])
def test_plant_status(c, status):
    assert garden.plant_status(c) == status


def test_beds_and_snails():
    containers = [
        {"name": "b-web-1", "project": "b", "running": True, "health": "healthy", "age_s": 3 * 86400},
        {"name": "a-db-1", "project": "a", "running": False, "age_s": 90 * 86400, "restarts": 2},
        {"name": "eager_turing", "project": "", "running": True},
        {"name": "a-test-tests-run-1", "project": "a-test", "running": True},
        {"name": "idle_snail", "project": "", "running": False},
    ]
    beds, snails = garden.beds(containers)
    assert [b["project"] for b in beds] == ["a", "b"]
    web = beds[1]["plants"][0]
    assert web["status"] == "blooming" and web["growth"] == pytest.approx(0.1) and web["age_days"] == 3.0
    assert beds[0]["plants"][0]["growth"] == 1.0 and beds[0]["plants"][0]["restarts"] == 2
    assert beds[0]["summary"]["wilted"] == 1
    assert snails == ["eager_turing", "a-test-tests-run-1"]          # only running wanderers
    assert garden.beds(None) == (None, [])


def test_seed_is_stable():
    assert garden.seed("x") == garden.seed("x") != garden.seed("y")


def test_updates_weeds_and_reboot_sign():
    now = 1_800_000_000
    g = garden.build({"updates": {"pending": 41, "security": 3, "reboot_required": True, "reboot_since": now - 5 * 86400}}, now=now)
    u = g["updates"]
    assert (u["weeds"], u["thistles"], u["reboot_days"], u["reboot_days_capped"]) == (10, 3, 5, False)
    g = garden.build({"updates": {"pending": 0, "security": 0, "reboot_required": True, "reboot_since": now - 40 * 86400}}, now=now)
    assert g["updates"]["reboot_days_capped"] and g["updates"]["weeds"] == 0 and g["updates"]["reboot_reason"] is None
    g = garden.build({"updates": {"pending": 0, "security": 0, "reboot_required": True, "reboot_reason": "kernel x"}}, now=now)
    assert g["updates"]["reboot_reason"] == "kernel x"
    g = garden.build({"updates": {"pending": 0, "security": 0, "reboot_required": False, "reboot_reason": "stale"}}, now=now)
    assert g["updates"]["reboot_reason"] is None


def test_build_and_summary():
    snap = {"host": {"cpu": 62, "ram": 50, "disk": 81, "load1": 0.4, "cores": 2, "net_bps": 1000},
            "containers": [{"name": "a-web-1", "project": "a", "running": False}],
            "sites": [{"url": "https://a.test", "up": True, "latency_s": 0.1234}, {"url": "https://b.test", "up": False}]}
    g = garden.build(snap, location={"lat": 1, "lon": 2})
    assert g["available"] and g["weather"] == "rainy" and g["location"] == {"lat": 1, "lon": 2}
    assert g["sites"]["up"] == 1 and g["sites"]["list"][0]["latency_ms"] == 123
    assert g["updates"] is None
    assert garden.summary(g) == "1 plants · rainy · 1 wilting"
    assert garden.build({})["available"] is False


def test_many_containers_are_all_counted():
    cs = [{"name": f"app{i}-web-1", "project": f"p{i % 7}", "running": True, "health": "healthy"} for i in range(250)]
    g = garden.build({"containers": cs})
    drawn = sum(len(b["plants"]) for b in g["beds"])
    assert drawn == garden.MAX_PLANTS == 200 and g["plants_total"] == 250
    g = garden.build({"containers": cs[:30] + [{"name": "eager_turing", "project": "", "running": True}]})
    assert g["plants_total"] == 30 and sum(len(b["plants"]) for b in g["beds"]) == 30
