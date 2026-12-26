# Security

Terrarium is read-only by design: it only reads `/proc`, a Prometheus-compatible API, the Docker
API (GET only) and the websites you list. It has no authentication of its own and binds to
`127.0.0.1` by default. The garden shows container names, image names and site URLs, so if you
publish it, put it behind a reverse proxy with authentication.

Never give it a writable Docker socket: use a read-only proxy as in `docker-compose.example.yml`.

To report a vulnerability, please open a private security advisory on GitHub
(Security → Report a vulnerability) rather than a public issue.
