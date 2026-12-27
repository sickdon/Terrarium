import http.server
import json
import threading

import pytest

from terrarium import alerts, garden, health, notify


class FakeEntry:
    def __init__(self, gid, name, snap, reachable=True, error=None):
        self.id, self.name, self.kind = gid, name, "local"
        self.snap, self.reachable, self.error = snap, reachable, error


class FakeHouse:
    def __init__(self, *entries):
        self.entries = list(entries)

    def gardens(self):
        return self.entries

    def garden(self, gid):
        e = next(e for e in self.entries if e.id == gid)
        g = garden.build(e.snap, name=e.name)
        return g


class Box:
    kind = "box"

    def __init__(self):
        self.sent = []

    def send(self, m):
        self.sent.append(m)


def snap(api="healthy", running=True, disk=50.0, cpu=5.0, sites=None, security=0):
    return {
        "host": {"cpu": cpu, "ram": 40, "disk": disk, "disk_free": 10e9, "load1": .2, "cores": 2},
        "containers": [{"name": "shop-api-1", "project": "shop", "running": running, "health": api if running else None,
                        "status": "Up 2 hours (unhealthy)" if api == "unhealthy" else None},
                       {"name": "shop-web-1", "project": "shop", "running": True, "health": "healthy"}],
        "sites": sites,
        "updates": {"pending": 3, "security": security, "reboot_required": False},
    }


def watcher(*entries, **kw):
    box = Box()
    house = FakeHouse(*entries)
    return alerts.Watcher(house, [box], **kw), house, box


def test_a_problem_is_sent_once_it_lasts_and_again_when_fixed():
    w, house, box = watcher(FakeEntry("web", "web-1", snap(api="unhealthy")))
    assert w.tick(0) is None                                  # one minute is not news yet
    m = w.tick(60)
    assert m["severity"] == "bad" and m["title"] == "🥀 web-1" and m["text"] == "shop-api-1 is unhealthy — Up 2 hours (unhealthy)"
    assert w.tick(120) is None and len(box.sent) == 1        # not repeated while it lasts
    house.entries[0].snap = snap()
    assert w.tick(180) is None                                # fixed for one check: wait
    m = w.tick(240)
    assert m["severity"] == "ok" and m["text"] == "shop-api-1 is healthy again" and len(box.sent) == 2


def test_a_blip_is_never_sent():
    w, house, box = watcher(FakeEntry("web", "web-1", snap(running=False)))
    w.tick(0)
    house.entries[0].snap = snap()
    w.tick(60), w.tick(120), w.tick(180)
    assert box.sent == []


def test_changes_of_the_same_minute_are_one_message():
    sites = [{"url": "https://shop.example", "up": False}, {"url": "https://blog.example", "up": True,
                                                            "cert_days": 5, "cert_expires": 1}]
    w, _, box = watcher(FakeEntry("web", "web-1", snap(running=False, disk=95, sites=sites, security=2)))
    w.tick(0)
    m = w.tick(60)
    assert len(box.sent) == 2                                  # certs and security go out at once, the rest a minute later
    first, second = box.sent
    assert "certificate of blog.example expires in 5 days" in first["text"] and "2 security updates" in first["text"]
    assert {"shop-api-1 stopped unexpectedly", "shop.example does not answer"} <= {e["text"] for e in second["events"]}
    assert any("disk is 95% full (10.0 GB free)" in e["text"] for e in second["events"])
    assert m is second and m["title"].startswith("Terrarium · web-1: 3 new")


def test_disk_has_a_hysteresis():
    w, house, box = watcher(FakeEntry("web", "web-1", snap(disk=91)))
    w.tick(0), w.tick(60)
    assert "disk is 91% full" in box.sent[-1]["text"]
    house.entries[0].snap = snap(disk=88)                      # below 90 but above 85: still the same problem
    w.tick(120), w.tick(180), w.tick(240)
    assert len(box.sent) == 1
    house.entries[0].snap = snap(disk=70)
    w.tick(300), w.tick(360)
    assert "disk is down to 70%" in box.sent[-1]["text"]


def test_unreachable_garden_keeps_its_other_problems():
    e = FakeEntry("nas", "nas", snap(api="unhealthy"))
    w, house, box = watcher(e, FakeEntry("web", "web-1", snap()))
    w.tick(0), w.tick(60)
    assert "shop-api-1 is unhealthy" in box.sent[-1]["text"].lower() and box.sent[-1]["url"] is None
    e.reachable, e.error = False, "no answer (timed out)"
    for t in (120, 180, 240):
        w.tick(t)
    assert len(box.sent) == 2 and box.sent[-1]["title"] == "🌫 nas" and box.sent[-1]["text"] == "not answering (no answer (timed out))"
    e.reachable, e.error = True, None
    w.tick(300), w.tick(360)
    assert "answers again (silent for 4 min)" == box.sent[-1]["text"] and len(box.sent) == 3   # the plant was not "fixed"


def test_muted_kinds_and_links():
    w, _, box = watcher(FakeEntry("web", "web-1", snap(api="unhealthy", security=1)), muted={"security"},
                        base_url="https://garden.example/")
    w.tick(0), w.tick(60)
    assert len(box.sent) == 1 and "security" not in box.sent[0]["text"] and box.sent[0]["url"] == "https://garden.example/"


def test_state_survives_a_restart(tmp_path):
    path = tmp_path / "alerts.json"
    w, _, box = watcher(FakeEntry("web", "web-1", snap(api="unhealthy")), state_path=path)
    w.tick(0), w.tick(60)
    assert len(box.sent) == 1 and json.loads(path.read_text())
    w2, house2, box2 = watcher(FakeEntry("web", "web-1", snap(api="unhealthy")), state_path=path)
    w2.tick(120), w2.tick(180)
    assert box2.sent == []                                     # already known: not sent again after a restart
    house2.entries[0].snap = snap()
    w2.tick(240), w2.tick(300)
    assert "healthy again" in box2.sent[-1]["text"]


def test_from_env_rejects_unknown_kinds():
    with pytest.raises(ValueError, match="unknown kind"):
        alerts.from_env({"TERRARIUM_WEBHOOK": "https://h.example/x", "TERRARIUM_ALERTS_OFF": "plants,nope"}, FakeHouse(), None)
    assert alerts.from_env({}, FakeHouse(), None) is None


def test_problems_and_assess_agree():
    g = garden.build(snap(api="unhealthy", disk=85))
    keys = [p.key for p in health.problems(g)]
    assert keys == ["plant:shop-api-1:sick"]                   # 85% is a warning in the greenhouse, not an alert
    a = health.assess(g)
    assert a["tone"] == "bad" and a["why"] == ["1 unhealthy", "disk 85%"]
    assert health.assess({}, reachable=False, error="x")["score"] == 1000


# ---------------------------------------------------------------------- channels, against a fake server
@pytest.fixture()
def inbox():
    got = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.path, dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(500 if self.path == "/broken" else (302 if self.path == "/moved" else 200))
            self.send_header("Location", "http://127.0.0.1:9/elsewhere")
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", got
    srv.shutdown()


MSG = {"title": "🥀 web-1: shop-api-1 is unhealthy", "text": "shop-api-1 is unhealthy", "severity": "bad",
       "url": "https://garden.example/", "events": []}


def test_ntfy_and_webhook(inbox):
    base, got = inbox
    chans = notify.from_env({"TERRARIUM_NTFY": f"{base}/my-garden", "TERRARIUM_NTFY_TOKEN": "tk",
                             "TERRARIUM_WEBHOOK": f"{base}/hook, {base}/broken"})
    res = notify.deliver(chans, MSG)
    assert res == [("ntfy", None), ("webhook", None), ("webhook", "HTTP 500")]
    path, headers, body = got[0]
    assert path == "/" and body["topic"] == "my-garden" and body["priority"] == 4 and body["click"] == MSG["url"]
    assert headers["Authorization"] == "Bearer tk" and body["title"].startswith("🥀")      # emoji: JSON, not headers
    hook = got[1][2]
    assert hook["text"] == hook["content"] and "shop-api-1" in hook["message"] and hook["source"] == "terrarium"


def test_redirects_are_not_followed(inbox):
    base, got = inbox
    assert notify.deliver([notify.Webhook(f"{base}/moved")], MSG) == [("webhook", "HTTP 302")]
    assert len(got) == 1


def test_errors_never_show_the_secret(caplog):
    t = notify.Telegram("123456:SECRET-TOKEN", "42")
    t.send = lambda m: notify._post("http://127.0.0.1:9/bot123456:SECRET-TOKEN/sendMessage", {}, timeout=1)
    res = notify.deliver([t], MSG)
    assert res[0][0] == "telegram" and "SECRET" not in res[0][1] and "SECRET" not in caplog.text


@pytest.mark.parametrize("env, match", [
    ({"TERRARIUM_NTFY": "ftp://x/y"}, "http"), ({"TERRARIUM_NTFY": "https://ntfy.sh"}, "topic"),
    ({"TERRARIUM_TELEGRAM_TOKEN": "nocolon", "TERRARIUM_TELEGRAM_CHAT": "1"}, "BotFather"),
    ({"TERRARIUM_SMTP": "smtps://u:p@mail.example"}, "MAIL_TO"), ({"TERRARIUM_SMTP": "http://x"}, "smtp"),
])
def test_bad_configuration_is_explained(env, match):
    with pytest.raises(ValueError, match=match):
        notify.from_env(env)


def test_email_settings():
    e = notify.Email("smtp://me%40example.com:p%40ss@mail.example", "a@example.com, b@example.com")
    assert (e.host, e.port, e.tls, e.user, e.password, e.sender) == ("mail.example", 587, False, "me@example.com", "p@ss", "me@example.com")
    assert e.to == ["a@example.com", "b@example.com"] and notify.Email("smtps://mail.example", "a@x").port == 465


def test_italian(monkeypatch):
    from datetime import date

    from terrarium import diary, export, i18n
    assert i18n.pick({"TERRARIUM_LANG": "it"}) == "it" and i18n.pick({"TERRARIUM_LANG": "xx"}) is None and i18n.pick({}) is None
    w, house, box = watcher(FakeEntry("web", "web-1", snap(api="unhealthy", disk=95)), lang="it")
    w.tick(0), w.tick(60)
    assert {e["text"] for e in box.sent[-1]["events"]} == {"shop-api-1 non sta bene — Up 2 hours (unhealthy)",
                                                             "il disco è pieno al 95% (10.0 GB liberi)"}
    house.entries[0].snap = snap()
    w.tick(120), w.tick(180)
    assert "shop-api-1 sta di nuovo bene" in box.sent[-1]["text"] and "di nuovo a posto" in box.sent[-1]["title"]
    a = health.assess(garden.build(snap(api="unhealthy")), lang="it")
    assert a["label"] == "Ha bisogno di te" and a["why"] == ["1 non sta bene"]
    weather, text = diary.write(date(2026, 12, 24), {"cpu_avg": 4, "cores": 2, "disk_start": 50, "disk_end": 50,
                                                      "sites": {"https://a": 1.0}}, "it")
    assert weather == "sunny" and "Vigilia di Natale" in text and "il sito" in text.lower()
    assert diary.write(date(2026, 12, 24), {"cpu_avg": 4}, "it") == diary.write(date(2026, 12, 24), {"cpu_avg": 4}, "it")
    assert diary.title(date(2026, 12, 24), "it") == "Giovedì 24 dicembre 2026"
    assert export.LABEL["bad"] == "Needs you"           # the API keeps its English codes; labels follow TERRARIUM_LANG
