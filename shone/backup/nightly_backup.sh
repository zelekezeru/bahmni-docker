#!/bin/bash
# Shone nightly backup: all Bahmni databases, patient files and configuration.
# Installed by install_backup.sh to run every night at 01:30 (cron).
# Keeps the last 14 nightly copies; copies them to a second disk if BACKUP_COPY_TO is set.
# Writes a status file the portal and the admin can check: /opt/shone-bahmni/backups/LAST_STATUS
set -uo pipefail
STD=/opt/shone-bahmni/bahmni-docker/bahmni-standard
DEST=${BACKUP_DIR:-/opt/shone-bahmni/backups}
KEEP=${BACKUP_KEEP:-14}
STAMP=$(date +%Y%m%d-%H%M)
OUT="$DEST/$STAMP"
STATUS="$DEST/LAST_STATUS"
mkdir -p "$OUT"
cd "$STD" && set -a && source .env && set +a
fail(){ echo "FAILED $(date '+%F %T') $*" > "$STATUS"; logger -t shone-backup "FAILED: $*"; exit 1; }

docker compose exec -T openmrsdb mysqldump -u root --password="$MYSQL_ROOT_PASSWORD" --single-transaction --routines \
  --triggers "$OPENMRS_DB_NAME" 2>/dev/null | gzip > "$OUT/openmrs.sql.gz" || fail "openmrs database"
[ "$(gzip -l "$OUT/openmrs.sql.gz" | awk 'NR==2{print $2}')" -gt 100000 ] || fail "openmrs dump looks empty"
docker compose exec -T openelisdb pg_dump -U "$OPENELIS_DB_USER" "$OPENELIS_DB_NAME" 2>/dev/null | gzip > "$OUT/openelis.sql.gz" || echo "openelis: skipped" >> "$OUT/notes.txt"
docker compose exec -T reportsdb mysqldump -u root --password="$MYSQL_ROOT_PASSWORD" bahmni_reports 2>/dev/null | gzip > "$OUT/reports.sql.gz" || echo "reports: skipped" >> "$OUT/notes.txt"
docker compose cp shone-portal:/data/shone_portal.db "$OUT/shone_portal.db" >/dev/null 2>&1 || echo "portal db: skipped" >> "$OUT/notes.txt"
# X-ray image index and order link (only once radiology is installed)
if docker compose ps --status running --services 2>/dev/null | grep -qx pacsdb; then
  for db in "$DCM4CHEE_DB_NAME" "$PACS_INTEGRATION_DB_NAME"; do
    docker compose exec -T pacsdb pg_dump -U postgres "$db" 2>/dev/null | gzip > "$OUT/$db.sql.gz" || fail "$db database"
  done
fi
# patient documents, images and lab uploads live in named volumes
for v in $(docker volume ls -q | grep -E 'bahmni-patient-images|bahmni-document-images|bahmni-clinical-forms|bahmni-lab-results|bahmni-uploaded-files|dcm4chee-archive|dcm4chee-config|openmrs-data'); do
  docker run --rm -v "$v":/v:ro -v "$OUT":/out alpine tar czf "/out/volume_$v.tgz" -C /v . 2>/dev/null || echo "volume $v: failed" >> "$OUT/notes.txt"
done
tar czf "$OUT/bahmni_config.tgz" -C /opt/shone-bahmni bahmni_config || fail "bahmni_config"
(cd "$OUT" && sha256sum * > SHA256SUMS)
# keep the newest $KEEP
ls -1d "$DEST"/2* 2>/dev/null | sort | head -n -"$KEEP" | xargs -r rm -rf
if [ -n "${BACKUP_COPY_TO:-}" ]; then
  # An unmounted disk leaves an empty folder behind; never count a copy on the same disk as a second copy
  [ -d "$BACKUP_COPY_TO" ] && [ "$(stat -c %d "$BACKUP_COPY_TO")" != "$(stat -c %d "$DEST")" ] || fail "second disk $BACKUP_COPY_TO is not mounted"
  rsync -a --delete "$DEST"/ "$BACKUP_COPY_TO"/shone-backups/ || fail "copy to $BACKUP_COPY_TO"
fi
SIZE=$(du -sh "$OUT" | cut -f1)
echo "OK $(date '+%F %T') $OUT $SIZE" > "$STATUS"
logger -t shone-backup "OK $OUT $SIZE"
