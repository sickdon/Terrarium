`test-only-cert.pem` and `test-only-key.pem` are a throw-away self-signed certificate for the
tests of the Proxmox client (a fake HTTPS server, fingerprint pinning). They protect nothing:
never use them anywhere else.
