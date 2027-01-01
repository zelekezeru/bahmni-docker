#!/usr/bin/env bash
# Turns on device recording for the recycle bin. Run after portal/install_portal.sh:  sudo bash install_recycle_bin.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
DIR=/opt/shone-bahmni/devices
mkdir -p "$DIR"; chmod 755 "$DIR"
echo "* * * * * root /usr/bin/env bash $HERE/device_log.sh" > /etc/cron.d/shone-devices
chmod 644 /etc/cron.d/shone-devices
bash "$HERE/device_log.sh"
cd "$HERE/../../bahmni-standard"
[ -n "${SHONE_OFFLINE:-}" ] || docker compose build shone-portal
docker compose up -d --force-recreate shone-portal proxy
echo "Done. Recycle bin: EMR Portal > Recycle bin."
