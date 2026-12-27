`test-only-cert.pem` and `test-only-key.pem` are a throw-away self-signed certificate for the
tests of the Proxmox client (a fake HTTPS server, fingerprint pinning) and of the certificate check
of the website probes. They protect nothing:
never use them anywhere else.
