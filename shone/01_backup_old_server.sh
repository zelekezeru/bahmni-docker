#!/bin/bash
# Shone General Hospital - Step 1
# Run on the OLD Bahmni 0.93 (CentOS 7) server as root.
# Makes a full backup in the folder layout that restore_bahmni_standard.sh expects.
# It only READS from the old system. Nothing on the old server is changed.
#
# Usage:  sudo bash 01_backup_old_server.sh [backup-folder]
#         default backup folder: /bahmni-backup-<date>
set -u
BACKUP=${1:-/bahmni-backup-$(date +%Y%m%d-%H%M)}
LOG="$BACKUP/backup.log"
mkdir -p "$BACKUP"
log(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }

log "Shone backup started into $BACKUP"
read -r -s -p "MySQL root password of the old server: " MYSQL_PW; echo

# 1. Bahmni configuration (forms, apps, reports)
if [ -d /opt/bahmni-web/etc/bahmni_config ]; then
  cp -a /opt/bahmni-web/etc/bahmni_config "$BACKUP/bahmni_config" && log "OK  bahmni_config"
elif [ -d /var/www/bahmni_config ]; then
  cp -a /var/www/bahmni_config "$BACKUP/bahmni_config" && log "OK  bahmni_config (from /var/www)"
else
  log "WARN bahmni_config not found"
fi

# 2. MySQL databases (OpenMRS and reports)
mysqldump -u root --password="$MYSQL_PW" --routines --no-tablespaces openmrs > "$BACKUP/openmrsdb_backup.sql" \
  && log "OK  openmrs database" || log "ERROR openmrs database dump failed"
if mysql -u root --password="$MYSQL_PW" -e "use bahmni_reports" 2>/dev/null; then
  mysqldump -u root --password="$MYSQL_PW" --routines --no-tablespaces bahmni_reports > "$BACKUP/reportsdb_backup.sql" \
    && log "OK  bahmni_reports database"
else log "SKIP bahmni_reports database (not present)"; fi

# 3. Postgres databases, only those that exist on this server
# If PostgreSQL is installed but stopped, its databases (lab, images, billing) would be missed without a word
if [ -d /var/lib/pgsql ] && ! sudo -u postgres psql -lqt >/dev/null 2>&1; then
  log "ERROR PostgreSQL is not answering, so lab data is NOT backed up. Start it (systemctl start postgresql) and run again."
fi
pgdump(){ # db file label
  if sudo -u postgres psql -lqt 2>/dev/null | cut -d'|' -f1 | grep -qw "$1"; then
    sudo -u postgres pg_dump "$1" > "$BACKUP/$2" && log "OK  $3 database"
  else log "SKIP $3 database (not present)"; fi
}
pgdump clinlims    openelisdb_backup.sql          "OpenELIS lab"
pgdump odoo        odoo_10_db_backup.sql          "Odoo 10"
pgdump pacsdb      dcm4cheedb_backup.sql          "DCM4CHEE PACS"
pgdump bahmni_pacs pacs_integrationdb_backup.sql  "PACS integration"

# 4. Files kept outside the databases
for d in patient_images document_images uploaded_results uploaded-files clinical_forms reports; do
  if [ -d "/home/bahmni/$d" ]; then cp -a "/home/bahmni/$d" "$BACKUP/$d" && log "OK  files: $d"
  else log "SKIP files: $d (not present)"; fi
done
if [ -d /home/bahmni/pacs_images/archive ]; then
  mkdir -p "$BACKUP/dcm4chee_archive" && cp -a /home/bahmni/pacs_images/archive/. "$BACKUP/dcm4chee_archive/" && log "OK  files: PACS images"
else log "SKIP files: PACS images (not present)"; fi

# 5. Record what was backed up, so the restore can be checked against it
mysql -u root --password="$MYSQL_PW" -N openmrs -e "
 SELECT 'patients', COUNT(*) FROM patient WHERE voided=0
 UNION ALL SELECT 'visits', COUNT(*) FROM visit WHERE voided=0
 UNION ALL SELECT 'encounters', COUNT(*) FROM encounter WHERE voided=0
 UNION ALL SELECT 'observations', COUNT(*) FROM obs WHERE voided=0
 UNION ALL SELECT 'orders', COUNT(*) FROM orders WHERE voided=0
 UNION ALL SELECT 'users', COUNT(*) FROM users WHERE retired=0;" > "$BACKUP/record_counts.txt" 2>>"$LOG"
log "Record counts saved to record_counts.txt"
( cd "$BACKUP" && find . -type f ! -name checksums.sha256 ! -name backup.log -exec sha256sum {} + > checksums.sha256 )
log "Checksums saved to checksums.sha256"
du -sh "$BACKUP" | tee -a "$LOG"

tar -czf "$BACKUP.tar.gz" -C "$(dirname "$BACKUP")" "$(basename "$BACKUP")" && log "Archive: $BACKUP.tar.gz"
if grep -q ' ERROR ' "$LOG"; then log "NOT COMPLETE: read the ERROR lines above before trusting this backup."; exit 1; fi
log "Done. Copy $BACKUP.tar.gz to the external backup disk before going further."
