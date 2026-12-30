#!/bin/bash
# Shone General Hospital - Step 4 (go-live)
# Run on the Shone server only AFTER testing passed and a FINAL backup was restored with steps 1-3.
# Stops the old Bahmni 0.93 web services (they are disabled, NOT removed) and moves
# the new version onto the normal ports 80/443, so staff keep using https://192.168.1.5
#
# Usage:  sudo bash 04_switch_over.sh
# Rollback: sudo bash 04_switch_over.sh --rollback
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
STD="$HERE/../bahmni-standard"
OLD_SERVICES="httpd openmrs bahmni-reports bahmni-lab openelis atomfeed-console pacs-integration dcm4chee odoo"
LOG="$HERE/switchover-$(date +%Y%m%d-%H%M).log"
log(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
setports(){ sed -i "s/^PROXY_HTTP_PORT=.*/PROXY_HTTP_PORT=$1/; s/^PROXY_HTTPS_PORT=.*/PROXY_HTTPS_PORT=$2/" "$STD/.env"; }

if [ "${1:-}" = "--rollback" ]; then
  log "ROLLBACK: moving new version back to 8081/8443 and starting the old 0.93"
  setports 8081 8443; ( cd "$STD" && docker compose up -d proxy )
  for s in $OLD_SERVICES; do systemctl enable "$s" 2>/dev/null; systemctl start "$s" 2>/dev/null && log "started $s"; done
  log "Old system is serving again."; exit 0
fi

read -r -p "Has the final backup been restored and 03_verify.sh shown all MATCH? (yes/no) " ok
[ "$ok" = "yes" ] || { echo "Stopped. Finish steps 1-3 with a fresh backup first."; exit 1; }
for s in $OLD_SERVICES; do
  if systemctl is-active --quiet "$s"; then systemctl stop "$s" && systemctl disable "$s" && log "stopped and disabled old $s"; fi
done
setports 80 443
( cd "$STD" && docker compose up -d ) 2>&1 | tee -a "$LOG"
log "New Bahmni Standard 1.0.1 now on https://<server-ip>/ . Old data is kept untouched on disk."
log "If anything is wrong: sudo bash $0 --rollback"
