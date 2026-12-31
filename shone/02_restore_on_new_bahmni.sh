#!/bin/bash
# Shone General Hospital - Step 2
# Run on the machine that will run Bahmni Standard 1.0.1 (Docker).
# Restores the backup made by 01_backup_old_server.sh into the new version.
#
# Usage:  sudo bash 02_restore_on_new_bahmni.sh /path/to/bahmni-backup-folder
set -eu
BACKUP=${1:?Give the path of the extracted backup folder}
BACKUP=$(cd "$BACKUP" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
STD="$HERE/../bahmni-standard"
CONFIG_TARGET=/opt/shone-bahmni/bahmni_config
LOG="$HERE/restore-$(date +%Y%m%d-%H%M).log"
log(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }

command -v docker >/dev/null || { echo "Docker is not installed. See shone/README.md step 2."; exit 1; }
docker compose version >/dev/null || { echo "Docker Compose v2 is not installed."; exit 1; }

# Compose refuses to run at all while this file is missing (install_portal.sh fills it later)
mkdir -p /opt/shone-bahmni/secrets; chmod 700 /opt/shone-bahmni/secrets; touch /opt/shone-bahmni/secrets/shone-portal.env

log "Checking backup integrity"
( cd "$BACKUP" && sha256sum -c --quiet checksums.sha256 ) && log "OK  checksums match" || { log "ERROR backup files do not match their checksums"; exit 1; }

log "Placing Bahmni configuration at $CONFIG_TARGET"
mkdir -p "$(dirname "$CONFIG_TARGET")"
if [ -d "$CONFIG_TARGET" ]; then mv "$CONFIG_TARGET" "$CONFIG_TARGET.before-$(date +%Y%m%d-%H%M)"; fi
cp -a "$BACKUP/bahmni_config" "$CONFIG_TARGET"
# Docker version reads report SQL from /etc/bahmni_config instead of /var/www/bahmni_config
find "$CONFIG_TARGET" -name reports.json -exec sed -i 's#/var/www/bahmni_config#/etc/bahmni_config#g' {} +
log "OK  configuration in place (reports.json paths updated)"

log "Restoring databases and files (this can take a while)"
cd "$STD"
./restore_bahmni_standard.sh "$BACKUP" 2>&1 | tee -a "$LOG"

log "Starting the EMR"
docker compose --profile emr up -d 2>&1 | tee -a "$LOG"
log "Applying file permission fixes for documents and lab results"
sleep 60
docker compose exec -T openmrs bash -c '
 for d in /home/bahmni/document_images /home/bahmni/uploaded_results /home/bahmni/uploaded-files; do
   [ -d "$d" ] && chmod -R 755 "$d"; done' 2>&1 | tee -a "$LOG" || true

log "Done. OpenMRS upgrades its database on first start; watch it with:"
log "  docker compose logs -f openmrs"
log "Then run: bash $HERE/03_verify.sh $BACKUP"
