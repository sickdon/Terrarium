# Contributing to Terrarium

Thanks for wanting to make the garden better. Bug reports, ideas for new garden elements, new data
sources, better pixel art and fixes to the docs are all welcome.

## Before you start

- **Bugs:** open an issue with the bug template. Say how you run Terrarium (Docker, Compose, pip)
  and which data source it reads (local, Docker, Prometheus). A screenshot helps a lot.
- **Ideas:** open a discussion or a feature request first if the change is big (a new kind of
  element in the garden, a new source), so we can agree on what it should look like.
- **Security problems:** do not open a public issue; see [SECURITY.md](SECURITY.md).

## Development setup

You need Python 3.10 or newer. Node.js is only used to check the JavaScript syntax.

```bash
git clone https://github.com/sickdon/Terrarium && cd Terrarium
python -m terrarium --demo trouble          # http://127.0.0.1:8080, reloads nothing: restart after changes
pip install pytest && python -m pytest -q
node --check terrarium/web/terrarium.js
```

The demo scenarios (`calm`, `busy`, `storm`, `trouble`, `proxmox`, and `greenhouse` for all of them
at once) draw every element without a real server.

## Project layout

| Path | What it does |
|---|---|
| `terrarium/garden.py` | Turns a snapshot of the server into the garden JSON: states, weather, beds |
| `terrarium/diary.py` | Writes the nightly page from a day of samples |
| `terrarium/store.py` | SQLite for samples and diary pages |
| `terrarium/server.py` | The HTTP server (standard library only) and the collector loop |
| `terrarium/greenhouse.py` | Several gardens: local, remote Terrariums, Proxmox nodes |
| `terrarium/place.py` | The machine's time zone, and from it where the sun and the moon are |
| `terrarium/health.py` | What is wrong in a garden, and how much it needs you |
| `terrarium/alerts.py`, `terrarium/notify.py` | Notifications: when to send, and the channels |
| `terrarium/export.py` | `/api/summary` and `/metrics` |
| `terrarium/sources/` | Where the numbers come from: `local`, `docker`, `proxmox`, `prometheus`, `probes`, `demo` |
| `terrarium/web/` | The front end: `terrarium.js` draws a garden, `greenhouse.js` the greenhouse, `terrarium.css` styles both |
| `terrarium/i18n.py`, `terrarium/web/i18n.js` | The words in other languages (server, pages) |
| `tools/build_demo.py` | The static online demo (GitHub Pages) |
| `deploy/` | Unraid and CasaOS templates, the systemd service and its install script |

## Principles

These keep Terrarium easy to install and safe to run. Pull requests that break them will be asked
to change.

1. **No dependencies.** Python standard library only, plain JavaScript, no build step.
2. **Read-only.** Terrarium never changes anything on the server it watches. Docker access is GET only.
   The only thing it sends out is the notifications the user configured.
3. **Nothing made up.** Every element is drawn from a real number, except in demo mode. If a number
   is missing, the element is not drawn.
4. **Old devices welcome.** The front end must run on Safari 12 (old iPads on a shelf): ES2018 at
   most (CI checks it), no API newer than Safari 12 without a fallback.
5. **Strict CSP.** No inline scripts or styles, no external requests from the browser.
   Hover cards build their content with `textContent`, never `innerHTML`.
6. **Readable at a glance, exact on hover.** A new element needs a hover card with the real numbers
   and a row in the README table.

## Pull requests

- Keep each pull request to one change, with tests for the Python side.
- If the picture changes, attach a before/after screenshot.
- Add a line to the `Unreleased` section of [CHANGELOG.md](CHANGELOG.md).
- Run the tests and `node --check` before pushing; CI runs them on Python 3.10, 3.12 and 3.15.

## Releases (maintainers)

1. Move the `Unreleased` entries of `CHANGELOG.md` under a new version heading.
2. Set `__version__` in `terrarium/__init__.py` to the same version.
3. Commit, then `git tag v1.2.3 && git push origin v1.2.3`.

The release workflow runs the checks, publishes the Docker image to GitHub Container Registry
(signed with cosign, with an SBOM and provenance), builds the Python package with provenance
attestations and creates the GitHub release with its notes and files. Every action is pinned to a
commit; Dependabot proposes the updates.

**PyPI**, once: on pypi.org add a *pending trusted publisher* for the project `terrarium-garden`
(owner `sickdon`, repository `Terrarium`, workflow `release.yml`, environment `pypi`), then set the
repository variable `PYPI` to `true` (Settings → Secrets and variables → Actions → Variables). From
the next tag on, the release also goes to PyPI, with no token stored anywhere.

**The online demo** is built by `tools/build_demo.py` every day and published on GitHub Pages
(Settings → Pages → Source: GitHub Actions).

By contributing you agree that your work is released under the [MIT License](LICENSE) and that you
will follow the [Code of Conduct](CODE_OF_CONDUCT.md).
