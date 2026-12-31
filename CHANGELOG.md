# Changelog

All notable changes to Terrarium are written here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/): the garden JSON (`version` field) and the
environment variables are the public interface.

## [Unreleased]

## [1.13.2] - 2026-12-31

### Fixed

- **Full screen shows the garden alone**, indicators and picture, on the whole screen, even when it is
  part of another page (a panel with its own menu and margins). Without the Fullscreen API the garden
  covers the page.

## [1.13.1] - 2026-12-31

### Fixed

- **Full screen takes the whole screen.** Under the indicators the garden is as tall as the screen and
  as wide: the meadow grows sideways on a wide screen and gets narrower on a 4:3 tablet, so there are
  no empty bands (a garden with many plants is still wider, and pans). The same for `#kiosk`.
- The ⛶ button no longer dims the garden at night: only a wall screen (`#kiosk`) does.

## [1.13.0] - 2026-12-31

### Added

- **A full-screen button**: ⛶ on the top right of the garden and of the greenhouse (or the F key)
  opens the browser's full screen with the wall-screen look of `#kiosk`; Esc or ✕ to leave. Where the
  browser cannot go full screen (iPhone), it gives the wall-screen look in the page.

### Documentation

- An animation at the top of the README (CPU from idle to storm, a failing container, the winter
  snowstorm, the night), and screenshots whose clocks match their sky.
- The online demo can be found: a real title and description, link previews with a picture
  (`docs/social.png`), a few words on what Terrarium is, `robots.txt` and `sitemap.xml`. A page with
  `<meta name="terrarium-keep-title">` keeps its own title.

## [1.12.0] - 2026-12-28

### Changed

- **Every plant is about as tall as the sunflower**, so each one stands out at a glance: taller
  tulips, roses, daisies, lavender and cacti, and the hydrangea grows as a little tree on a short
  trunk. The screenshots are new.

## [1.11.0] - 2026-12-27

### Changed

- **In winter the storm is a snowstorm.** When the load is well above the cores (the storm), in
  winter thick snow blows sideways across a garden gone white, with no lightning, and the weather is
  called *Snowstorm*. Clear, breezy, cloudy and rainy stay the same in every season: in winter too
  the rain is rain.

## [1.10.0] - 2026-12-27

### Changed

- **The sky, the clocks and the season are those of the machine.** Terrarium finds its time zone by
  itself (`TERRARIUM_TZ`, the host's `/etc/localtime` mounted at `TERRARIUM_LOCALTIME` in Docker,
  `TZ`, `/etc/timezone`), and puts the sun and the moon over the main city of that zone: a server in
  `Australia/Sydney` gets the sky of Sydney, its summer in December and its local time on the page.
  `TERRARIUM_LAT`/`TERRARIUM_LON` still win. A machine in UTC has no place of its own: the page then
  uses the browser's time zone (`/api/place`). The diary closes its days at the machine's midnight.
- The Compose file and the templates no longer come with Rome in them: they mount the host's
  `/etc/localtime` instead.
- **The rain is always rain.** In winter the CPU rain no longer falls as snow, and the weather keeps
  its usual names: the sky and what falls from it only ever mean the CPU. The snow stays on the
  ground, as scenery.

## [1.9.0] - 2026-12-27

### Added

- **Italian.** The pages follow the language of the browser (`#lang=it` or `#lang=en` to choose);
  `TERRARIUM_LANG=it` also writes the diary, the notifications and the labels of `/api/summary` in
  Italian, and makes it the language of every page. The words live in `terrarium/web/i18n.js` and
  `terrarium/i18n.py`: a new language is one table in each.

### Fixed

- "1 hours" in the age of a plant younger than an hour and a half.

## [1.8.0] - 2026-12-27

### Added

- **An online demo** on GitHub Pages: five made-up servers with their time slider and diary,
  rebuilt every day (`tools/build_demo.py`).
- **Home-server installs**: an Unraid template, a CasaOS/ZimaOS app, and `deploy/install.sh` for
  Debian, Ubuntu, Raspberry Pi OS and Proxmox LXC containers (a hardened systemd service, the wheel
  checked against `SHA256SUMS`, run again to upgrade).
- **Verifiable releases**: the image is signed with cosign (keyless) and carries an SBOM and build
  provenance; the wheel and the source archive have provenance attestations.
- Publishing to PyPI with trusted publishing, as soon as it is enabled for the project.

### Changed

- Every GitHub Action is pinned to a commit.
- The greenhouse takes `data-garden-url`, and a garden `data-greenhouse-url`, for pages served
  somewhere else than the root.

## [1.7.0] - 2026-12-27

### Added

- **A time slider** under the garden: drag back through the last 24 hours, or press ▶ to watch the
  day go by. Sky, weather, plants, butterflies, weeds and the indicators show that moment. The
  samples now keep the state of every plant; `/api/history` serves them, compact.
- **Kiosk mode** for a wall screen or an old tablet: `#kiosk` fills the screen, pans along a long
  garden, keeps the screen on (Wake Lock), dims after sunset, shifts a pixel now and then against
  burn-in and reloads every six hours. `#kiosk&cycle=30` shows every garden of a greenhouse in turn.
- **Add to Home Screen**: a web app manifest and icons, full screen on iPad and Android.
- **Bees** visit every container created less than a day ago (a deploy).
- **Seasons** from the date and your hemisphere: snow in winter (and the CPU rain falls as snow),
  blossom in spring, falling leaves in autumn. `#season=` picks one.

### Changed

- The front end runs on Safari 12 (iOS 12, old iPads): no `replaceChildren`, touch events when there
  are no pointer events, ES2018 syntax checked in CI.
- A demo container was deployed five hours ago, so the demo has a bee.

## [1.6.0] - 2026-12-27

### Added

- **Notifications.** Terrarium tells you when a container stops or turns unhealthy, a website goes
  down, an https certificate is about to expire, the disk fills up, memory runs out, a CPU storm
  lasts, security updates or a reboot are waiting, or a server of the greenhouse stops answering;
  and again when it is fine. To ntfy, Telegram, a webhook (Slack, Discord, Mattermost, Gotify, Home
  Assistant) or e-mail. A problem is sent once it lasts, changes of the same minute arrive as one
  message, and a restart does not repeat what you already know. `terrarium --test-notify` checks the
  channels.
- **Certificates.** For every https site the certificate is read every few hours: the hover card says
  when it expires, the butterfly gets autumn-coloured wings within 14 days, the HUD and the greenhouse
  count it. With Prometheus, `probe_ssl_earliest_cert_expiry` from the blackbox exporter.
- **`/api/summary`**: one small JSON for a status light (Home Assistant, Homepage, scripts), with the
  reasons in words.
- **`/metrics`**: every number of every garden in the Prometheus format.

## [1.5.0] - 2026-12-26

### Added

- **A windsock for the network**, on a pole between the sign and the pond: it hangs when the network
  is quiet and stands straight out when it is busy, one more stripe for every ten times the traffic
  (1 KB/s, 10 KB/s, 100 KB/s, 1 MB/s, 10 MB/s). Its hover card has the exact rate and the scale.
- **Wind lines** crossing the garden from left to right, more and faster with more traffic.

### Changed

- The memory mist is thicker and settles behind the planters and the plants, which stay sharp in
  front of it.

## [1.4.0] - 2026-12-26

### Changed

- **Every container is drawn, and readable.** Each plant has a slot of its own: a server with many
  containers gets a longer garden instead of plants squashed on top of each other. Up to 200 plants
  (was 80, and the rest were dropped silently); beyond that the HUD says how many are not drawn.
- **Phones and small windows.** The garden is never shown smaller than 1.6 screen points per pixel
  (1.25 with a mouse): when it does not fit, it scrolls sideways. A tap opens a plant's card, a
  swipe scrolls; the card and the caption stay in view. The indicators fit three to a row.
- **Clearer flowers**: a dark outline around every flower head and bud, thicker stems, brighter leaves.

## [1.3.1] - 2026-12-26

### Fixed

- Hills, hedge, planters and path could disappear, leaving the plants floating on the sky. Browsers
  may discard the pixels of off-screen canvases (Chrome on Android does it to tabs in the
  background), and the garden kept using the empty layers. It now notices and draws them again,
  and also redraws them whenever the tab becomes visible.

## [1.3.0] - 2026-12-26

### Changed

- **Every plant of a species now looks the same.** Before, two tulips could differ in colour,
  height, flower size and leaves, because all of them came from the container's name and age. Now
  each species has one realistic look: red tulips, pink roses, white daisies, yellow sunflowers,
  purple lavender, blue hydrangeas, cacti with a magenta flower. Only the status changes a plant
  (open flower, bud, half open, sick, wilted, dormant). A container keeps its species.
- More detailed flowers: tulip cups, roses with sepals, daisy and sunflower buds that show their
  petals, lavender as a clump of three spikes, hydrangea mopheads, cactus flowers.
- The greenhouse thumbnails use the same colours and heights per species.
- The age of a container is no longer drawn as the height of its plant; it is in the hover card.

### Fixed

- The "All gardens" link showed on a page with a single garden.

## [1.2.1] - 2026-12-26

### Security

- The greenhouse no longer follows redirects. Before, a server listed in `TERRARIUM_GARDENS`
  could answer with a redirect and receive the greenhouse's request, with its token, at any
  other address (including `ftp://` and internal ones). Update if you use `TERRARIUM_GARDENS`.
- Node names and guest ids coming from the Proxmox API are checked before they are used in
  API paths and in database file names.
- New `TERRARIUM_HOSTS`: refuse any other `Host` header, against DNS rebinding.
- Connections that stop sending are closed after 30 seconds instead of holding a thread.
- `PROXMOX_FINGERPRINT` accepts the openssl format too and refuses a malformed value at startup;
  `PROXMOX_VERIFY_TLS=false` without a fingerprint now logs a warning.

## [1.2.0] - 2026-12-26

### Added

- **The greenhouse**: several servers on one page. `TERRARIUM_GARDENS=name=url, …` lists other
  Terrariums; each becomes a small live garden, sorted by how much it needs you, with the reasons in
  words. Click one for its whole garden and its diary. A server that stops answering stays behind
  fogged-up glass, with how long it has been silent.
- **Proxmox VE**: `PROXMOX_URL` and a read-only (PVEAuditor) API token turn every VM and LXC
  container into a plant, in the planter of its pool, and every node into a garden. A stopped guest
  with *Start at boot* wilts; one stopped on purpose sleeps; HA errors make it sick. Pending packages
  are weeds and a newer Proxmox kernel puts up the reboot sign. `PROXMOX_FINGERPRINT` pins a
  self-signed certificate so the token is only ever sent to that server.
- `TERRARIUM_TOKEN` protects the data API (`Authorization: Bearer`, or `#token=` in the browser).
- `TERRARIUM_NAME`, with the Docker host's name as the default (the socket proxy now allows `GET /info`).
- `TERRARIUM_LOCAL=off`, for a greenhouse that only shows other servers.
- Demos: `proxmox`, and `greenhouse` with six servers, one of them not answering.

### Changed

- The garden JSON has two new fields, `name` and `sources`; nothing was removed.

## [1.1.0] - 2026-12-26

### Added

- Weeds, thistles and the reboot sign now work in the Docker image too. Terrarium reads Ubuntu's
  update summary (`/var/lib/update-notifier/updates-available`, the text of the login banner) when
  `apt-check` is not available, and puts up the reboot sign when `/boot` has a newer kernel than the
  running one. The Compose file mounts both folders read-only; `/run` stays out of reach.
- The reboot sign's hover card says why: which kernel is waiting, and which other packages
  (from `/var/run/reboot-required.pkgs`).
- New settings `TERRARIUM_UPDATES_FILE` and `TERRARIUM_BOOT_DIR`.
- README: a "What Terrarium sees" section that explains where each part of the garden comes from.

### Changed

- When both are known, the reboot sign counts its days from the oldest reason, usually the day the
  new kernel was installed.

## [1.0.0] - 2026-12-26

The first public release.

### Added

- A pixel-art garden drawn from live server metrics: every container is a plant in the planter of
  its Compose project, the CPU is the weather, network is wind, memory is mist, the disk is a pond.
- Plant states for healthy, running without a healthcheck, starting, unhealthy, stopped by an error,
  and stopped on purpose or finished one-off jobs. Plants grow with the age of the container.
- Websites as butterflies (fireflies at night), package updates as weeds, security updates as
  thistles, a sign when a reboot is required, snails for containers outside any project.
- The real sun, night sky and moon phase for your location. The name of the weather follows the sun:
  a clear sky after sunset instead of "sunny".
- Hover (or tap) cards with the exact numbers for every element, and a row of indicators with
  percentages and thresholds above the picture.
- A diary: every night the server writes a short page about the day, from the samples it kept.
- Data sources: local `/proc` and disk, the Docker API (read-only), Prometheus-compatible APIs
  (Prometheus, VictoriaMetrics, Mimir, Thanos) with node_exporter, cAdvisor, blackbox_exporter and
  the apt textfile collector, and built-in website checks. Four demo scenarios.
- A front end of two static files with no dependencies, working under a strict
  Content-Security-Policy, that can be embedded in any page.
- Docker image for linux/amd64 and linux/arm64, a Compose example with a read-only socket proxy,
  and a Python package with no dependencies.

[Unreleased]: https://github.com/sickdon/Terrarium/compare/v1.13.2...HEAD
[1.13.2]: https://github.com/sickdon/Terrarium/compare/v1.13.1...v1.13.2
[1.13.1]: https://github.com/sickdon/Terrarium/compare/v1.13.0...v1.13.1
[1.13.0]: https://github.com/sickdon/Terrarium/compare/v1.12.0...v1.13.0
[1.12.0]: https://github.com/sickdon/Terrarium/compare/v1.11.0...v1.12.0
[1.11.0]: https://github.com/sickdon/Terrarium/compare/v1.10.0...v1.11.0
[1.10.0]: https://github.com/sickdon/Terrarium/compare/v1.9.0...v1.10.0
[1.9.0]: https://github.com/sickdon/Terrarium/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/sickdon/Terrarium/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/sickdon/Terrarium/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/sickdon/Terrarium/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/sickdon/Terrarium/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/sickdon/Terrarium/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/sickdon/Terrarium/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/sickdon/Terrarium/compare/v1.2.1...v1.3.0
[1.2.1]: https://github.com/sickdon/Terrarium/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/sickdon/Terrarium/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/sickdon/Terrarium/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/sickdon/Terrarium/releases/tag/v1.0.0
