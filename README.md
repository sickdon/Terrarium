<p align="center">
  <img src="docs/logo.svg" width="96" height="96" alt="">
</p>

<h1 align="center">Terrarium</h1>

<p align="center">
  <b>Your server, drawn as a living pixel-art garden — and a diary it writes every night.</b>
</p>

<p align="center">
  <a href="https://github.com/sickdon/Terrarium/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/sickdon/Terrarium?sort=semver&color=4f9a3f"></a>
  <a href="https://github.com/sickdon/Terrarium/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/sickdon/Terrarium/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/sickdon/Terrarium/pkgs/container/terrarium"><img alt="Docker image" src="https://img.shields.io/badge/docker-ghcr.io%2Fsickdon%2Fterrarium-2496ed?logo=docker&logoColor=white"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&logoColor=white">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-0-success">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/github/license/sickdon/Terrarium?color=blue"></a>
</p>

<p align="center">
  <a href="https://sickdon.github.io/Terrarium/"><b>Live demo</b></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#what-terrarium-sees">What it sees</a> ·
  <a href="#how-to-read-the-garden">How to read it</a> ·
  <a href="#several-servers-the-greenhouse">Greenhouse</a> ·
  <a href="#proxmox-ve">Proxmox</a> ·
  <a href="#a-wall-screen-or-an-old-ipad">Wall screen</a> ·
  <a href="#notifications">Notifications</a> ·
  <a href="#home-assistant-homepage-and-prometheus">Home Assistant</a> ·
  <a href="#data-sources">Data sources</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

---

Dashboards are great when you are looking for something. Terrarium is for the other 99% of the time:
a picture you can glance at and *feel* whether things are fine. Every container is a plant, the CPU is
the weather, the disk is a pond. Hover anything to get the real numbers.

It is a free, self-hosted **server monitoring dashboard** for your **homelab**: **Docker** containers and
their healthchecks, **Proxmox** VMs and LXC containers, or anything in **Prometheus**, with uptime and
certificate checks for your websites, **alerts** (ntfy, Telegram, Discord, Slack, e-mail) and a
**wall-display** mode for an old iPad or a Raspberry Pi screen. Read-only, one small container, no
dependencies.

<a href="https://sickdon.github.io/Terrarium/"><img src="docs/screenshots/garden.gif" alt="The garden through a day: a clear sky while the CPU is idle, clouds and a storm as it gets busy, a container failing and its flower wilting, a snowstorm in winter, the real moon at night"></a>

<sub>Click it to try the live demo, nothing to install.</sub>

![A calm day in the garden](docs/screenshots/day.png)

| | |
|---|---|
| ![Something is wrong: a sick plant and a dead one](docs/screenshots/trouble.png) | ![CPU storm](docs/screenshots/storm.png) |
| ![Dusk, real moon phase](docs/screenshots/dusk.png) | ![Night, with fireflies](docs/screenshots/night.png) |

<p align="center"><img src="docs/screenshots/phone.png" width="300" alt="On a phone: swipe along the garden, tap a plant for its card"></p>

## Features

- 🌱 **Every container is a plant**, grouped in planters by Compose project, growing with its age.
  Healthy ones bloom, unhealthy ones turn grey, crashed ones wilt.
- ⛅ **The host is the weather**: CPU and load are the sky, the network a windsock and the wind, memory
  the mist, the disk a pond.
- 🦋 **Websites, certificates, updates and reboots** become butterflies (autumn-coloured when the
  https certificate expires within 14 days), weeds, thistles and a sign by the shed.
- 🔔 **It tells you**: when a container stops or turns unhealthy, a site goes down, a certificate is
  about to expire, the disk fills up or a server stops answering, a message on ntfy, Telegram, a
  webhook (Slack, Discord, Gotify…) or e-mail; and another one when it is fine again.
- 🏠 **Home Assistant, Homepage and Prometheus**: `/api/summary` is one small JSON for a status
  light, `/metrics` has every number of every garden.
- 🌙 **The real sky**: sun, night and moon phase where the server is, found from its time zone.
- 📓 **A diary**: every night the server writes a short page about its day.
- ⏪ **A time slider**: drag back through the last 24 hours, or press ▶ and watch the day go by:
  the night it rained (CPU), the hour a container went down, the real sky of that moment.
- 🐝 **Bees and seasons**: a bee visits every container created in the last day (a deploy), and the
  garden has the real season where the server is: snow on the ground in winter, blossom in spring,
  falling leaves in autumn. The sky is always the CPU: in winter it still rains, and the storm
  becomes a snowstorm.
- 🖼 **A wall screen**: `#kiosk` fills the screen, pans along a long garden, keeps the screen on and
  dims at night; installable on the home screen, and it runs on old iPads (iOS 12 and later).
- 🔍 **Exact on hover**: every element has a card with the real numbers, and the indicators above the
  picture show percentages and thresholds.
- 🏡 **A greenhouse for all your servers**: one page with a small garden per server, the ones that
  need you first, and a fogged-up glass for a server that stops answering.
- 🖥 **Proxmox VE**: every VM and LXC container becomes a plant, every node a garden.
- 🔌 **Reads what you already have**: `/proc`, the Docker API, the Proxmox API, or any
  Prometheus-compatible API.
- 📱 **Any screen, any size**: every plant has a slot of its own, so a server with many containers
  is a longer garden, never a squashed one (up to 200 plants; the HUD says if more are not drawn).
  On a phone the garden stays big enough to read and you swipe along it; tap a plant for its card.
- 🇬🇧 🇮🇹 **English and Italian**: the pages follow the browser, `TERRARIUM_LANG=it` also writes
  the diary, the notifications and `/api/summary` in Italian. More languages are one file away
  (`terrarium/web/i18n.js`, `terrarium/i18n.py`).
- 🔒 **Read-only and tiny**: Python standard library and plain JavaScript, no build step, no
  dependencies, a strict Content-Security-Policy. Runs on amd64 and arm64 (Raspberry Pi included).

## Quick start

### Try the demo

**Online, nothing to install: [sickdon.github.io/Terrarium](https://sickdon.github.io/Terrarium/)** —
five made-up servers in a greenhouse, with their time slider and diary. Or on your machine:

```bash
docker run --rm -p 127.0.0.1:8080:8080 -e TERRARIUM_DEMO=greenhouse ghcr.io/sickdon/terrarium:1
# open http://127.0.0.1:8080   demos: greenhouse | calm | busy | storm | trouble | proxmox
```

### Watch a Docker host

Download [`docker-compose.yml`](https://github.com/sickdon/Terrarium/releases/latest/download/docker-compose.yml)
from the latest release. It runs Terrarium next to a **read-only** Docker socket proxy and mounts the
host's `/proc` read-only. Set your timezone and location, then:

```bash
curl -LO https://github.com/sickdon/Terrarium/releases/latest/download/docker-compose.yml
docker compose up -d
# open http://127.0.0.1:8080
```

### Without Docker (Python 3.10+)

Every [release](https://github.com/sickdon/Terrarium/releases/latest) has a wheel with no dependencies:

```bash
pipx install https://github.com/sickdon/Terrarium/releases/download/v1.13.1/terrarium_garden-1.13.1-py3-none-any.whl
terrarium                                   # reads /proc, the disk of /, apt-check and the reboot flag
DOCKER_URL=unix:///var/run/docker.sock terrarium   # + containers (needs access to the socket)
```

### On a home server: Unraid, CasaOS, TrueNAS, Proxmox

| Platform | How |
|---|---|
| **Proxmox VE**, Debian, Ubuntu, Raspberry Pi OS | In a Debian 12 LXC container (or any Debian/Ubuntu host): `curl -fsSL https://raw.githubusercontent.com/sickdon/Terrarium/main/deploy/install.sh \| sudo sh`. A systemd service, settings in `/etc/terrarium.env`; run it again to upgrade. Then [Proxmox VE](#proxmox-ve) for the token. |
| **Unraid** | Docker → Add Container → Template URL: `https://raw.githubusercontent.com/sickdon/Terrarium/main/deploy/unraid/terrarium.xml` |
| **CasaOS**, ZimaOS | App Store → Custom Install → Import: [`deploy/casaos/docker-compose.yml`](deploy/casaos/docker-compose.yml) |
| **TrueNAS SCALE** (24.10+) | Apps → Discover Apps → ⋮ → Install via YAML: the release's `docker-compose.yml` |
| **Portainer**, Dockge, Komodo | A new stack from the release's `docker-compose.yml` |

### From source

```bash
git clone https://github.com/sickdon/Terrarium && cd Terrarium
python -m terrarium --demo trouble
```

Terrarium has no authentication of its own and listens on `127.0.0.1`. To see it from elsewhere,
publish it through a reverse proxy with authentication (see [Security](#security)).

## What Terrarium sees

There is nothing to list by hand: Terrarium watches **the machine it runs on** and draws whatever it
can read. A part it cannot read is simply left out of the picture, never guessed.

| Part of the garden | Where it comes from | What you do |
|---|---|---|
| Weather, wind, mist, pond | The host's `/proc` and the disk | Nothing (in Docker: mount `/proc` read-only, as the Compose file does) |
| Plants | **Every** container of the Docker host, grouped by Compose project; health from your healthchecks | Give it the Docker API (`DOCKER_URL`), read-only through the proxy in the Compose file |
| Dormant plants | Containers you stopped on purpose | Label them `terrarium.parked=true`, or list them in `TERRARIUM_PARKED` |
| Butterflies | The websites you list, checked every minute, and their https certificates | `TERRARIUM_SITES=https://a.example,https://b.example` |
| Weeds and thistles | Pending updates: `apt-check` on the host, or Ubuntu's login-banner summary | Nothing on the host; in Docker mount `/var/lib/update-notifier` read-only (Ubuntu) |
| The reboot sign | `/var/run/reboot-required`, and a newer kernel in `/boot` than the running one | Nothing on the host; in Docker mount `/boot` read-only |
| Sun, moon, season | The machine's time zone (`Australia/Sydney` → the sky of Sydney); in UTC, the browser's | Nothing (in Docker the Compose file mounts `/etc/localtime`); `TERRARIUM_LAT` / `TERRARIUM_LON` to be exact |

So in practice:

- **Docker host** — the release's `docker-compose.yml` already has every mount above. Set timezone,
  location and sites, `docker compose up -d`, done. New containers appear as new plants by themselves.
- **Directly on a host** — `terrarium` reads everything except containers; add `DOCKER_URL` for those.
- **You already run Prometheus** — `PROMETHEUS_URL` and Terrarium takes everything from your exporters
  instead, and it can draw a server other than the one it runs on (see [Data sources](#data-sources)).

Inside a container Terrarium never sees `/` or `/run` (the Docker socket lives there): only the
read-only paths above, as an unprivileged user.

## How to read the garden

| In the garden | On the server |
|---|---|
| 🌱 **A plant** in a planter | A container, in the planter of its Compose project. Its species comes from its name and never changes; every plant of a species looks the same, only the status changes it. The age is in the hover card. |
| 🌻 Open flower | Running and **healthy** (healthcheck passing) |
| 🌷 Coloured bud | Running, **no healthcheck** |
| 🥀 Grey petals and ⚠ | **Unhealthy** |
| 🍂 Brown, bent, ✖ | **Stopped unexpectedly** (exited with an error) |
| 💤 Pale bud and *z* | Stopped on purpose, or a one-off job that finished well |
| ☀️ → ☁️ → 🌧 → ⛈ | **CPU**: sunny (a clear sky after sunset), breezy, cloudy, rainy; storm when the load is above 1.5× the cores, a snowstorm 🌨 in winter |
| 🎐 Windsock and 🌬 wind lines | **Network** traffic: the windsock hangs when quiet and stands straight out when busy, one stripe per ten times the traffic (1 KB/s … 10 MB/s); wind lines cross the garden, more and faster with more traffic |
| 🌫 Mist | **Memory** above 75%: it settles behind the planters, thicker towards 100%; no mist = memory is fine |
| 💧 Pond | **Disk** usage (overflows above 80%) |
| 🦋 Butterflies / fireflies | **Websites** that answer; a grey one on the path is a site that is down; autumn-coloured wings (yellow and brown; an amber firefly at night) = its https **certificate** expires within 14 days or is not valid |
| 🌿 Weeds, 🟣 thistles | Pending **package updates** (one weed per four), thistles are **security** updates |
| 🪧 Sign | A **reboot is required**, with how many days it has been waiting and why (hover it) |
| 🐌 Snails | Containers outside any project: test runs, `docker run` |
| 🐝 Bees | A container **created less than a day ago**: a deploy, or a container recreated (they sleep at night) |
| 🌙 Sky | The **real** sun, night and moon phase where the server is, and its local time |
| ❄️ 🌸 🍂 Season | The **real** season where the server is (south of the equator too): snow on the ground in winter, blossom in spring, falling leaves in autumn. Scenery only: in winter too the rain is rain, only the storm turns into a snowstorm |

The indicators above the picture show the exact numbers, and every element has a hover card
(tap on phones). Nothing is drawn from made-up data, except in demo mode.

**The time slider** under the garden goes back through the last 24 hours, one step per sample
(every 5 minutes): the sky, the weather, the plants, the butterflies and the weeds as they were then,
and the indicators with the numbers of that moment. ▶ plays the day in half a minute; ● Live comes
back. It starts with the samples taken after the upgrade to 1.7.

### The diary

Every night Terrarium writes a short page about the day that just ended, in the first person,
from the numbers it sampled:

> *Thursday 24 December 2026* — Clear skies all day: CPU averaged 4%. I could hear the bees. The pond
> stayed calm at 63%. Both sites answered every single call; the butterflies were out all day. About
> 1.2 GB went over the wire. 12 updates are growing like weeds by the shed. Day 9 of the 'reboot me'
> sign. The new kernel is still waiting in its pot. Christmas Eve: I wrapped my logs in tinsel. See you
> tomorrow.

## A wall screen, or an old iPad

![An iPad on a shelf, in winter: the garden fills the screen](docs/screenshots/kiosk.png)

For a moment on any screen, press **⛶** on the top right of the garden (or the **F** key): full screen
with the wall-screen look, Esc or ✕ to leave.

Terrarium was made to be glanced at: an old tablet on a shelf is the perfect place for it. Open the
garden with `#kiosk` at the end of the address:

```text
http://terrarium.lan:8080/#kiosk                  one server
http://terrarium.lan:8080/#kiosk&cycle=30         a greenhouse: every garden in turn, 30 s each
http://terrarium.lan:8080/#token=…&kiosk          with a token (options are joined with &)
```

- The garden fills the screen, and a long garden pans slowly from end to end by itself.
- The screen stays on where the browser allows it (Wake Lock: HTTPS or `localhost`; otherwise set
  *Auto-Lock: Never* on the iPad), the picture dims after sunset (`&dim=off` to keep it bright) and
  moves a pixel or two now and then, so nothing burns in. The page reloads every six hours.
- **Add to Home Screen** (Safari: Share → Add to Home Screen) opens it full screen, without the
  address bar, like an app. Guided Access (Settings → Accessibility) keeps it there.
- Plain JavaScript that runs on **iOS 12 and later** (iPad Air, iPad mini 2 and newer) and on
  any Android tablet with Chrome; `&fps=10` draws fewer frames per second on a slow one.

## Notifications

Terrarium can tell you when something goes wrong, so you do not have to look at the garden all day.
Set one or more channels:

```yaml
TERRARIUM_NTFY: https://ntfy.sh/a-long-random-topic-name     # the ntfy app on your phone, nothing to sign up
# TERRARIUM_TELEGRAM_TOKEN: 123456:ABC…    # a bot from @BotFather
# TERRARIUM_TELEGRAM_CHAT: "123456789"     # your chat id (send /start to the bot, then ask @userinfobot)
# TERRARIUM_WEBHOOK: https://hooks.slack.com/services/…   # Slack, Discord, Mattermost, Gotify, Home Assistant
# TERRARIUM_SMTP: smtps://me%40example.com:app-password@smtp.example.com   # e-mail
# TERRARIUM_MAIL_TO: me@example.com
TERRARIUM_URL: https://garden.example.com      # optional: a link to the garden in every message
```

Then check that the messages arrive:

```bash
docker compose exec terrarium python -m terrarium --test-notify
```

| Message | When |
|---|---|
| 🥀 / 🍂 | A container turns **unhealthy** or **stops unexpectedly** (for 2 minutes); on Proxmox a guest with *Start at boot* is stopped |
| 🦋 | A website does not answer (2 minutes) |
| 🔒 | An https certificate expires within 14 days, or is not valid |
| 💧 | The disk is 90% full (fine again below 85%) |
| 🌫 | Memory above 92% for 5 minutes |
| ⛈ | A CPU storm for 10 minutes |
| 🟣 / 🪧 | Security updates are waiting / a reboot is required |
| 🌫 | A server of the greenhouse stops answering (3 minutes), or its data source does |
| ✅ | Each of these is fine again |

Everything that changes in the same minute arrives as **one** message, a problem is sent once and
not repeated, and the state is kept in the data folder, so a restart does not send it again. Leave
out the kinds you do not want with `TERRARIUM_ALERTS_OFF=security,reboot`, and the "fine again"
messages with `TERRARIUM_ALERTS_RECOVERY=off`. On a greenhouse, configure the channels on the
greenhouse only: it watches every server it shows.

## Home Assistant, Homepage and Prometheus

`/api/summary` is one small JSON for a status light: `status` is `ok`, `warn`, `bad` or `muted`
(no data), `headline` says why in words, then counts and one row per garden (`?g=<id>` for one).

```json
{"status": "bad", "label": "Needs you", "headline": "shop: 1 stopped unexpectedly, 1 unhealthy",
 "need_you": 1, "worth_a_look": 0, "gardens_total": 3, "plants": {"total": 31, "healthy": 27, "attention": 2},
 "sites": {"up": 2, "total": 3}, "updates": {"pending": 44, "security": 3}, "reboot_required": true, "gardens": […]}
```

**Home Assistant** (`configuration.yaml`):

```yaml
rest:
  - resource: http://terrarium.lan:8080/api/summary
    # headers: { Authorization: "Bearer <TERRARIUM_TOKEN>" }
    scan_interval: 60
    sensor:
      - name: Terrarium
        value_template: "{{ value_json.status }}"
        json_attributes: [label, headline, need_you, plants, sites, updates, reboot_required]
```

Then an automation on `sensor.terrarium` changing to `bad`, or a card with its `headline`.

**Homepage** (`services.yaml`):

```yaml
- Terrarium:
    href: http://terrarium.lan:8080
    widget:
      type: customapi
      url: http://terrarium.lan:8080/api/summary
      mappings:
        - { field: label, label: Garden }
        - { field: { plants: attention }, label: Need you }
        - { field: { updates: pending }, label: Updates }
```

**Prometheus**: `/metrics` has every number of every garden (`terrarium_cpu_percent`,
`terrarium_plant_status`, `terrarium_site_cert_days`, `terrarium_garden_up`…), with the same token
as the API if one is set:

```yaml
scrape_configs:
  - job_name: terrarium
    # authorization: { credentials: <TERRARIUM_TOKEN> }
    static_configs: [{ targets: ["terrarium.lan:8080"] }]
```

## Several servers: the greenhouse

![The greenhouse: six servers, the ones that need you first](docs/screenshots/greenhouse.png)

Run Terrarium on every server as usual, then tell **one** of them about the others:

```yaml
TERRARIUM_GARDENS: nas=http://192.168.1.20:8080, web-2=https://web-2.example.com/terrarium
```

Its page becomes a greenhouse: a small live garden per server, sorted by how much they need you
(stopped containers, sites down, a full disk, a CPU storm, security updates, a pending reboot), each
with the reason in words. Click one to open its whole garden and its diary. A server that stops
answering stays in the greenhouse behind fogged-up glass, with how long it has been silent: that is
often the most important thing on the page.

- The greenhouse **reads** the others' `/api/garden` every minute. Nothing is pushed, nothing is
  written, and each server keeps working on its own.
- The other servers must be reachable from the greenhouse: publish their port as `8080:8080` on a LAN
  or a VPN (Tailscale, WireGuard), or behind your reverse proxy with HTTPS.
- Protect them with a token: `TERRARIUM_TOKEN=…` on each server, the same value as
  `TERRARIUM_GARDENS_TOKEN=…` on the greenhouse. A browser opens a protected server as
  `http://server:8080/#token=…` (the part after `#` never reaches the server logs).
- `TERRARIUM_LOCAL=off` leaves the greenhouse's own machine out, for example on a small Raspberry Pi
  that only shows the others.

## Proxmox VE

![A Proxmox node: VMs and LXC containers in their pools](docs/screenshots/proxmox.png)

Every **VM and LXC container** becomes a plant, in the planter of its **pool** (otherwise "vms" and
"lxc"), and every **node** of the cluster becomes a garden of the greenhouse: its CPU is the weather,
its root disk the pond, its pending packages the weeds, and a newer Proxmox kernel than the running
one puts up the reboot sign.

| Guest | Plant |
|---|---|
| Running | Green bud (Proxmox has no healthcheck for guests) |
| HA state `error`, `fence` or `recovery` | Unhealthy |
| Stopped, with *Start at boot* on | **Wilted**: it should be running |
| Stopped otherwise, or paused | Dormant: stopped on purpose |
| Template | Not drawn |

Terrarium only needs a **read-only** API token. On a Proxmox node:

```bash
pveum user add terrarium@pve
pveum acl modify / --users terrarium@pve --roles PVEAuditor
pveum user token add terrarium@pve garden --privsep 0      # prints the secret once
```

Then, wherever Terrarium runs (an LXC container on the node itself is fine):

```yaml
PROXMOX_URL: https://192.168.1.10:8006
PROXMOX_TOKEN: terrarium@pve!garden=<the secret>
PROXMOX_FINGERPRINT: AB:CD:…      # Node → System → Certificates → Fingerprint
```

Most Proxmox hosts have a self-signed certificate: with `PROXMOX_FINGERPRINT`, Terrarium checks that
exact certificate and **sends the token only to it**. If your node has a certificate from a public CA
(ACME), leave the fingerprint out and it is checked normally. `PROXMOX_VERIFY_TLS=false` skips the
check entirely; avoid it.

A typical home lab: Terrarium in a small LXC container with `PROXMOX_URL` for the nodes and
`TERRARIUM_GARDENS` for the Docker VM and the NAS, which run their own Terrarium.

## Data sources

Every part is optional: whatever is missing is simply not drawn. Sources can be combined, for
example the host from Prometheus and the containers from the Docker API: `DOCKER_URL` and
`TERRARIUM_SITES` take over containers and sites from Prometheus when they are set.

| Source | Enable with | Gives |
|---|---|---|
| Local | the default when `PROMETHEUS_URL` is not set | CPU, load, memory, network, disk, uptime, updates, reboot flag (see [What Terrarium sees](#what-terrarium-sees)) |
| Docker API | `DOCKER_URL` | Containers with health, restarts, exit codes and Compose project |
| Prometheus-compatible | `PROMETHEUS_URL`, `PROMETHEUS_SELECTOR` | Host, containers, sites and updates from exporters (below) |
| Website checks | `TERRARIUM_SITES` | Up/down and response time, checked every minute |

### With Prometheus (or VictoriaMetrics, Mimir, Thanos…)

```bash
PROMETHEUS_URL=http://prometheus:9090 PROMETHEUS_SELECTOR='instance="web1:9100"' terrarium
```

| Part | Exporter | Metrics used |
|---|---|---|
| Host | node_exporter | `node_cpu_seconds_total`, `node_memory_*`, `node_filesystem_*` (mountpoint `/`), `node_load*`, `node_network_*`, `node_boot_time_seconds` |
| Containers | cAdvisor | `container_start_time_seconds` (running containers only, no healthchecks — add `DOCKER_URL` for those) |
| Sites | blackbox_exporter | `probe_success`, `probe_duration_seconds` |
| Updates | apt textfile collector | `apt_upgrades_pending`, `node_reboot_required` |

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `TERRARIUM_HOST` / `TERRARIUM_PORT` | `127.0.0.1` / `8080` | Where to listen |
| `TERRARIUM_DATA` | `./terrarium-data` | Folder of the SQLite file (samples and diary) |
| `TERRARIUM_DEMO` | — | `calm`, `busy`, `storm` or `trouble`: a made-up server |
| `TERRARIUM_TZ` | the machine's | Time zone of the clocks, the season and the diary's midnight. Found by itself: on the machine, or in Docker from the host's `/etc/localtime` mounted at `TERRARIUM_LOCALTIME` (as in the Compose file), or `TZ` |
| `TERRARIUM_LAT` / `TERRARIUM_LON` | the main city of the time zone | Where the sun and the moon are (`Australia/Sydney` is Sydney). A machine in UTC has no place: then the browser's time zone is used |
| `TERRARIUM_LOCALTIME` | — | A mounted copy of the host's `/etc/localtime` (Docker), to find its time zone |
| `PROMETHEUS_URL`, `PROMETHEUS_SELECTOR` | — | Read host, containers, sites and updates from Prometheus |
| `DOCKER_URL` | — | `unix:///path.sock` or `http://proxy:2375`: containers with health, restarts and exit codes |
| `TERRARIUM_PARKED` | — | Comma-separated containers stopped on purpose (or label them `terrarium.parked=true`) |
| `TERRARIUM_SITES` | — | Comma-separated URLs to check every minute |
| `TERRARIUM_PROC` / `TERRARIUM_DISK_PATH` | `/proc` / `/` | Where to read the host from (for containers) |
| `TERRARIUM_REBOOT_FILE` | `/var/run/reboot-required` | The file whose presence means a reboot is needed |
| `TERRARIUM_UPDATES_FILE` | `/var/lib/update-notifier/updates-available` | Ubuntu's update summary, used when `apt-check` is not available |
| `TERRARIUM_BOOT_DIR` | `/boot` | Installed kernels: a newer one than the running kernel puts up the reboot sign |
| `TERRARIUM_LOG` | `INFO` | Log level |
| `TERRARIUM_LANG` | — | `it`: the diary, the notifications, `/api/summary` and the pages in Italian (without it the pages follow the browser, the rest is English) |
| `TERRARIUM_NAME` | the Docker host's name, or the hostname | This garden's name, shown as its title |
| `TERRARIUM_GARDENS` | — | Other Terrariums to show in the greenhouse: `name=http(s)://host:port, …` |
| `TERRARIUM_GARDENS_TOKEN` | — | Token sent to those servers |
| `TERRARIUM_TOKEN` | — | Require this token on `/api/*` (`Authorization: Bearer`, or `#token=` in the browser) |
| `TERRARIUM_LOCAL` | `on` | `off` leaves this machine out of the greenhouse |
| `TERRARIUM_HOSTS` | any | Comma-separated host names the page may be opened as (`garden.lan,127.0.0.1`): any other `Host` is refused, which stops DNS-rebinding pages from reading the garden |
| `PROXMOX_URL`, `PROXMOX_TOKEN` | — | Proxmox VE API and a read-only (PVEAuditor) API token |
| `PROXMOX_FINGERPRINT` | — | SHA-256 fingerprint of a self-signed Proxmox certificate |
| `PROXMOX_NODES` | all | Comma-separated nodes to show |
| `PROXMOX_VERIFY_TLS` | `true` | `false` skips the certificate check (not recommended) |
| `TERRARIUM_NTFY`, `TERRARIUM_NTFY_TOKEN` | — | [Notifications](#notifications) to an ntfy topic (`https://ntfy.sh/topic`), with a token for a protected server |
| `TERRARIUM_TELEGRAM_TOKEN`, `TERRARIUM_TELEGRAM_CHAT` | — | Notifications from a Telegram bot to a chat |
| `TERRARIUM_WEBHOOK` | — | Comma-separated URLs that get a JSON POST (`text`, `content`, `message`, `events`) |
| `TERRARIUM_SMTP`, `TERRARIUM_MAIL_TO`, `TERRARIUM_MAIL_FROM` | — | E-mail: `smtps://user:password@host` (port 465) or `smtp://…` (STARTTLS, 587) |
| `TERRARIUM_URL` | — | The address of the garden, linked in the messages |
| `TERRARIUM_ALERTS_OFF` | — | Kinds not to send: `unreachable`, `nodata`, `plants`, `sites`, `certs`, `disk`, `memory`, `storm`, `security`, `reboot` |
| `TERRARIUM_ALERTS_RECOVERY` | `on` | `off`: no "fine again" messages |

In the address of the page, after `#` and joined with `&`: `token=…`, `kiosk`, `cycle=30`, `dim=off`,
`fps=10`, `season=winter`, `lang=it` (see [A wall screen](#a-wall-screen-or-an-old-ipad)).

`terrarium --help` lists the command-line flags; `terrarium --test-notify` sends a test message to
every notification channel.

## Embed it in your own page

The front end is two static files with no dependencies, and it works under a strict
Content-Security-Policy (no inline scripts or styles):

```html
<link rel="stylesheet" href="/terrarium.css">
<script src="/i18n.js" defer></script>         <!-- optional: other languages -->
<script src="/terrarium.js" defer></script>
<div data-terrarium data-state-url="/api/garden" data-history-url="/api/history"></div>   <!-- history: optional -->
<ol data-terrarium-diary data-diary-url="/api/diary"></ol>   <!-- optional -->
```

`/api/garden` must return what `terrarium.garden.build(snapshot)` returns; `garden.py` documents
the snapshot format, so you can feed it from anything.

## Security

Read-only by design, binds to `127.0.0.1`, and has no login of its own: `TERRARIUM_TOKEN` protects
the data API (and `/metrics`) when servers and tools talk to each other, not a page for people.
The only things it sends out are the notifications you configure. If browsers on your network can
reach it directly, set `TERRARIUM_HOSTS` to the names you open it with, so a malicious web page cannot
read it through DNS rebinding. The greenhouse never follows redirects, so a server cannot send it,
or its token, anywhere else. It shows container names,
images and site URLs: if you publish it, put it behind a reverse proxy with authentication. Never give
it a writable Docker socket. See [SECURITY.md](SECURITY.md).

Every release is built by GitHub Actions from its tag, and you can check it: the image is signed
with cosign (keyless; verify with cosign 3 or newer) and has an SBOM and build provenance; the wheel
and the source archive have build provenance attestations.

```bash
cosign verify ghcr.io/sickdon/terrarium:1 \
  --certificate-identity-regexp '^https://github.com/sickdon/Terrarium/\.github/workflows/release\.yml@refs/tags/v' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
gh attestation verify terrarium_garden-*.whl --repo sickdon/Terrarium
```

## Contributing

Bug reports, ideas for new garden elements, new data sources and better pixel art are welcome.
Read [CONTRIBUTING.md](CONTRIBUTING.md) for the setup (two commands) and the few rules that keep
Terrarium small and safe, and the [Code of Conduct](CODE_OF_CONDUCT.md).

```bash
pip install pytest && python -m pytest -q
node --check terrarium/web/terrarium.js
```

Plain Python and plain JavaScript, on purpose: no build step, nothing to update.

## Prior art and inspiration

Calm technology and ambient displays: Natalie Jeremijenko's *Dangling String* at Xerox PARC, the
Ambient Orb, build-status lava lamps, and *Peep, the network auralizer*, which turned network events
into birdsong.

## License

Terrarium is released under the [MIT License](LICENSE).
