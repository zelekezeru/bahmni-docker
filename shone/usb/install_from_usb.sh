#!/usr/bin/env bash
# Run on the Shone server, from the USB drive, with no internet needed:
#   sudo bash /mnt/usb/install.sh
set -euo pipefail
USB=$(cd "$(dirname "$0")" && pwd); IN="$USB/shone-install"
DEST=/opt/shone-bahmni/bahmni-docker
die(){ echo "STOPPED: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "Run with sudo."
[ -f "$IN/checksums.sha256" ] || die "The drive is incomplete. Run make_usb.sh again."
echo "==> Checking the files on the drive"
( cd "$IN" && sha256sum -c --quiet checksums.sha256 ) || die "A file on the drive is damaged. Make the drive again."
mkdir -p /var/lib/docker
FREE=$(df -Pk /var/lib/docker | awk 'NR==2{print int($4/1048576)}')
[ "$FREE" -ge 30 ] || die "Only ${FREE} GB free for the new system (30 GB needed). Send a photo of: df -h"

if ! command -v docker >/dev/null; then
  echo "==> Installing Docker"
  T=$(mktemp -d); tar -xzf "$IN/docker.tgz" -C "$T"; install -m 755 "$T"/docker/* /usr/bin/; rm -rf "$T"
  cat > /etc/systemd/system/docker.service <<UNIT
[Unit]
Description=Docker
After=network.target
[Service]
ExecStart=/usr/bin/dockerd
Restart=always
Delegate=yes
KillMode=process
LimitNOFILE=1048576
[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
fi
if ! docker compose version >/dev/null 2>&1; then
  mkdir -p /usr/local/lib/docker/cli-plugins
  install -m 755 "$IN/docker-compose" /usr/local/lib/docker/cli-plugins/docker-compose
fi
systemctl enable docker >/dev/null 2>&1 || true
systemctl start docker || die "Docker did not start. Send a photo of: journalctl -u docker | tail -30"

echo "==> Loading the programs (10 minutes or more)"
cat "$IN"/images.tar.gz.part-* | gunzip | docker load

echo "==> Copying the system to $DEST"
mkdir -p "$DEST"; tar -xzf "$IN/repo.tar.gz" -C "$DEST"

# The old server may have no python3: use the one inside the portal image
if ! command -v python3 >/dev/null; then
  cat > /usr/bin/python3 <<'SHIM'
#!/bin/sh
exec docker run --rm -i --user root -e CONFIG_DIR -v /opt/shone-bahmni:/opt/shone-bahmni -w "$PWD" shone/portal:1.0 python3 "$@"
SHIM
  chmod 755 /usr/bin/python3
fi

export SHONE_OFFLINE=1
exec bash "$DEST/deploy.sh" server "$@"
