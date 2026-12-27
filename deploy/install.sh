#!/bin/sh
# Terrarium as a systemd service, without Docker: Debian 12+, Ubuntu 22.04+, Raspberry Pi OS, or a
# Debian/Ubuntu LXC container on Proxmox.
#
#   curl -fsSL https://raw.githubusercontent.com/sickdon/Terrarium/main/deploy/install.sh | sudo sh
#
# Run it again to upgrade to the latest release. Settings: /etc/terrarium.env. Remove it with
#   sudo sh install.sh --uninstall          (keeps /etc/terrarium.env and the data in /var/lib/terrarium)
# TERRARIUM_VERSION=1.8.0 picks a release.
set -eu
REPO=sickdon/Terrarium
say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run it as root: curl -fsSL … | sudo sh"
HAVE_SYSTEMD=0
[ -d /run/systemd/system ] && HAVE_SYSTEMD=1

if [ "${1:-}" = "--uninstall" ]; then
  [ "$HAVE_SYSTEMD" = 1 ] && systemctl disable --now terrarium 2>/dev/null || true
  rm -rf /opt/terrarium /etc/systemd/system/terrarium.service
  [ "$HAVE_SYSTEMD" = 1 ] && systemctl daemon-reload || true
  say "Terrarium removed (kept /etc/terrarium.env and /var/lib/terrarium)"
  exit 0
fi

need=""
command -v python3 >/dev/null 2>&1 || need=" python3"
command -v curl >/dev/null 2>&1 || need="$need curl"
python3 -c 'import venv, ensurepip' 2>/dev/null || need="$need python3-venv"
if [ -n "$need" ]; then
  command -v apt-get >/dev/null 2>&1 || die "please install:$need"
  say "installing$need"
  apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $need >/dev/null
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
  || die "Terrarium needs Python 3.10 or newer (Debian 12, Ubuntu 22.04 and later); this is $(python3 -V)"

VERSION=${TERRARIUM_VERSION:-$(curl -fsSI "https://github.com/$REPO/releases/latest" \
  | sed -n 's#^[Ll]ocation: .*/tag/v\([0-9][0-9.]*\).*#\1#p' | tr -d '\r')}
[ -n "$VERSION" ] || die "could not find the latest release of $REPO"
WHEEL="terrarium_garden-$VERSION-py3-none-any.whl"
URL="https://github.com/$REPO/releases/download/v$VERSION"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
say "downloading Terrarium $VERSION"
curl -fsSL -o "$TMP/$WHEEL" "$URL/$WHEEL"
curl -fsSL -o "$TMP/SHA256SUMS" "$URL/SHA256SUMS"
(cd "$TMP" && grep "  $WHEEL\$" SHA256SUMS | sha256sum -c - >/dev/null) || die "the checksum of $WHEEL does not match SHA256SUMS"

id terrarium >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin terrarium
install -d -o terrarium -g terrarium -m 750 /var/lib/terrarium
python3 -m venv /opt/terrarium
/opt/terrarium/bin/pip install -q --disable-pip-version-check --upgrade "$TMP/$WHEEL"

if [ ! -f /etc/terrarium.env ]; then
  cat > /etc/terrarium.env <<'ENV'
# Terrarium settings (see https://github.com/sickdon/Terrarium#configuration), then:
#   sudo systemctl restart terrarium
# It listens on 127.0.0.1. To open it on your network (it has no login: LAN or VPN only):
# TERRARIUM_HOST=0.0.0.0
# TERRARIUM_HOSTS=terrarium.lan,192.168.1.30
# Time zone, clock and sky come from this machine; set these only to change them:
# TERRARIUM_TZ=Australia/Sydney
# TERRARIUM_LAT=-33.87
# TERRARIUM_LON=151.21
# TERRARIUM_SITES=https://example.org
# TERRARIUM_NTFY=https://ntfy.sh/a-long-random-name
# Containers: a read-only Docker socket proxy (see the README), not the socket itself
# DOCKER_URL=http://127.0.0.1:2375
# Proxmox VE: a PVEAuditor API token (see the README)
# PROXMOX_URL=https://127.0.0.1:8006
# PROXMOX_TOKEN=terrarium@pve!garden=...
# PROXMOX_FINGERPRINT=AB:CD:...
ENV
  chmod 640 /etc/terrarium.env
  chgrp terrarium /etc/terrarium.env
fi

HERE=$(dirname "$0")
if [ -f "$HERE/systemd/terrarium.service" ]; then
  cp "$HERE/systemd/terrarium.service" /etc/systemd/system/terrarium.service
else
  curl -fsSL -o /etc/systemd/system/terrarium.service \
    "https://raw.githubusercontent.com/$REPO/v$VERSION/deploy/systemd/terrarium.service"
fi

if [ "$HAVE_SYSTEMD" = 1 ]; then
  systemctl daemon-reload
  systemctl enable -q terrarium
  systemctl restart terrarium
  say "Terrarium $VERSION is running: http://127.0.0.1:8080  (settings: /etc/terrarium.env)"
  systemctl --no-pager --lines=0 status terrarium || true
else
  say "Terrarium $VERSION is installed; there is no systemd here, start it with:"
  echo "    sudo -u terrarium env \$(grep -v '^#' /etc/terrarium.env | xargs) TERRARIUM_DATA=/var/lib/terrarium /opt/terrarium/bin/terrarium"
fi
