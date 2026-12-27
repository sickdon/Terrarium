# Security

## Supported versions

| Version | Supported |
|---|---|
| 1.x | ✅ |

Security fixes are released as a new patch version of the latest minor release.

## Design

Terrarium is read-only by design: it only reads `/proc`, a Prometheus-compatible API, the Docker
API (GET only) and the websites you list. It has no authentication of its own and binds to
`127.0.0.1` by default. The garden shows container names, image names and site URLs, so if you
publish it, put it behind a reverse proxy with authentication.

The only outgoing traffic besides those reads is the notifications you configure (ntfy, Telegram,
a webhook, SMTP). Their tokens and passwords never appear in the logs, and notification requests do
not follow redirects. `/metrics` and `/api/summary` are protected by `TERRARIUM_TOKEN` like the rest of
the API.

Never give it a writable Docker socket: use a read-only proxy as in `docker-compose.example.yml`.
For Proxmox use an API token with the **PVEAuditor** role only, and `PROXMOX_FINGERPRINT` for a
self-signed certificate, so the token is never sent to another server.

When a greenhouse reads other servers over a network, set `TERRARIUM_TOKEN` on them and keep the
traffic on a LAN, a VPN or HTTPS: the token travels in clear over plain HTTP. The greenhouse does
not follow redirects, so a server cannot forward it (and its token) to another address. All the
servers of one greenhouse share its token: one compromised server can read the others' gardens.

If browsers can reach Terrarium directly (a LAN, a published port), set `TERRARIUM_HOSTS` to the
names you use: other `Host` headers are refused, which stops DNS rebinding. Idle connections are
closed after 30 seconds.
The Docker image runs as an unprivileged user and works with a read-only root filesystem.

## Reporting a vulnerability

Please open a private security advisory on GitHub
([Security → Report a vulnerability](https://github.com/sickdon/Terrarium/security/advisories/new))
rather than a public issue. You should get an answer within a week.
