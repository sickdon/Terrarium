# Terrarium

**Your server, drawn as a living pixel-art garden — and a diary it writes every night.**

Dashboards are great when you are looking for something. Terrarium is for the other 99% of the time:
a picture you can glance at and *feel* whether things are fine. Every container is a plant, the CPU is
the weather, the disk is a pond. Hover anything to get the real numbers.

![A calm day in the garden](docs/screenshots/day.png)

| | |
|---|---|
| ![Something is wrong: a sick plant and a dead one](docs/screenshots/trouble.png) | ![CPU storm](docs/screenshots/storm.png) |
| ![Dusk, real moon phase](docs/screenshots/dusk.png) | ![Night, with fireflies](docs/screenshots/night.png) |

## How to read the garden

| In the garden | On the server |
|---|---|
| 🌱 **A plant** in a planter | A container, in the planter of its Compose project. Taller = older (full size at 30 days). |
| 🌻 Open flower | Running and **healthy** (healthcheck passing) |
| 🌷 Coloured bud | Running, **no healthcheck** |
| 🥀 Grey petals and ⚠ | **Unhealthy** |
| 🍂 Brown, bent, ✖ | **Stopped unexpectedly** (exited with an error) |
| 💤 Pale bud and *z* | Stopped on purpose, or a one-off job that finished well |
| ☀️ → ☁️ → 🌧 → ⛈ | **CPU**: sunny (a clear sky after sunset), breezy, cloudy, rainy; storm when the load is above 1.5× the cores |
| 🌬 Wind | **Network** traffic |
| 🌫 Mist | **Memory** above 75% |
| 💧 Pond | **Disk** usage (overflows above 80%) |
| 🦋 Butterflies / fireflies | **Websites** that answer; a grey one on the path is a site that is down |
| 🌿 Weeds, 🟣 thistles | Pending **package updates** (one weed per four), thistles are **security** updates |
| 🪧 Sign | A **reboot is required**, with how many days it has been waiting |
| 🐌 Snails | Containers outside any project: test runs, `docker run` |
| 🌙 Sky | The **real** sun, night and moon phase for your location |

The indicators above the picture show the exact numbers, and every element has a hover card
(tap on phones). Nothing is drawn from made-up data, except in demo mode.

### The diary

Every night Terrarium writes a short page about the day that just ended, in the first person,
from the numbers it sampled:

> *Thursday 24 December 2026* — Clear skies all day: CPU averaged 4%. I could hear the bees. The pond
> stayed calm at 63%. Both sites answered every single call; the butterflies were out all day. About
> 1.2 GB went over the wire. 12 updates are growing like weeds by the shed. Day 9 of the 'reboot me'
> sign. The new kernel is still waiting in its pot. Christmas Eve: I wrapped my logs in tinsel. See you
> tomorrow.

## Try it in 10 seconds

No dependencies beyond Python 3.10+:

```bash
git clone https://github.com/sickdon/Terrarium && cd Terrarium
python -m terrarium --demo trouble      # calm | busy | storm | trouble
# open http://127.0.0.1:8080
```

## Run it for real

### On the host (simplest)

```bash
python -m terrarium                     # reads /proc, the disk of /, apt-check and /var/run/reboot-required
DOCKER_URL=unix:///var/run/docker.sock python -m terrarium   # + containers (needs access to the socket)
```

### With Docker Compose

`docker-compose.example.yml` runs Terrarium next to a **read-only** Docker socket proxy and mounts the
host's `/proc` read-only:

```bash
cp docker-compose.example.yml docker-compose.yml   # adjust timezone, location, sites
docker compose up -d
```

### With Prometheus (or VictoriaMetrics, Mimir, Thanos…)

```bash
PROMETHEUS_URL=http://prometheus:9090 PROMETHEUS_SELECTOR='instance="web1:9100"' python -m terrarium
```

| Part | Exporter | Metrics used |
|---|---|---|
| Host | node_exporter | `node_cpu_seconds_total`, `node_memory_*`, `node_filesystem_*` (mountpoint `/`), `node_load*`, `node_network_*`, `node_boot_time_seconds` |
| Containers | cAdvisor | `container_start_time_seconds` (running containers only, no healthchecks — add `DOCKER_URL` for those) |
| Sites | blackbox_exporter | `probe_success`, `probe_duration_seconds` |
| Updates | apt textfile collector | `apt_upgrades_pending`, `node_reboot_required` |

Every part is optional: whatever is missing is simply not drawn.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `TERRARIUM_HOST` / `TERRARIUM_PORT` | `127.0.0.1` / `8080` | Where to listen |
| `TERRARIUM_DATA` | `./terrarium-data` | Folder of the SQLite file (samples and diary) |
| `TERRARIUM_DEMO` | — | `calm`, `busy`, `storm` or `trouble`: a made-up server |
| `TERRARIUM_TZ` | system | Timezone in which the diary closes its days |
| `TERRARIUM_LAT` / `TERRARIUM_LON` | guessed from the browser's timezone | Location of the sun and moon |
| `PROMETHEUS_URL`, `PROMETHEUS_SELECTOR` | — | Read host, containers, sites and updates from Prometheus |
| `DOCKER_URL` | — | `unix:///path.sock` or `http://proxy:2375`: containers with health, restarts and exit codes |
| `TERRARIUM_PARKED` | — | Comma-separated containers stopped on purpose (or label them `terrarium.parked=true`) |
| `TERRARIUM_SITES` | — | Comma-separated URLs to check every minute |
| `TERRARIUM_PROC` / `TERRARIUM_DISK_PATH` | `/proc` / `/` | Where to read the host from (for containers) |

`python -m terrarium --help` lists the command-line flags.

## Embed it in your own page

The front end is two static files with no dependencies, and it works under a strict
Content-Security-Policy (no inline scripts or styles):

```html
<link rel="stylesheet" href="/terrarium.css">
<script src="/terrarium.js" defer></script>
<div data-terrarium data-state-url="/api/garden"></div>
<ol data-terrarium-diary data-diary-url="/api/diary"></ol>   <!-- optional -->
```

`/api/garden` must return what `terrarium.garden.build(snapshot)` returns; `garden.py` documents
the snapshot format, so you can feed it from anything.

## Security

Read-only by design, no authentication of its own, binds to `127.0.0.1`. It shows container names,
images and site URLs: if you publish it, put it behind a reverse proxy with authentication. Never give
it a writable Docker socket. See [SECURITY.md](SECURITY.md).

## Development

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

[MIT](LICENSE)
